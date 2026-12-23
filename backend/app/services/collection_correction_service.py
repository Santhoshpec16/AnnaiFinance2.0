from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.customer import Customer
from app.models.account import Account
from app.models.loan_cycle import LoanCycle
from app.models.collection_batch import CollectionBatch
from app.models.collection_transaction import CollectionTransaction
from app.models.collection_transaction_correction import (
    CollectionTransactionCorrection,
)
from app.models.collection_transaction_leave_conversion import (
    CollectionTransactionLeaveConversion,
)
from app.models.daily_account_status import DailyAccountStatus

from app.schemas.collection import (
    CollectionCorrectionCreate,
    PaymentToLeaveCreate,
)

from app.services.audit_service import add_audit_log
from app.services.collection_financial_service import (
    get_effective_total_collected,
    is_effective_transaction_clause,
)


def _money(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _daily_status_old_values(status: DailyAccountStatus) -> dict:
    return {
        "id": str(status.id),
        "loan_cycle_id": str(status.loan_cycle_id),
        "collection_date": str(status.collection_date),
        "status": status.status,
        "leave_reason": status.leave_reason,
        "created_by": str(status.created_by),
        "created_at": (
            status.created_at.isoformat()
            if status.created_at else None
        ),
        "updated_by": (
            str(status.updated_by)
            if status.updated_by else None
        ),
        "updated_at": (
            status.updated_at.isoformat()
            if status.updated_at else None
        ),
    }


def _effective_transaction_count(
    db: Session,
    *,
    loan_cycle_id: UUID,
    collection_date: date,
) -> int:
    count = db.scalar(
        select(func.count(CollectionTransaction.id)).where(
            CollectionTransaction.loan_cycle_id == loan_cycle_id,
            CollectionTransaction.collection_date == collection_date,
            is_effective_transaction_clause(),
        )
    )

    return int(count or 0)


def _mark_date_collected(
    db: Session,
    *,
    cycle_id: UUID,
    collection_date: date,
    status_record: DailyAccountStatus | None,
    corrected_by: UUID,
    reason: str,
):
    if status_record is None:
        daily_status = DailyAccountStatus(
            loan_cycle_id=cycle_id,
            collection_date=collection_date,
            status="COLLECTED",
            leave_reason=None,
            created_by=corrected_by,
        )

        db.add(daily_status)
        db.flush()

        add_audit_log(
            db,
            record_type="DAILY_ACCOUNT_STATUS",
            record_id=daily_status.id,
            action="COLLECTION_BY_CORRECTION",
            modified_by=corrected_by,
            new_values={
                "loan_cycle_id": str(cycle_id),
                "collection_date": str(collection_date),
                "status": "COLLECTED",
            },
            reason=reason,
        )

        return

    if status_record.status == "LEAVE":
        old_values = _daily_status_old_values(status_record)

        status_record.status = "COLLECTED"
        status_record.leave_reason = None
        status_record.updated_by = corrected_by

        add_audit_log(
            db,
            record_type="DAILY_ACCOUNT_STATUS",
            record_id=status_record.id,
            action="LEAVE_OVERRIDE_CORRECTION",
            modified_by=corrected_by,
            old_values=old_values,
            new_values={
                "loan_cycle_id": str(cycle_id),
                "collection_date": str(collection_date),
                "status": "COLLECTED",
            },
            reason=reason,
        )


def _remove_obsolete_collected_status(
    db: Session,
    *,
    status_record: DailyAccountStatus,
    corrected_by: UUID,
    reason: str,
):
    old_values = _daily_status_old_values(status_record)

    add_audit_log(
        db,
        record_type="DAILY_ACCOUNT_STATUS",
        record_id=status_record.id,
        action="STATUS_REMOVED_BY_CORRECTION",
        modified_by=corrected_by,
        old_values=old_values,
        new_values={
            "status": "UNMARKED",
            "loan_cycle_id": str(status_record.loan_cycle_id),
            "collection_date": str(status_record.collection_date),
        },
        reason=reason,
    )

    db.delete(status_record)
    db.flush()


def correct_collection_transaction(
    db: Session,
    *,
    transaction_id: UUID,
    correction_data: CollectionCorrectionCreate,
    corrected_by: UUID,
):
    """
    Correct an existing collection transaction without modifying
    its original record.

    A replacement transaction is created in a new CollectionBatch.
    The correction record links the original and replacement.

    Supports correction chains and closed LoanCycles.
    """

    if correction_data.collection_date > date.today():
        raise ValueError(
            "Collection date cannot be in the future."
        )

    reason = correction_data.reason.strip()

    if len(reason) < 3:
        raise ValueError(
            "Correction reason must contain at least 3 characters."
        )

    if len(reason) > 1000:
        raise ValueError(
            "Correction reason cannot exceed 1000 characters."
        )

    try:
        # ------------------------------------------
        # STEP 1: Read original transaction reference
        # ------------------------------------------

        original_reference = db.scalar(
            select(CollectionTransaction)
            .options(
                selectinload(CollectionTransaction.batch)
            )
            .where(CollectionTransaction.id == transaction_id)
        )

        if original_reference is None:
            raise ValueError(
                "Collection transaction not found."
            )

        customer_id = original_reference.batch.customer_id
        cycle_id = original_reference.loan_cycle_id

        cycle_reference = db.scalar(
            select(LoanCycle).where(
                LoanCycle.id == cycle_id
            )
        )

        if cycle_reference is None:
            raise ValueError("LoanCycle not found.")

        account_id = cycle_reference.account_id

        # ------------------------------------------
        # STEP 2: Lock Customer
        # ------------------------------------------

        customer = db.scalar(
            select(Customer)
            .where(Customer.id == customer_id)
            .with_for_update()
        )

        if customer is None:
            raise ValueError("Customer not found.")

        # Historical corrections are allowed even when
        # the customer is inactive or blocked.

        # ------------------------------------------
        # STEP 3: Lock Account
        # ------------------------------------------

        account = db.scalar(
            select(Account)
            .where(Account.id == account_id)
            .with_for_update()
        )

        if account is None:
            raise ValueError("Account not found.")

        if account.customer_id != customer_id:
            raise RuntimeError(
                "Financial data integrity error: "
                "transaction batch customer does not own "
                "the LoanCycle Account."
            )

        # Historical corrections are allowed even when
        # the Account is CLOSED.

        # ------------------------------------------
        # STEP 4: Lock LoanCycle
        # ------------------------------------------

        cycle = db.scalar(
            select(LoanCycle)
            .where(LoanCycle.id == cycle_id)
            .with_for_update()
        )

        if cycle is None:
            raise ValueError("LoanCycle not found.")

        # CLOSED LoanCycles are intentionally allowed.

        # ------------------------------------------
        # STEP 5: Lock original transaction
        # ------------------------------------------

        original = db.scalar(
            select(CollectionTransaction)
            .options(
                selectinload(CollectionTransaction.batch)
            )
            .where(CollectionTransaction.id == transaction_id)
            .with_for_update()
        )

        if original is None:
            raise ValueError("Collection transaction not found.")

        # ------------------------------------------
        # STEP 6: Prevent correcting a superseded record
        # ------------------------------------------

        already_corrected = db.scalar(
            select(CollectionTransactionCorrection.id).where(
                CollectionTransactionCorrection.original_transaction_id
                == original.id
            )
        )

        if already_corrected is not None:
            raise ValueError(
                "This transaction has already been corrected. "
                "Correct its latest replacement instead."
            )

        already_converted = db.scalar(
            select(CollectionTransactionLeaveConversion.id).where(
                CollectionTransactionLeaveConversion.original_transaction_id
                == original.id
            )
        )

        if already_converted is not None:
            raise ValueError(
                "This payment has already been converted to Leave "
                "and cannot be corrected."
            )

        if original.loan_cycle_id != cycle.id:
            raise RuntimeError(
                "Transaction LoanCycle reference changed unexpectedly."
            )

        # ------------------------------------------
        # STEP 7: Validate replacement payment
        # ------------------------------------------

        replacement_date = correction_data.collection_date
        original_date = original.collection_date

        if replacement_date <= cycle.disbursement_date:
            raise ValueError(
                "Correction date must be after the "
                "LoanCycle disbursement date."
            )

        daily_amount = _money(
            cycle.daily_collection_amount
        )

        replacement_amount = _money(
            correction_data.amount
        )

        if replacement_amount < daily_amount:
            raise ValueError(
                "Corrected payment must be at least one full "
                f"daily collection of ₹{daily_amount}."
            )

        if replacement_amount % daily_amount != 0:
            raise ValueError(
                "Corrected payment must be an exact whole-number "
                f"multiple of ₹{daily_amount}."
            )

        # ------------------------------------------
        # STEP 8: Validate corrected financial total
        # ------------------------------------------

        current_total = get_effective_total_collected(
            db,
            cycle.id,
        )

        original_amount = _money(original.amount)

        if current_total < original_amount:
            raise RuntimeError(
                "Financial data integrity error: "
                "original transaction is missing from "
                "the effective collection total."
            )

        corrected_total = _money(
            current_total - original_amount + replacement_amount
        )

        principal = _money(cycle.principal_amount)
        previous_outstanding = _money(
            principal - current_total
        )

        if corrected_total > principal:
            available_amount = _money(
                principal - current_total + original_amount
            )

            raise ValueError(
                "Corrected payment exceeds the available outstanding "
                f"amount. Maximum permitted: ₹{available_amount}."
            )

        if corrected_total < Decimal("0.00"):
            raise RuntimeError(
                "Financial data integrity error: "
                "corrected total cannot be negative."
            )

        corrected_outstanding = _money(
            principal - corrected_total
        )

        # ------------------------------------------
        # STEP 9: Lock both daily statuses
        # ------------------------------------------

        affected_dates = sorted({
            original_date,
            replacement_date,
        })

        statuses = db.scalars(
            select(DailyAccountStatus)
            .where(
                DailyAccountStatus.loan_cycle_id == cycle.id,
                DailyAccountStatus.collection_date.in_(
                    affected_dates
                ),
            )
            .order_by(
                DailyAccountStatus.collection_date,
                DailyAccountStatus.id,
            )
            .with_for_update()
        ).all()

        status_map = {
            status.collection_date: status
            for status in statuses
        }

        replacement_status = status_map.get(
            replacement_date
        )

        if (
            replacement_status is not None
            and replacement_status.status == "LEAVE"
            and not correction_data.confirm_leave_override
        ):
            raise ValueError(
                "The replacement date is marked as LEAVE. "
                "Explicit confirmation is required to override it."
            )

        # ------------------------------------------
        # STEP 10: Create replacement batch
        # ------------------------------------------

        replacement_batch = CollectionBatch(
            customer_id=customer_id,
            idempotency_key=uuid4(),
            submitted_by=corrected_by,
        )

        db.add(replacement_batch)
        db.flush()

        # ------------------------------------------
        # STEP 11: Create replacement transaction
        # ------------------------------------------

        replacement = CollectionTransaction(
            batch_id=replacement_batch.id,
            loan_cycle_id=cycle.id,
            amount=replacement_amount,
            payment_method=correction_data.payment_method,
            collection_date=replacement_date,
            created_by=corrected_by,
        )

        db.add(replacement)
        db.flush()

        # ------------------------------------------
        # STEP 12: Create immutable correction link
        # ------------------------------------------

        correction = CollectionTransactionCorrection(
            original_transaction_id=original.id,
            replacement_transaction_id=replacement.id,
            reason=reason,
            corrected_by=corrected_by,
        )

        db.add(correction)
        db.flush()

        # ------------------------------------------
        # STEP 13: Audit replacement transaction
        # ------------------------------------------

        add_audit_log(
            db,
            record_type="COLLECTION_TRANSACTION",
            record_id=replacement.id,
            action="CREATED_BY_CORRECTION",
            modified_by=corrected_by,
            new_values={
                "batch_id": str(replacement_batch.id),
                "loan_cycle_id": str(cycle.id),
                "amount": str(replacement_amount),
                "payment_method": replacement.payment_method,
                "collection_date": str(replacement_date),
                "replaces_transaction_id": str(original.id),
            },
            reason=reason,
        )

        # ------------------------------------------
        # STEP 14: Audit correction relationship
        # ------------------------------------------

        add_audit_log(
            db,
            record_type="COLLECTION_TRANSACTION_CORRECTION",
            record_id=correction.id,
            action="CREATED",
            modified_by=corrected_by,
            old_values={
                "transaction_id": str(original.id),
                "amount": str(original_amount),
                "payment_method": original.payment_method,
                "collection_date": str(original_date),
            },
            new_values={
                "replacement_transaction_id": str(replacement.id),
                "amount": str(replacement_amount),
                "payment_method": replacement.payment_method,
                "collection_date": str(replacement_date),
                "corrected_total": str(corrected_total),
                "outstanding": str(corrected_outstanding),
            },
            reason=reason,
        )

        # ------------------------------------------
        # STEP 15: Reconcile affected daily statuses
        # ------------------------------------------

        for affected_date in affected_dates:

            effective_count = _effective_transaction_count(
                db,
                loan_cycle_id=cycle.id,
                collection_date=affected_date,
            )

            existing_status = status_map.get(affected_date)

            if affected_date == replacement_date:

                # The replacement date must be COLLECTED.
                if effective_count <= 0:
                    raise RuntimeError(
                        "Replacement transaction was not included "
                        "in the effective daily collection."
                    )

                _mark_date_collected(
                    db,
                    cycle_id=cycle.id,
                    collection_date=affected_date,
                    status_record=existing_status,
                    corrected_by=corrected_by,
                    reason=(
                        "Daily collection status updated "
                        "because of a payment correction."
                    ),
                )

            elif effective_count == 0:

                # No effective payments remain on the original date.
                if (
                    existing_status is not None
                    and existing_status.status == "COLLECTED"
                ):
                    _remove_obsolete_collected_status(
                        db,
                        status_record=existing_status,
                        corrected_by=corrected_by,
                        reason=(
                            "No effective collection transactions "
                            "remain for this date after correction."
                        ),
                    )

            # If other effective payments remain on the original
            # date, its existing COLLECTED status is preserved.

        # ------------------------------------------
        # STEP 16: Flag closed-cycle balance changes
        # ------------------------------------------

        if (
            cycle.status == "CLOSED"
            and corrected_outstanding > Decimal("0.00")
        ):
            add_audit_log(
                db,
                record_type="LOAN_CYCLE",
                record_id=cycle.id,
                action="CLOSED_CYCLE_REVIEW",
                modified_by=corrected_by,
                old_values={
                    "status": "CLOSED",
                    "outstanding": str(previous_outstanding),
                },
                new_values={
                    "status": "CLOSED",
                    "outstanding": str(corrected_outstanding),
                    "account_id": str(account.id),
                    "correction_id": str(correction.id),
                    "review_required": True,
                },
                reason=(
                    "A correction changed the financial balance "
                    "of a previously closed LoanCycle."
                ),
            )

        # ------------------------------------------
        # STEP 17: Audit replacement batch
        # ------------------------------------------

        add_audit_log(
            db,
            record_type="COLLECTION_BATCH",
            record_id=replacement_batch.id,
            action="CREATED_BY_CORRECTION",
            modified_by=corrected_by,
            new_values={
                "customer_id": str(customer_id),
                "transaction_count": 1,
                "collection_date": str(replacement_date),
                "corrects_transaction_id": str(original.id),
            },
            reason=reason,
        )

        # ------------------------------------------
        # STEP 18: Commit atomically
        # ------------------------------------------

        correction_id = correction.id

        db.commit()

        return db.scalar(
            select(CollectionTransactionCorrection).where(
                CollectionTransactionCorrection.id == correction_id
            )
        )

    except IntegrityError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


def convert_payment_to_leave(
    db: Session,
    *,
    transaction_id: UUID,
    conversion_data: PaymentToLeaveCreate,
    corrected_by: UUID,
) -> dict:
    """
    Convert an effective collection payment on an ACTIVE LoanCycle into a LEAVE
    daily status without modifying the original CollectionTransaction record.

    Prohibited for CLOSED LoanCycles, already superseded/converted payments,
    and dates where any other effective payment exists for the same cycle.
    """

    reason = conversion_data.reason.strip()
    if len(reason) < 3:
        raise ValueError(
            "Correction reason must contain at least 3 characters."
        )
    if len(reason) > 1000:
        raise ValueError(
            "Correction reason cannot exceed 1000 characters."
        )

    leave_reason = conversion_data.leave_reason
    if leave_reason is not None:
        leave_reason = leave_reason.strip()
        if len(leave_reason) > 500:
            raise ValueError(
                "Leave reason cannot exceed 500 characters."
            )
        if not leave_reason:
            leave_reason = None

    try:
        # ------------------------------------------
        # STEP 1: Read original transaction reference
        # ------------------------------------------

        original_reference = db.scalar(
            select(CollectionTransaction)
            .options(selectinload(CollectionTransaction.batch))
            .where(CollectionTransaction.id == transaction_id)
        )

        if original_reference is None:
            raise ValueError("Collection transaction not found.")

        customer_id = original_reference.batch.customer_id
        cycle_id = original_reference.loan_cycle_id

        cycle_reference = db.scalar(
            select(LoanCycle).where(LoanCycle.id == cycle_id)
        )
        if cycle_reference is None:
            raise ValueError("LoanCycle not found.")

        account_id = cycle_reference.account_id

        # ------------------------------------------
        # STEP 2: Lock Customer
        # ------------------------------------------

        customer = db.scalar(
            select(Customer)
            .where(Customer.id == customer_id)
            .with_for_update()
        )
        if customer is None:
            raise ValueError("Customer not found.")

        if customer.status != "ACTIVE":
            raise ValueError(
                "Leave cannot be marked for an inactive or blocked customer."
            )

        # ------------------------------------------
        # STEP 3: Lock Account
        # ------------------------------------------

        account = db.scalar(
            select(Account)
            .where(Account.id == account_id)
            .with_for_update()
        )
        if account is None:
            raise ValueError("Account not found.")

        if account.customer_id != customer_id:
            raise RuntimeError(
                "Financial data integrity error: "
                "transaction batch customer does not own "
                "the LoanCycle Account."
            )

        if account.status != "ACTIVE":
            raise ValueError(
                "Payment to Leave conversion is prohibited "
                "for an inactive or closed Account."
            )

        # ------------------------------------------
        # STEP 4: Lock LoanCycle & verify ACTIVE
        # ------------------------------------------

        cycle = db.scalar(
            select(LoanCycle)
            .where(LoanCycle.id == cycle_id)
            .with_for_update()
        )
        if cycle is None:
            raise ValueError("LoanCycle not found.")

        if cycle.status != "ACTIVE":
            raise ValueError(
                "Payment to Leave conversion is prohibited "
                "for a closed LoanCycle."
            )

        # ------------------------------------------
        # STEP 5: Lock original CollectionTransaction
        # ------------------------------------------

        original = db.scalar(
            select(CollectionTransaction)
            .options(selectinload(CollectionTransaction.batch))
            .where(CollectionTransaction.id == transaction_id)
            .with_for_update()
        )
        if original is None:
            raise ValueError("Collection transaction not found.")

        if original.loan_cycle_id != cycle.id:
            raise RuntimeError(
                "Transaction LoanCycle reference changed unexpectedly."
            )

        # ------------------------------------------
        # STEP 6: Reject converted or non-effective payments
        # ------------------------------------------

        already_converted = db.scalar(
            select(CollectionTransactionLeaveConversion.id).where(
                CollectionTransactionLeaveConversion.original_transaction_id
                == original.id
            )
        )
        if already_converted is not None:
            raise ValueError(
                "This payment has already been converted to Leave."
            )

        effective_transaction_id = db.scalar(
            select(CollectionTransaction.id).where(
                CollectionTransaction.id == original.id,
                is_effective_transaction_clause(),
            )
        )
        if effective_transaction_id is None:
            raise ValueError(
                "Only an effective payment can be converted to Leave; "
                "this transaction has already been corrected or superseded."
            )

        # ------------------------------------------
        # STEP 7: Validate leave date eligibility
        # ------------------------------------------

        collection_date = original.collection_date

        if collection_date > date.today():
            raise ValueError("Leave date cannot be in the future.")

        if collection_date <= cycle.disbursement_date:
            raise ValueError(
                "Leave date must be after the LoanCycle disbursement date."
            )

        # ------------------------------------------
        # STEP 8: Lock DailyAccountStatus & check same-day payments
        # ------------------------------------------

        existing_status = db.scalar(
            select(DailyAccountStatus)
            .where(
                DailyAccountStatus.loan_cycle_id == cycle.id,
                DailyAccountStatus.collection_date == collection_date,
            )
            .order_by(DailyAccountStatus.id)
            .with_for_update()
        )

        if existing_status is not None and existing_status.status == "LEAVE":
            raise ValueError(
                "Daily status for this date is already marked as LEAVE."
            )

        other_effective_count = (
            db.scalar(
                select(func.count(CollectionTransaction.id)).where(
                    CollectionTransaction.loan_cycle_id == cycle.id,
                    CollectionTransaction.collection_date == collection_date,
                    CollectionTransaction.id != original.id,
                    is_effective_transaction_clause(),
                )
            )
            or 0
        )

        if other_effective_count > 0:
            raise ValueError(
                "Cannot convert payment to Leave because another effective "
                "payment exists for this account on the same collection date."
            )

        # ------------------------------------------
        # STEP 9: Compute post-conversion financial summary for audit
        # ------------------------------------------

        current_total = get_effective_total_collected(db, cycle.id)
        original_amount = _money(original.amount)

        if current_total < original_amount:
            raise RuntimeError(
                "Financial data integrity error: "
                "original transaction is missing from "
                "the effective collection total."
            )

        converted_total = _money(current_total - original_amount)
        principal = _money(cycle.principal_amount)
        converted_outstanding = _money(principal - converted_total)

        # ------------------------------------------
        # STEP 10: Update or create DailyAccountStatus as LEAVE
        # ------------------------------------------

        if existing_status is None:
            previous_daily_status_str = "UNMARKED"
            old_daily_values = None

            daily_status = DailyAccountStatus(
                loan_cycle_id=cycle.id,
                collection_date=collection_date,
                status="LEAVE",
                leave_reason=leave_reason,
                created_by=corrected_by,
            )
            db.add(daily_status)
            db.flush()
        else:
            old_daily_values = _daily_status_old_values(existing_status)
            previous_daily_status_str = existing_status.status

            existing_status.status = "LEAVE"
            existing_status.leave_reason = leave_reason
            existing_status.updated_by = corrected_by
            daily_status = existing_status
            db.flush()

        # ------------------------------------------
        # STEP 11: Create immutable Payment->Leave conversion link
        # ------------------------------------------

        conversion = CollectionTransactionLeaveConversion(
            original_transaction_id=original.id,
            daily_account_status_id=daily_status.id,
            reason=reason,
            leave_reason=leave_reason,
            corrected_by=corrected_by,
        )
        db.add(conversion)
        db.flush()

        # ------------------------------------------
        # STEP 12: Write AuditLog entries
        # ------------------------------------------

        add_audit_log(
            db,
            record_type="DAILY_ACCOUNT_STATUS",
            record_id=daily_status.id,
            action="LEAVE_MARKED",
            modified_by=corrected_by,
            old_values=old_daily_values,
            new_values={
                "loan_cycle_id": str(cycle.id),
                "collection_date": str(collection_date),
                "status": "LEAVE",
                "leave_reason": leave_reason,
                "converted_from_transaction_id": str(original.id),
            },
            reason=leave_reason if leave_reason is not None else reason,
        )

        add_audit_log(
            db,
            record_type="COLLECTION_LEAVE_CONVERSION",
            record_id=conversion.id,
            action="CREATED",
            modified_by=corrected_by,
            old_values={
                "transaction_id": str(original.id),
                "amount": str(original_amount),
                "payment_method": original.payment_method,
                "collection_date": str(collection_date),
                "account_id": str(account.id),
                "loan_cycle_id": str(cycle.id),
                "previous_daily_status": previous_daily_status_str,
            },
            new_values={
                "daily_account_status_id": str(daily_status.id),
                "new_daily_status": "LEAVE",
                "leave_reason": leave_reason,
                "converted_total": str(converted_total),
                "outstanding": str(converted_outstanding),
            },
            reason=reason,
        )

        add_audit_log(
            db,
            record_type="COLLECTION_TRANSACTION",
            record_id=original.id,
            action="CONVERTED_TO_LEAVE",
            modified_by=corrected_by,
            old_values={
                "amount": str(original_amount),
                "payment_method": original.payment_method,
                "collection_date": str(collection_date),
                "previous_daily_status": previous_daily_status_str,
            },
            new_values={
                "conversion_id": str(conversion.id),
                "daily_account_status_id": str(daily_status.id),
                "new_daily_status": "LEAVE",
                "leave_reason": leave_reason,
            },
            reason=reason,
        )

        # ------------------------------------------
        # STEP 13: Commit atomically
        # ------------------------------------------

        conversion_id = conversion.id
        daily_status_id = daily_status.id

        db.commit()

        saved_conversion = db.scalar(
            select(CollectionTransactionLeaveConversion).where(
                CollectionTransactionLeaveConversion.id == conversion_id
            )
        )

        return {
            "conversion_id": saved_conversion.id,
            "original_transaction_id": saved_conversion.original_transaction_id,
            "daily_account_status_id": daily_status_id,
            "collection_date": collection_date,
            "account_id": account.id,
            "loan_cycle_id": cycle.id,
            "status": "LEAVE",
            "reason": saved_conversion.reason,
            "leave_reason": saved_conversion.leave_reason,
            "corrected_at": saved_conversion.corrected_at,
            "corrected_by": saved_conversion.corrected_by,
        }

    except IntegrityError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise