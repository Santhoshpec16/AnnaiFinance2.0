from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.loan_cycle import LoanCycle
from app.models.collection_batch import CollectionBatch
from app.models.collection_transaction import CollectionTransaction
from app.models.customer_submission_idempotency import (
    CustomerSubmissionIdempotency,
)
from app.models.daily_account_status import DailyAccountStatus

from app.core.timezone import get_ist_today
from app.schemas.collection import (
    CollectionBatchCreate,
    CollectionPaymentCreate,
    CompleteCustomerCollectionCreate,
    CompleteCustomerCollectionResponse,
    CustomerCollectionSubmissionCreate,
    CustomerCollectionSubmissionResponse,
)

from app.services.audit_service import add_audit_log
from app.services.collection_financial_service import (
    get_effective_total_collected,
)
from app.services.leave_service import (
    apply_account_leaves_in_transaction,
    normalize_leave_reason,
    validate_leave_actions_in_transaction,
)


# ==================================================
# HELPERS
# ==================================================

def _money(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(
        Decimal("0.01")
    )


def _canonical_payload(
    customer_id: UUID,
    collection_date: date,
    payments,
):
    """
    Normalize a collection payload for idempotency.

    Payment ordering does not affect payload identity.
    Duplicate payments remain separate entries.
    """

    normalized_payments = sorted(
        (
            str(payment.loan_cycle_id),
            _money(payment.amount),
            payment.payment_method,
        )
        for payment in payments
    )

    return (
        str(customer_id),
        collection_date,
        tuple(normalized_payments),
    )


def _stored_batch_payload(batch: CollectionBatch):
    """
    Build the normalized payload from a stored batch.
    """

    if not batch.transactions:
        return None

    collection_date = batch.transactions[0].collection_date

    return _canonical_payload(
        batch.customer_id,
        collection_date,
        batch.transactions,
    )


def _get_batch_by_idempotency_key(
    db: Session,
    idempotency_key: UUID,
):
    return db.scalar(
        select(CollectionBatch)
        .options(
            selectinload(CollectionBatch.transactions)
        )
        .where(
            CollectionBatch.idempotency_key == idempotency_key
        )
    )


def _get_batch_by_id(
    db: Session,
    batch_id: UUID,
):
    return db.scalar(
        select(CollectionBatch)
        .options(
            selectinload(CollectionBatch.transactions)
        )
        .where(
            CollectionBatch.id == batch_id
        )
    )


def _get_idempotency_record(
    db: Session,
    idempotency_key: UUID,
) -> CustomerSubmissionIdempotency | None:
    return db.scalar(
        select(CustomerSubmissionIdempotency).where(
            CustomerSubmissionIdempotency.idempotency_key == idempotency_key
        )
    )


def _get_batch_audit_log(
    db: Session,
    batch_id: UUID,
) -> AuditLog | None:
    return db.scalar(
        select(AuditLog).where(
            AuditLog.record_type == "COLLECTION_BATCH",
            AuditLog.record_id == batch_id,
        )
    )


def _resolve_existing_batch(
    db: Session,
    existing_batch: CollectionBatch,
    requested_payload,
):
    """
    Return an existing batch if its payload matches.

    Raise ValueError if the same idempotency key
    was previously used for a different payload.
    """

    batch_audit = _get_batch_audit_log(db, existing_batch.id)
    if (
        batch_audit is not None
        and isinstance(batch_audit.new_values, dict)
        and batch_audit.new_values.get("leave_action_count", 0) > 0
    ):
        db.rollback()
        raise ValueError(
            "Idempotency key already exists "
            "with a different collection payload."
        )

    existing_payload = _stored_batch_payload(
        existing_batch
    )

    if existing_payload != requested_payload:
        db.rollback()
        raise ValueError(
            "Idempotency key already exists "
            "with a different collection payload."
        )

    batch_id = existing_batch.id
    db.rollback()
    return _get_batch_by_id(db, batch_id)


def _resolve_existing_idempotency_for_batch(
    db: Session,
    existing_idempotency: CustomerSubmissionIdempotency,
    requested_canonical_payload: dict,
):
    if existing_idempotency.canonical_payload != requested_canonical_payload:
        db.rollback()
        raise ValueError(
            "Idempotency key already exists "
            "with a different collection payload."
        )

    if existing_idempotency.batch_id is None:
        db.rollback()
        raise ValueError(
            "Idempotency key already exists "
            "with a different collection payload."
        )

    batch_id = existing_idempotency.batch_id
    db.rollback()
    return _get_batch_by_id(db, batch_id)


def _validate_and_aggregate_payments_in_transaction(
    db: Session,
    *,
    customer_id: UUID,
    collection_date: date,
    payments,
    cycle_map: dict[UUID, LoanCycle],
    account_map: dict[UUID, Account],
) -> dict[UUID, Decimal]:
    requested_totals = defaultdict(
        lambda: Decimal("0.00")
    )

    for payment in payments:

        cycle = cycle_map[payment.loan_cycle_id]
        account = account_map[cycle.account_id]

        # Customer ownership validation.
        if account.customer_id != customer_id:
            raise ValueError(
                "A LoanCycle does not belong "
                "to the selected customer."
            )

        # Account validation.
        if account.status != "ACTIVE":
            raise ValueError(
                f"Account {account.account_number} "
                "is not active."
            )

        # LoanCycle validation.
        if cycle.status != "ACTIVE":
            raise ValueError(
                f"LoanCycle {cycle.cycle_number} "
                "is not active."
            )

        # Collection cannot occur on disbursement day.
        minimum_collection_date = (
            cycle.disbursement_date
            + timedelta(days=1)
        )

        if collection_date < minimum_collection_date:
            raise ValueError(
                "Collection date must be after "
                "the LoanCycle disbursement date."
            )

        # Validate individual payment amount.
        daily_amount = _money(cycle.daily_collection_amount)
        payment_amount = _money(payment.amount)

        if payment_amount < daily_amount:
            raise ValueError(
                "Payment must be at least one full "
                f"daily collection of ₹{daily_amount}."
            )

        if payment_amount % daily_amount != 0:
            raise ValueError(
                "Payment must be an exact whole-number "
                f"multiple of ₹{daily_amount}."
            )

        requested_totals[cycle.id] += payment_amount

    # Prevent overpayment.
    for cycle_id, requested_amount in requested_totals.items():

        cycle = cycle_map[cycle_id]

        total_collected = get_effective_total_collected(
            db,
            cycle.id,
        )

        principal = _money(cycle.principal_amount)
        outstanding = _money(principal - total_collected)

        if outstanding < Decimal("0.00"):
            raise RuntimeError(
                "Financial data integrity error: "
                "outstanding balance is negative."
            )

        if requested_amount > outstanding:
            account = account_map[cycle.account_id]

            raise ValueError(
                "Payment exceeds outstanding balance "
                f"for Account {account.account_number}. "
                f"Outstanding: ₹{outstanding}, "
                f"Requested: ₹{requested_amount}."
            )

    return requested_totals


def _validate_payment_leave_overrides(
    *,
    requested_totals: dict[UUID, Decimal],
    status_map: dict[UUID, DailyAccountStatus],
    confirm_leave_override: bool,
):
    for cycle_id in requested_totals:
        existing_status = status_map.get(cycle_id)

        if (
            existing_status is not None
            and existing_status.status == "LEAVE"
            and not confirm_leave_override
        ):
            raise ValueError(
                "This date is already marked as LEAVE. "
                "Explicit confirmation is required "
                "to record a collection."
            )


def _record_payments_and_collected_statuses_in_transaction(
    db: Session,
    *,
    batch: CollectionBatch,
    payments,
    requested_totals: dict[UUID, Decimal],
    collection_date: date,
    status_map: dict[UUID, DailyAccountStatus],
    submitted_by: UUID,
):
    for payment in payments:

        transaction = CollectionTransaction(
            batch_id=batch.id,
            loan_cycle_id=payment.loan_cycle_id,
            amount=_money(payment.amount),
            payment_method=payment.payment_method,
            collection_date=collection_date,
            created_by=submitted_by,
        )

        db.add(transaction)
        db.flush()

        add_audit_log(
            db,
            record_type="COLLECTION_TRANSACTION",
            record_id=transaction.id,
            action="CREATED",
            modified_by=submitted_by,
            new_values={
                "batch_id": str(batch.id),
                "loan_cycle_id": str(payment.loan_cycle_id),
                "amount": str(_money(payment.amount)),
                "payment_method": payment.payment_method,
                "collection_date": str(collection_date),
            },
        )

    for cycle_id in requested_totals:

        existing_status = status_map.get(cycle_id)

        if existing_status is None:

            daily_status = DailyAccountStatus(
                loan_cycle_id=cycle_id,
                collection_date=collection_date,
                status="COLLECTED",
                leave_reason=None,
                created_by=submitted_by,
            )

            db.add(daily_status)
            db.flush()

            add_audit_log(
                db,
                record_type="DAILY_ACCOUNT_STATUS",
                record_id=daily_status.id,
                action="COLLECTION_MARKED",
                modified_by=submitted_by,
                new_values={
                    "loan_cycle_id": str(cycle_id),
                    "collection_date": str(collection_date),
                    "status": "COLLECTED",
                },
            )

        elif existing_status.status == "LEAVE":

            old_values = {
                "status": existing_status.status,
                "leave_reason": existing_status.leave_reason,
                "created_by": str(existing_status.created_by),
                "created_at": (
                    existing_status.created_at.isoformat()
                    if existing_status.created_at
                    else None
                ),
                "updated_by": (
                    str(existing_status.updated_by)
                    if existing_status.updated_by
                    else None
                ),
                "updated_at": (
                    existing_status.updated_at.isoformat()
                    if existing_status.updated_at
                    else None
                ),
            }

            existing_status.status = "COLLECTED"
            existing_status.leave_reason = None
            existing_status.updated_by = submitted_by

            add_audit_log(
                db,
                record_type="DAILY_ACCOUNT_STATUS",
                record_id=existing_status.id,
                action="LEAVE_OVERRIDDEN_BY_COLLECTION",
                modified_by=submitted_by,
                old_values=old_values,
                new_values={
                    "status": "COLLECTED",
                    "loan_cycle_id": str(cycle_id),
                    "collection_date": str(collection_date),
                },
                reason=(
                    "Explicitly confirmed collection "
                    "overriding previous leave."
                ),
            )


# ==================================================
# CREATE COLLECTION BATCH
# ==================================================

def create_collection_batch(
    db: Session,
    batch_data: CollectionBatchCreate,
    submitted_by: UUID,
):
    """
    Create one customer collection batch.

    Supports:

    - Multiple accounts in one batch.
    - Multiple payments against the same LoanCycle.
    - CASH and UPI payments.
    - Backdated collections.
    - Idempotent request replay.
    - Correction-aware outstanding calculations.
    - Atomic DailyAccountStatus updates.
    - Account and LoanCycle row locking.
    - Audit logging.

    All financial operations are committed atomically.
    """

    # Prepare payload before entering transaction handling.
    requested_payload = _canonical_payload(
        batch_data.customer_id,
        batch_data.collection_date,
        batch_data.payments,
    )
    requested_canonical = _canonical_submission_payload(
        batch_data.customer_id,
        batch_data.collection_date,
        batch_data.payments,
        [],
        batch_data.confirm_leave_override,
    )

    try:

        # ------------------------------------------
        # STEP 1: Validate collection date
        # ------------------------------------------

        if batch_data.collection_date > date.today():
            raise ValueError(
                "Collection date cannot be in the future."
            )

        # ------------------------------------------
        # STEP 2: Initial idempotency check
        # ------------------------------------------

        existing_idempotency = _get_idempotency_record(
            db,
            batch_data.idempotency_key,
        )

        if existing_idempotency is not None:
            return _resolve_existing_idempotency_for_batch(
                db,
                existing_idempotency,
                requested_canonical,
            )

        existing_batch = _get_batch_by_idempotency_key(
            db,
            batch_data.idempotency_key,
        )

        if existing_batch is not None:
            return _resolve_existing_batch(
                db,
                existing_batch,
                requested_payload,
            )

        # ------------------------------------------
        # STEP 3: Lock and validate Customer
        # ------------------------------------------

        customer = db.scalar(
            select(Customer)
            .where(
                Customer.id == batch_data.customer_id
            )
            .with_for_update()
        )

        if customer is None:
            raise ValueError("Customer not found.")

        if customer.status != "ACTIVE":
            raise ValueError(
                "Collections cannot be recorded for "
                "an inactive or blocked customer."
            )

        # ------------------------------------------
        # STEP 4: Collect requested LoanCycle IDs
        # ------------------------------------------

        requested_cycle_ids = {
            payment.loan_cycle_id
            for payment in batch_data.payments
        }

        if not requested_cycle_ids:
            raise ValueError(
                "At least one payment is required."
            )

        # Read cycle/account mapping before acquiring
        # Account and LoanCycle locks.
        initial_cycles = db.scalars(
            select(LoanCycle).where(
                LoanCycle.id.in_(requested_cycle_ids)
            )
        ).all()

        if len(initial_cycles) != len(requested_cycle_ids):
            raise ValueError(
                "One or more LoanCycles were not found."
            )

        account_ids = sorted(
            {
                cycle.account_id
                for cycle in initial_cycles
            },
            key=str,
        )

        cycle_ids = sorted(
            requested_cycle_ids,
            key=str,
        )

        # ------------------------------------------
        # STEP 5: Lock Accounts first
        # ------------------------------------------

        accounts = db.scalars(
            select(Account)
            .where(
                Account.id.in_(account_ids)
            )
            .order_by(Account.id)
            .with_for_update()
        ).all()

        account_map = {
            account.id: account
            for account in accounts
        }

        if len(account_map) != len(account_ids):
            raise ValueError(
                "One or more accounts were not found."
            )

        # ------------------------------------------
        # STEP 6: Lock LoanCycles second
        # ------------------------------------------

        cycles = db.scalars(
            select(LoanCycle)
            .where(
                LoanCycle.id.in_(cycle_ids)
            )
            .order_by(LoanCycle.id)
            .with_for_update()
        ).all()

        cycle_map = {
            cycle.id: cycle
            for cycle in cycles
        }

        if len(cycle_map) != len(cycle_ids):
            raise ValueError(
                "One or more LoanCycles were not found."
            )

        # ------------------------------------------
        # STEP 7: Recheck idempotency
        # ------------------------------------------

        # Another request may have completed while
        # this request was waiting for row locks.

        existing_idempotency = _get_idempotency_record(
            db,
            batch_data.idempotency_key,
        )

        if existing_idempotency is not None:
            return _resolve_existing_idempotency_for_batch(
                db,
                existing_idempotency,
                requested_canonical,
            )

        existing_batch = _get_batch_by_idempotency_key(
            db,
            batch_data.idempotency_key,
        )

        if existing_batch is not None:
            return _resolve_existing_batch(
                db,
                existing_batch,
                requested_payload,
            )

        # ------------------------------------------
        # STEP 8 & 9: Validate payments & overpayment
        # ------------------------------------------

        requested_totals = _validate_and_aggregate_payments_in_transaction(
            db,
            customer_id=batch_data.customer_id,
            collection_date=batch_data.collection_date,
            payments=batch_data.payments,
            cycle_map=cycle_map,
            account_map=account_map,
        )

        # ------------------------------------------
        # STEP 10: Lock existing daily statuses
        # ------------------------------------------

        statuses = db.scalars(
            select(DailyAccountStatus)
            .where(
                DailyAccountStatus.loan_cycle_id.in_(
                    cycle_ids
                ),
                DailyAccountStatus.collection_date
                == batch_data.collection_date,
            )
            .order_by(DailyAccountStatus.loan_cycle_id)
            .with_for_update()
        ).all()

        status_map = {
            status.loan_cycle_id: status
            for status in statuses
        }

        # ------------------------------------------
        # STEP 11: Validate leave overrides
        # ------------------------------------------

        _validate_payment_leave_overrides(
            requested_totals=requested_totals,
            status_map=status_map,
            confirm_leave_override=batch_data.confirm_leave_override,
        )

        # ------------------------------------------
        # STEP 12: Create CollectionBatch
        # ------------------------------------------

        batch = CollectionBatch(
            customer_id=batch_data.customer_id,
            idempotency_key=batch_data.idempotency_key,
            submitted_by=submitted_by,
        )

        db.add(batch)
        db.flush()

        # ------------------------------------------
        # STEP 13 & 14: Create transactions & statuses
        # ------------------------------------------

        _record_payments_and_collected_statuses_in_transaction(
            db,
            batch=batch,
            payments=batch_data.payments,
            requested_totals=requested_totals,
            collection_date=batch_data.collection_date,
            status_map=status_map,
            submitted_by=submitted_by,
        )

        # ------------------------------------------
        # STEP 15: Audit batch & store idempotency
        # ------------------------------------------

        add_audit_log(
            db,
            record_type="COLLECTION_BATCH",
            record_id=batch.id,
            action="CREATED",
            modified_by=submitted_by,
            new_values={
                "customer_id": str(batch.customer_id),
                "transaction_count": len(
                    batch_data.payments
                ),
                "collection_date": str(
                    batch_data.collection_date
                ),
            },
        )

        batch_transactions = list(
            db.scalars(
                select(CollectionTransaction)
                .where(CollectionTransaction.batch_id == batch.id)
                .order_by(
                    CollectionTransaction.collected_at,
                    CollectionTransaction.id,
                )
            ).all()
        )

        response_model = CustomerCollectionSubmissionResponse.model_validate(
            _build_customer_submission_response(
                submission_type="PAYMENT_ONLY",
                batch=batch,
                transactions=batch_transactions,
                customer_id=batch.customer_id,
                idempotency_key=batch.idempotency_key,
                submitted_by=submitted_by,
                submitted_at=batch.submitted_at,
                collection_date=batch_data.collection_date,
                leave_result={
                    "created_count": 0,
                    "skipped_count": 0,
                    "statuses": [],
                },
            )
        )

        idempotency_record = CustomerSubmissionIdempotency(
            idempotency_key=batch_data.idempotency_key,
            customer_id=batch_data.customer_id,
            canonical_payload=requested_canonical,
            submission_type="PAYMENT_ONLY",
            batch_id=batch.id,
            response_data=response_model.model_dump(mode="json"),
        )
        db.add(idempotency_record)
        db.flush()

        # ------------------------------------------
        # STEP 16: Commit atomically
        # ------------------------------------------

        db.commit()

        return _get_batch_by_idempotency_key(
            db,
            batch_data.idempotency_key,
        )

    except IntegrityError:

        db.rollback()

        # A concurrent request may have inserted
        # the same idempotency key.

        existing_idempotency = _get_idempotency_record(
            db,
            batch_data.idempotency_key,
        )

        if existing_idempotency is not None:
            return _resolve_existing_idempotency_for_batch(
                db,
                existing_idempotency,
                requested_canonical,
            )

        existing_batch = _get_batch_by_idempotency_key(
            db,
            batch_data.idempotency_key,
        )

        if existing_batch is not None:
            return _resolve_existing_batch(
                db,
                existing_batch,
                requested_payload,
            )

        # Other integrity errors must not be hidden.
        raise

    except Exception:

        db.rollback()
        raise


# ==================================================
# COMBINED ATOMIC CUSTOMER SUBMISSION
# ==================================================

def _canonical_submission_payload(
    customer_id: UUID,
    collection_date: date,
    payments,
    leave_actions,
    confirm_leave_override: bool,
) -> dict:
    normalized_payments = [
        {
            "loan_cycle_id": loan_cycle_id,
            "amount": amount,
            "payment_method": payment_method,
        }
        for loan_cycle_id, amount, payment_method in sorted(
            (
                str(payment.loan_cycle_id),
                str(_money(payment.amount)),
                payment.payment_method,
            )
            for payment in payments
        )
    ]

    normalized_leaves = [
        {
            "account_id": account_id,
            "reason": reason,
        }
        for account_id, reason in sorted(
            (
                str(action.account_id),
                normalize_leave_reason(collection_date, action.reason),
            )
            for action in leave_actions
        )
    ]

    return {
        "customer_id": str(customer_id),
        "collection_date": str(collection_date),
        "confirm_leave_override": bool(confirm_leave_override),
        "payments": normalized_payments,
        "leave_actions": normalized_leaves,
    }


def _build_customer_submission_response(
    *,
    submission_type: str,
    batch: CollectionBatch | None,
    transactions: list[CollectionTransaction] | None = None,
    customer_id: UUID,
    idempotency_key: UUID,
    submitted_by: UUID,
    submitted_at: datetime,
    collection_date: date,
    leave_result: dict,
) -> dict:
    tx_list = (
        list(transactions)
        if transactions is not None
        else (list(batch.transactions or []) if batch is not None else [])
    )
    total_payment_amount = _money(
        sum(
            (Decimal(str(tx.amount)) for tx in tx_list),
            Decimal("0.00"),
        )
    )

    return {
        "success": True,
        "submission_type": submission_type,
        "batch_id": batch.id if batch is not None else None,
        "customer_id": customer_id,
        "idempotency_key": idempotency_key,
        "collection_date": collection_date,
        "submitted_by": submitted_by,
        "submitted_at": submitted_at,
        "total_payment_amount": total_payment_amount,
        "transaction_count": len(tx_list),
        "transactions": tx_list,
        "leave_actions": {
            "created_count": leave_result.get("created_count", 0),
            "skipped_count": leave_result.get("skipped_count", 0),
            "statuses": leave_result.get("statuses", []),
        },
    }


def _resolve_existing_customer_submission_idempotency(
    db: Session,
    existing_idempotency: CustomerSubmissionIdempotency,
    requested_payload: dict,
) -> dict:
    if existing_idempotency.canonical_payload != requested_payload:
        db.rollback()
        raise ValueError(
            "Idempotency key already exists "
            "with a different collection payload."
        )

    replayed_response = CustomerCollectionSubmissionResponse.model_validate(
        existing_idempotency.response_data
    ).model_dump()

    db.rollback()
    return replayed_response


def _resolve_existing_legacy_batch_for_submission(
    db: Session,
    existing_batch: CollectionBatch,
    requested_payload: dict,
) -> dict:
    if requested_payload["leave_actions"]:
        db.rollback()
        raise ValueError(
            "Idempotency key already exists "
            "with a different collection payload."
        )

    legacy_requested_tuple = (
        requested_payload["customer_id"],
        date.fromisoformat(requested_payload["collection_date"]),
        tuple(
            sorted(
                (
                    p["loan_cycle_id"],
                    _money(Decimal(p["amount"])),
                    p["payment_method"],
                )
                for p in requested_payload["payments"]
            )
        ),
    )

    existing_legacy_tuple = _stored_batch_payload(existing_batch)
    if existing_legacy_tuple != legacy_requested_tuple:
        db.rollback()
        raise ValueError(
            "Idempotency key already exists "
            "with a different collection payload."
        )

    replayed_response = CustomerCollectionSubmissionResponse.model_validate(
        _build_customer_submission_response(
            submission_type="PAYMENT_ONLY",
            batch=existing_batch,
            customer_id=existing_batch.customer_id,
            idempotency_key=existing_batch.idempotency_key,
            submitted_by=existing_batch.submitted_by,
            submitted_at=existing_batch.submitted_at,
            collection_date=date.fromisoformat(
                requested_payload["collection_date"]
            ),
            leave_result={
                "created_count": 0,
                "skipped_count": 0,
                "statuses": [],
            },
        )
    ).model_dump()

    db.rollback()
    return replayed_response


def create_customer_submission(
    db: Session,
    submission_data: CustomerCollectionSubmissionCreate,
    submitted_by: UUID,
) -> dict:
    """
    Atomically process one customer's combined collection submission
    (payments across accounts and/or leave actions across other accounts)
    inside a single database transaction.

    Leave-only submissions do NOT create CollectionBatch or
    CollectionTransaction records.
    """

    if submission_data.collection_date > date.today():
        raise ValueError(
            "Collection date cannot be in the future."
        )

    if (
        not submission_data.payments
        and not submission_data.leave_actions
    ):
        raise ValueError(
            "At least one payment or leave action is required."
        )

    seen_leave_accounts: set[UUID] = set()
    for action in submission_data.leave_actions:
        if action.account_id in seen_leave_accounts:
            raise ValueError(
                "Duplicate leave action for the same account "
                "in one submission."
            )
        seen_leave_accounts.add(action.account_id)

    has_payments = bool(submission_data.payments)
    has_leaves = bool(submission_data.leave_actions)
    submission_type = (
        "COMBINED"
        if has_payments and has_leaves
        else "PAYMENT_ONLY"
        if has_payments
        else "LEAVE_ONLY"
    )

    requested_payload = _canonical_submission_payload(
        submission_data.customer_id,
        submission_data.collection_date,
        submission_data.payments,
        submission_data.leave_actions,
        submission_data.confirm_leave_override,
    )

    try:

        # ------------------------------------------
        # STEP 1: Initial idempotency check
        # ------------------------------------------

        existing_idempotency = _get_idempotency_record(
            db,
            submission_data.idempotency_key,
        )

        if existing_idempotency is not None:
            return _resolve_existing_customer_submission_idempotency(
                db,
                existing_idempotency,
                requested_payload,
            )

        existing_batch = _get_batch_by_idempotency_key(
            db,
            submission_data.idempotency_key,
        )

        if existing_batch is not None:
            return _resolve_existing_legacy_batch_for_submission(
                db,
                existing_batch,
                requested_payload,
            )

        # ------------------------------------------
        # STEP 2: Lock and validate Customer
        # ------------------------------------------

        customer = db.scalar(
            select(Customer)
            .where(Customer.id == submission_data.customer_id)
            .with_for_update()
        )

        if customer is None:
            raise ValueError("Customer not found.")

        if customer.status != "ACTIVE":
            raise ValueError(
                "Collections cannot be recorded for "
                "an inactive or blocked customer."
            )

        # ------------------------------------------
        # STEP 3: Discover involved Accounts
        # ------------------------------------------

        payment_cycle_ids = {
            payment.loan_cycle_id
            for payment in submission_data.payments
        }

        payment_account_ids: set[UUID] = set()
        if payment_cycle_ids:
            initial_payment_cycles = db.scalars(
                select(LoanCycle).where(
                    LoanCycle.id.in_(payment_cycle_ids)
                )
            ).all()

            if len(initial_payment_cycles) != len(payment_cycle_ids):
                raise ValueError(
                    "One or more LoanCycles were not found."
                )

            payment_account_ids = {
                cycle.account_id
                for cycle in initial_payment_cycles
            }

        leave_account_ids = {
            action.account_id
            for action in submission_data.leave_actions
        }

        all_account_ids = sorted(
            payment_account_ids | leave_account_ids,
            key=str,
        )

        # ------------------------------------------
        # STEP 4: Lock all involved Accounts first
        # ------------------------------------------

        accounts = (
            db.scalars(
                select(Account)
                .where(Account.id.in_(all_account_ids))
                .order_by(Account.id)
                .with_for_update()
            ).all()
            if all_account_ids
            else []
        )

        account_map = {
            account.id: account
            for account in accounts
        }

        for leave_account_id in leave_account_ids:
            if leave_account_id not in account_map:
                raise ValueError("Account not found.")

        if not payment_account_ids.issubset(account_map.keys()):
            raise ValueError(
                "One or more accounts were not found."
            )

        # Prevent conflicting payment + leave on same account in one request.
        if payment_account_ids & leave_account_ids:
            raise ValueError(
                "Cannot record both a payment and a leave "
                "for the same account in one submission."
            )

        # ------------------------------------------
        # STEP 5: Lock all involved LoanCycles second
        # ------------------------------------------

        leave_active_cycle_ids: set[UUID] = set()
        if leave_account_ids:
            leave_active_cycle_ids = set(
                db.scalars(
                    select(LoanCycle.id).where(
                        LoanCycle.account_id.in_(leave_account_ids),
                        LoanCycle.status == "ACTIVE",
                    )
                ).all()
            )

        all_cycle_ids = sorted(
            payment_cycle_ids | leave_active_cycle_ids,
            key=str,
        )

        cycles = (
            db.scalars(
                select(LoanCycle)
                .where(LoanCycle.id.in_(all_cycle_ids))
                .order_by(LoanCycle.id)
                .with_for_update()
            ).all()
            if all_cycle_ids
            else []
        )

        cycle_map = {
            cycle.id: cycle
            for cycle in cycles
        }

        if not payment_cycle_ids.issubset(cycle_map.keys()):
            raise ValueError(
                "One or more LoanCycles were not found."
            )

        active_leave_cycles_by_account_id = {
            cycle.account_id: cycle
            for cycle in cycles
            if (
                cycle.account_id in leave_account_ids
                and cycle.status == "ACTIVE"
            )
        }

        # ------------------------------------------
        # STEP 6: Recheck idempotency after locks
        # ------------------------------------------

        existing_idempotency = _get_idempotency_record(
            db,
            submission_data.idempotency_key,
        )

        if existing_idempotency is not None:
            return _resolve_existing_customer_submission_idempotency(
                db,
                existing_idempotency,
                requested_payload,
            )

        existing_batch = _get_batch_by_idempotency_key(
            db,
            submission_data.idempotency_key,
        )

        if existing_batch is not None:
            return _resolve_existing_legacy_batch_for_submission(
                db,
                existing_batch,
                requested_payload,
            )

        # ------------------------------------------
        # STEP 7: Validate payments & leave actions
        # ------------------------------------------

        requested_totals = _validate_and_aggregate_payments_in_transaction(
            db,
            customer_id=submission_data.customer_id,
            collection_date=submission_data.collection_date,
            payments=submission_data.payments,
            cycle_map=cycle_map,
            account_map=account_map,
        )

        validated_leave_cycles, reasons_by_cycle_id = (
            validate_leave_actions_in_transaction(
                customer_id=submission_data.customer_id,
                collection_date=submission_data.collection_date,
                leave_actions=submission_data.leave_actions,
                accounts_by_id=account_map,
                active_cycles_by_account_id=active_leave_cycles_by_account_id,
            )
        )

        # ------------------------------------------
        # STEP 8: Lock existing DailyAccountStatuses
        # ------------------------------------------

        status_cycle_ids = sorted(
            set(requested_totals.keys())
            | {cycle.id for cycle in validated_leave_cycles},
            key=str,
        )

        statuses = (
            db.scalars(
                select(DailyAccountStatus)
                .where(
                    DailyAccountStatus.loan_cycle_id.in_(
                        status_cycle_ids
                    ),
                    DailyAccountStatus.collection_date
                    == submission_data.collection_date,
                )
                .order_by(DailyAccountStatus.loan_cycle_id)
                .with_for_update()
            ).all()
            if status_cycle_ids
            else []
        )

        status_map = {
            status_row.loan_cycle_id: status_row
            for status_row in statuses
        }

        # ------------------------------------------
        # STEP 9: Validate LEAVE override for payments
        # ------------------------------------------

        _validate_payment_leave_overrides(
            requested_totals=requested_totals,
            status_map=status_map,
            confirm_leave_override=submission_data.confirm_leave_override,
        )

        # ------------------------------------------
        # STEP 10: Persist payments (if any), leaves,
        #          audit logs, and idempotency record
        # ------------------------------------------

        batch = None
        batch_transactions: list[CollectionTransaction] = []

        if has_payments:
            batch = CollectionBatch(
                customer_id=submission_data.customer_id,
                idempotency_key=submission_data.idempotency_key,
                submitted_by=submitted_by,
            )

            db.add(batch)
            db.flush()

            _record_payments_and_collected_statuses_in_transaction(
                db,
                batch=batch,
                payments=submission_data.payments,
                requested_totals=requested_totals,
                collection_date=submission_data.collection_date,
                status_map=status_map,
                submitted_by=submitted_by,
            )

            add_audit_log(
                db,
                record_type="COLLECTION_BATCH",
                record_id=batch.id,
                action="CREATED",
                modified_by=submitted_by,
                new_values={
                    "customer_id": str(batch.customer_id),
                    "transaction_count": len(submission_data.payments),
                    "leave_action_count": len(submission_data.leave_actions),
                    "collection_date": str(submission_data.collection_date),
                },
            )

            batch_transactions = list(
                db.scalars(
                    select(CollectionTransaction)
                    .where(CollectionTransaction.batch_id == batch.id)
                    .order_by(
                        CollectionTransaction.collected_at,
                        CollectionTransaction.id,
                    )
                ).all()
            )

        leave_result = apply_account_leaves_in_transaction(
            db,
            cycles=validated_leave_cycles,
            collection_date=submission_data.collection_date,
            marked_by=submitted_by,
            reasons_by_cycle_id=reasons_by_cycle_id,
            existing_statuses_map=status_map,
        )

        submitted_at = (
            batch.submitted_at
            if batch is not None
            else datetime.now(timezone.utc)
        )

        response_model = CustomerCollectionSubmissionResponse.model_validate(
            _build_customer_submission_response(
                submission_type=submission_type,
                batch=batch,
                transactions=batch_transactions,
                customer_id=submission_data.customer_id,
                idempotency_key=submission_data.idempotency_key,
                submitted_by=submitted_by,
                submitted_at=submitted_at,
                collection_date=submission_data.collection_date,
                leave_result=leave_result,
            )
        )

        idempotency_record = CustomerSubmissionIdempotency(
            idempotency_key=submission_data.idempotency_key,
            customer_id=submission_data.customer_id,
            canonical_payload=requested_payload,
            submission_type=submission_type,
            batch_id=batch.id if batch is not None else None,
            response_data=response_model.model_dump(mode="json"),
        )
        db.add(idempotency_record)
        db.flush()

        # ------------------------------------------
        # STEP 11: Commit atomically
        # ------------------------------------------

        db.commit()

        return response_model.model_dump()

    except IntegrityError:

        db.rollback()

        existing_idempotency = _get_idempotency_record(
            db,
            submission_data.idempotency_key,
        )

        if existing_idempotency is not None:
            return _resolve_existing_customer_submission_idempotency(
                db,
                existing_idempotency,
                requested_payload,
            )

        existing_batch = _get_batch_by_idempotency_key(
            db,
            submission_data.idempotency_key,
        )

        if existing_batch is not None:
            return _resolve_existing_legacy_batch_for_submission(
                db,
                existing_batch,
                requested_payload,
            )

        raise

    except Exception:

        db.rollback()
        raise


def _canonical_complete_collection_payload(
    customer_id: UUID,
    collection_date: date,
    payment_method: str,
) -> dict:
    return {
        "operation": "COMPLETE_CUSTOMER_COLLECTION",
        "customer_id": str(customer_id),
        "collection_date": str(collection_date),
        "payment_method": payment_method,
    }


def complete_customer_collection(
    db: Session,
    *,
    customer_id: UUID,
    request_data: CompleteCustomerCollectionCreate,
    submitted_by: UUID,
) -> dict:
    """
    Atomically collect the standard daily_collection_amount for every eligible
    active account belonging to a customer using a single payment method.

    Reuses CollectionBatch, CollectionTransaction, DailyAccountStatus,
    CustomerSubmissionIdempotency, and _record_payments_and_collected_statuses_in_transaction.
    """
    target_date = request_data.collection_date or get_ist_today()
    if target_date > get_ist_today():
        raise ValueError("Collection date cannot be in the future.")

    requested_payload = _canonical_complete_collection_payload(
        customer_id=customer_id,
        collection_date=target_date,
        payment_method=request_data.payment_method,
    )

    try:
        # 1. Idempotency replay / conflict protection
        existing_idempotency = _get_idempotency_record(
            db,
            request_data.idempotency_key,
        )
        if existing_idempotency is not None:
            if existing_idempotency.canonical_payload == requested_payload:
                return CompleteCustomerCollectionResponse.model_validate(
                    existing_idempotency.response_data
                ).model_dump(mode="python")
            raise ValueError(
                "Idempotency key has already been used for a different collection."
            )

        existing_batch = _get_batch_by_idempotency_key(
            db,
            request_data.idempotency_key,
        )
        if existing_batch is not None:
            raise ValueError(
                "Idempotency key has already been used for a different collection."
            )

        # 2. Lock and validate customer
        customer = db.scalar(
            select(Customer)
            .where(Customer.id == customer_id)
            .with_for_update()
        )
        if customer is None:
            raise ValueError("Customer not found.")
        if customer.status != "ACTIVE":
            raise ValueError("Customer is not active.")

        # 3. Lock active accounts for this customer
        accounts = list(
            db.scalars(
                select(Account)
                .where(
                    Account.customer_id == customer_id,
                    Account.status == "ACTIVE",
                )
                .order_by(Account.account_number.asc(), Account.id.asc())
                .with_for_update()
            ).all()
        )
        if not accounts:
            raise ValueError(
                "No eligible accounts available for complete customer collection."
            )

        account_by_id = {account.id: account for account in accounts}
        account_ids = list(account_by_id.keys())

        # 4. Lock active LoanCycles eligible for target_date
        cycles = list(
            db.scalars(
                select(LoanCycle)
                .where(
                    LoanCycle.account_id.in_(account_ids),
                    LoanCycle.status == "ACTIVE",
                    LoanCycle.disbursement_date < target_date,
                )
                .order_by(LoanCycle.id.asc())
                .with_for_update()
            ).all()
        )
        if not cycles:
            raise ValueError(
                "No eligible accounts available for complete customer collection."
            )

        cycle_ids = [cycle.id for cycle in cycles]

        # 5. Lock existing DailyAccountStatus rows on target_date
        existing_statuses = list(
            db.scalars(
                select(DailyAccountStatus)
                .where(
                    DailyAccountStatus.loan_cycle_id.in_(cycle_ids),
                    DailyAccountStatus.collection_date == target_date,
                )
                .order_by(DailyAccountStatus.loan_cycle_id.asc())
                .with_for_update()
            ).all()
        )
        status_map = {
            status_row.loan_cycle_id: status_row
            for status_row in existing_statuses
        }

        # 6. Build payment list strictly from backend daily_collection_amount
        eligible_cycles: list[LoanCycle] = []
        payments: list[CollectionPaymentCreate] = []
        requested_totals: dict[UUID, Decimal] = {}

        for cycle in sorted(
            cycles,
            key=lambda c: (
                account_by_id[c.account_id].account_number,
                str(c.account_id),
            ),
        ):
            existing_status = status_map.get(cycle.id)
            if existing_status is not None and existing_status.status in (
                "LEAVE",
                "COLLECTED",
            ):
                continue

            principal = _money(cycle.principal_amount)
            total_collected = get_effective_total_collected(db, cycle.id)
            outstanding = _money(principal - total_collected)

            if outstanding < Decimal("0.00"):
                raise RuntimeError(
                    "Financial data integrity error: outstanding balance is negative."
                )
            if outstanding == Decimal("0.00"):
                continue

            daily_amount = _money(cycle.daily_collection_amount)
            if daily_amount <= Decimal("0.00"):
                raise RuntimeError(
                    "Financial data integrity error: daily collection amount must be positive."
                )
            if daily_amount > outstanding:
                acc_num = account_by_id[cycle.account_id].account_number
                raise ValueError(
                    f"Standard daily collection exceeds remaining balance for Account #{acc_num}."
                )

            eligible_cycles.append(cycle)
            payments.append(
                CollectionPaymentCreate(
                    loan_cycle_id=cycle.id,
                    amount=daily_amount,
                    payment_method=request_data.payment_method,
                )
            )
            requested_totals[cycle.id] = daily_amount

        if not eligible_cycles:
            raise ValueError(
                "No eligible accounts available for complete customer collection."
            )

        # 7. Create ONE CollectionBatch and record all account transactions atomically
        batch = CollectionBatch(
            customer_id=customer_id,
            idempotency_key=request_data.idempotency_key,
            submitted_by=submitted_by,
        )
        db.add(batch)
        db.flush()

        _record_payments_and_collected_statuses_in_transaction(
            db,
            batch=batch,
            payments=payments,
            requested_totals=requested_totals,
            collection_date=target_date,
            status_map=status_map,
            submitted_by=submitted_by,
        )

        add_audit_log(
            db,
            record_type="COLLECTION_BATCH",
            record_id=batch.id,
            action="CREATED",
            modified_by=submitted_by,
            new_values={
                "customer_id": str(customer_id),
                "operation": "COMPLETE_CUSTOMER_COLLECTION",
                "payment_method": request_data.payment_method,
                "transaction_count": len(payments),
                "collection_date": str(target_date),
            },
        )

        batch_transactions = list(
            db.scalars(
                select(CollectionTransaction)
                .where(CollectionTransaction.batch_id == batch.id)
                .order_by(
                    CollectionTransaction.collected_at.asc(),
                    CollectionTransaction.id.asc(),
                )
            ).all()
        )
        cycle_by_id = {c.id: c for c in eligible_cycles}

        tx_items = []
        total_amount = Decimal("0.00")
        for tx in batch_transactions:
            cycle = cycle_by_id[tx.loan_cycle_id]
            account = account_by_id[cycle.account_id]
            amount = _money(tx.amount)
            total_amount += amount
            tx_items.append(
                {
                    "id": tx.id,
                    "account_id": account.id,
                    "account_number": account.account_number,
                    "loan_cycle_id": cycle.id,
                    "amount": amount,
                    "payment_method": tx.payment_method,
                }
            )

        tx_items.sort(key=lambda item: (item["account_number"], str(item["account_id"])))

        response_model = CompleteCustomerCollectionResponse(
            batch_id=batch.id,
            customer_id=customer.id,
            customer_name=customer.full_name,
            idempotency_key=request_data.idempotency_key,
            payment_method=request_data.payment_method,
            collection_date=target_date,
            accounts_collected=len(tx_items),
            total_amount=_money(total_amount),
            submitted_by=submitted_by,
            submitted_at=batch.submitted_at,
            transactions=tx_items,
        )

        idempotency_record = CustomerSubmissionIdempotency(
            idempotency_key=request_data.idempotency_key,
            customer_id=customer_id,
            canonical_payload=requested_payload,
            submission_type="PAYMENT_ONLY",
            batch_id=batch.id,
            response_data=response_model.model_dump(mode="json"),
        )
        db.add(idempotency_record)
        db.commit()

        return response_model.model_dump(mode="python")

    except IntegrityError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise