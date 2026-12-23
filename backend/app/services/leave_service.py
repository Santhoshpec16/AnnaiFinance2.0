from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.account import Account
from app.models.loan_cycle import LoanCycle
from app.models.daily_account_status import DailyAccountStatus
from app.services.audit_service import add_audit_log


def _validate_leave_input(
    collection_date: date,
    reason: str | None,
) -> str | None:
    if collection_date > date.today():
        raise ValueError("Leave date cannot be in the future.")

    if reason is not None:
        reason = reason.strip()

        if len(reason) > 500:
            raise ValueError(
                "Leave reason cannot exceed 500 characters."
            )

        if not reason:
            reason = None

    return reason


def _create_leave_statuses(
    db: Session,
    *,
    cycles: list[LoanCycle],
    collection_date: date,
    marked_by: UUID,
    reason: str | None,
    reasons_by_cycle_id: dict[UUID, str | None] | None = None,
    existing_statuses_map: dict[UUID, DailyAccountStatus] | None = None,
) -> dict:
    """
    Create LEAVE statuses for eligible LoanCycles that do not
    already have a DailyAccountStatus for the selected date.

    Existing COLLECTED and LEAVE statuses are preserved.
    """

    cycle_ids = [cycle.id for cycle in cycles]

    if existing_statuses_map is not None:
        existing_statuses = existing_statuses_map
    else:
        existing_statuses = {}

        if cycle_ids:
            statuses = db.scalars(
                select(DailyAccountStatus)
                .where(
                    DailyAccountStatus.loan_cycle_id.in_(cycle_ids),
                    DailyAccountStatus.collection_date == collection_date,
                )
                .order_by(DailyAccountStatus.loan_cycle_id)
                .with_for_update()
            ).all()

            existing_statuses = {
                status.loan_cycle_id: status
                for status in statuses
            }

    created_statuses = []
    skipped_count = 0

    for cycle in cycles:

        # Repayment starts the day after disbursement.
        if collection_date <= cycle.disbursement_date:
            continue

        # Never overwrite an existing status.
        if cycle.id in existing_statuses:
            skipped_count += 1
            continue

        cycle_reason = (
            reasons_by_cycle_id[cycle.id]
            if reasons_by_cycle_id is not None and cycle.id in reasons_by_cycle_id
            else reason
        )

        daily_status = DailyAccountStatus(
            loan_cycle_id=cycle.id,
            collection_date=collection_date,
            status="LEAVE",
            leave_reason=cycle_reason,
            created_by=marked_by,
        )

        db.add(daily_status)
        db.flush()

        add_audit_log(
            db,
            record_type="DAILY_ACCOUNT_STATUS",
            record_id=daily_status.id,
            action="LEAVE_MARKED",
            modified_by=marked_by,
            new_values={
                "loan_cycle_id": str(cycle.id),
                "collection_date": str(collection_date),
                "status": "LEAVE",
                "leave_reason": cycle_reason,
            },
            reason=cycle_reason,
        )

        created_statuses.append({
            "id": str(daily_status.id),
            "loan_cycle_id": str(cycle.id),
            "collection_date": str(collection_date),
            "status": "LEAVE",
            "leave_reason": cycle_reason,
        })

    return {
        "collection_date": str(collection_date),
        "created_count": len(created_statuses),
        "skipped_count": skipped_count,
        "statuses": created_statuses,
    }


def normalize_leave_reason(
    collection_date: date,
    reason: str | None,
) -> str | None:
    return _validate_leave_input(collection_date, reason)


def validate_leave_actions_in_transaction(
    *,
    customer_id: UUID,
    collection_date: date,
    leave_actions,
    accounts_by_id: dict[UUID, Account],
    active_cycles_by_account_id: dict[UUID, LoanCycle],
) -> tuple[list[LoanCycle], dict[UUID, str | None]]:
    """
    Validate account-level leave actions inside a caller-managed transaction.

    Does not commit or roll back.
    """

    seen_account_ids: set[UUID] = set()
    validated_cycles: list[LoanCycle] = []
    reasons_by_cycle_id: dict[UUID, str | None] = {}

    for action in leave_actions:
        account_id = action.account_id

        if account_id in seen_account_ids:
            raise ValueError(
                "Duplicate leave action for the same account in one submission."
            )
        seen_account_ids.add(account_id)

        normalized_reason = _validate_leave_input(
            collection_date,
            action.reason,
        )

        account = accounts_by_id.get(account_id)
        if account is None:
            raise ValueError("Account not found.")

        if account.customer_id != customer_id:
            raise ValueError(
                "An account in leave actions does not belong "
                "to the selected customer."
            )

        if account.status != "ACTIVE":
            raise ValueError("Account is not active.")

        cycle = active_cycles_by_account_id.get(account_id)
        if cycle is None:
            raise ValueError(
                "Account does not have an active LoanCycle."
            )

        if collection_date <= cycle.disbursement_date:
            raise ValueError(
                "Leave date must be after the LoanCycle disbursement date."
            )

        validated_cycles.append(cycle)
        reasons_by_cycle_id[cycle.id] = normalized_reason

    return validated_cycles, reasons_by_cycle_id


def apply_account_leaves_in_transaction(
    db: Session,
    *,
    cycles: list[LoanCycle],
    collection_date: date,
    marked_by: UUID,
    reasons_by_cycle_id: dict[UUID, str | None],
    existing_statuses_map: dict[UUID, DailyAccountStatus],
) -> dict:
    """
    Create LEAVE DailyAccountStatus rows inside a caller-managed transaction.

    Does not commit or roll back.
    """

    if not cycles:
        return {
            "collection_date": str(collection_date),
            "created_count": 0,
            "skipped_count": 0,
            "statuses": [],
        }

    return _create_leave_statuses(
        db,
        cycles=cycles,
        collection_date=collection_date,
        marked_by=marked_by,
        reason=None,
        reasons_by_cycle_id=reasons_by_cycle_id,
        existing_statuses_map=existing_statuses_map,
    )


def mark_customer_leave(
    db: Session,
    *,
    customer_id: UUID,
    collection_date: date,
    marked_by: UUID,
    reason: str | None = None,
) -> dict:

    reason = _validate_leave_input(collection_date, reason)

    try:
        # ------------------------------------------
        # STEP 1: Lock Customer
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
        # STEP 2: Find customer's active Accounts
        # ------------------------------------------

        account_ids = db.scalars(
            select(Account.id)
            .where(
                Account.customer_id == customer_id,
                Account.status == "ACTIVE",
            )
            .order_by(Account.id)
        ).all()

        if not account_ids:
            db.commit()

            return {
                "customer_id": str(customer_id),
                "collection_date": str(collection_date),
                "created_count": 0,
                "skipped_count": 0,
                "statuses": [],
            }

        # ------------------------------------------
        # STEP 3: Lock Accounts
        # ------------------------------------------

        accounts = db.scalars(
            select(Account)
            .where(Account.id.in_(account_ids))
            .order_by(Account.id)
            .with_for_update()
        ).all()

        locked_account_ids = [account.id for account in accounts]

        # ------------------------------------------
        # STEP 4: Lock active LoanCycles
        # ------------------------------------------

        cycles = db.scalars(
            select(LoanCycle)
            .where(
                LoanCycle.account_id.in_(locked_account_ids),
                LoanCycle.status == "ACTIVE",
            )
            .order_by(LoanCycle.id)
            .with_for_update()
        ).all()

        # ------------------------------------------
        # STEP 5: Create LEAVE statuses
        # ------------------------------------------

        result = _create_leave_statuses(
            db,
            cycles=cycles,
            collection_date=collection_date,
            marked_by=marked_by,
            reason=reason,
        )

        # ------------------------------------------
        # STEP 6: Commit atomically
        # ------------------------------------------

        db.commit()

        return {
            "customer_id": str(customer_id),
            **result,
        }

    except IntegrityError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


def mark_account_leave(
    db: Session,
    *,
    account_id: UUID,
    collection_date: date,
    marked_by: UUID,
    reason: str | None = None,
) -> dict:

    reason = _validate_leave_input(collection_date, reason)

    try:
        # ------------------------------------------
        # STEP 1: Find Account's Customer
        # ------------------------------------------

        account_reference = db.scalar(
            select(Account)
            .where(Account.id == account_id)
        )

        if account_reference is None:
            raise ValueError("Account not found.")

        customer_id = account_reference.customer_id

        # ------------------------------------------
        # STEP 2: Lock Customer first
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

        if account.status != "ACTIVE":
            raise ValueError("Account is not active.")

        # ------------------------------------------
        # STEP 4: Lock active LoanCycle
        # ------------------------------------------

        cycles = db.scalars(
            select(LoanCycle)
            .where(
                LoanCycle.account_id == account_id,
                LoanCycle.status == "ACTIVE",
            )
            .order_by(LoanCycle.id)
            .with_for_update()
        ).all()

        if not cycles:
            raise ValueError(
                "Account does not have an active LoanCycle."
            )

        # ------------------------------------------
        # STEP 5: Validate date eligibility
        # ------------------------------------------

        eligible_cycles = [
            cycle
            for cycle in cycles
            if collection_date > cycle.disbursement_date
        ]

        if not eligible_cycles:
            raise ValueError(
                "Leave date must be after the LoanCycle disbursement date."
            )

        # ------------------------------------------
        # STEP 6: Create LEAVE status
        # ------------------------------------------

        result = _create_leave_statuses(
            db,
            cycles=eligible_cycles,
            collection_date=collection_date,
            marked_by=marked_by,
            reason=reason,
        )

        # ------------------------------------------
        # STEP 7: Commit atomically
        # ------------------------------------------

        db.commit()

        return {
            "account_id": str(account_id),
            **result,
        }

    except IntegrityError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise