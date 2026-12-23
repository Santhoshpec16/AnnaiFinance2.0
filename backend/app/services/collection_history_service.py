from datetime import date
from uuid import UUID

from sqlalchemy import String, Date, case, cast, exists, func, literal, or_, select, union_all
from sqlalchemy.orm import Session, joinedload

from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.collection_batch import CollectionBatch
from app.models.collection_transaction import CollectionTransaction
from app.models.collection_transaction_correction import (
    CollectionTransactionCorrection,
)
from app.models.collection_transaction_leave_conversion import (
    CollectionTransactionLeaveConversion,
)
from app.models.customer import Customer
from app.models.daily_account_status import DailyAccountStatus
from app.models.loan_cycle import LoanCycle


LEAVE_OVERRIDE_AND_REMOVAL_ACTIONS = (
    "LEAVE_OVERRIDDEN_BY_COLLECTION",
    "LEAVE_OVERRIDE_CORRECTION",
    "STATUS_REMOVED_BY_CORRECTION",
)


def _audit_causal_rank(log: AuditLog) -> int:
    """
    Deterministic tie-breaker when multiple DailyAccountStatus AuditLog entries
    share the exact same transaction timestamp (e.g. inside one DB transaction).
    """
    if log.action == "LEAVE_MARKED":
        if isinstance(log.old_values, dict) and (
            log.old_values.get("status") == "COLLECTED"
        ):
            return 2
        return 0

    if log.action in (
        "LEAVE_OVERRIDDEN_BY_COLLECTION",
        "LEAVE_OVERRIDE_CORRECTION",
    ):
        return 1

    if log.action == "STATUS_REMOVED_BY_CORRECTION":
        return 3

    return 4


def _audit_order_key(log: AuditLog) -> tuple:
    return (log.modified_at, _audit_causal_rank(log), str(log.id))


def _derive_leave_status(
    audit: AuditLog,
    daily_status: DailyAccountStatus | None,
    lifecycle_logs_desc: list[AuditLog],
) -> str:
    audit_key = _audit_order_key(audit)
    later_logs_desc = sorted(
        (
            log
            for log in lifecycle_logs_desc
            if _audit_order_key(log) > audit_key
        ),
        key=_audit_order_key,
        reverse=True,
    )

    # Bound transitions up to the next LEAVE_MARKED on the same DailyAccountStatus
    # row so an earlier overridden Leave retains CORRECTED after re-marking Leave.
    next_leave_key = None
    for log in reversed(later_logs_desc):
        if log.action == "LEAVE_MARKED":
            next_leave_key = _audit_order_key(log)
            break

    bounded_desc = [
        log
        for log in later_logs_desc
        if next_leave_key is None
        or _audit_order_key(log) < next_leave_key
    ]

    for log in bounded_desc:
        if log.action == "STATUS_REMOVED_BY_CORRECTION":
            return "REMOVED"
        if log.action in (
            "LEAVE_OVERRIDDEN_BY_COLLECTION",
            "LEAVE_OVERRIDE_CORRECTION",
        ):
            return "CORRECTED"

    if daily_status is not None:
        if daily_status.status == "LEAVE":
            return "LEAVE"
        if daily_status.status == "COLLECTED":
            return "CORRECTED"

    return "REMOVED"


def _build_payment_select(
    *,
    account_id: UUID | None,
    customer_id: UUID | None,
    from_date: date | None,
    to_date: date | None,
    payment_method: str | None,
):
    query = (
        select(
            CollectionTransaction.id.label("activity_id"),
            cast(literal("PAYMENT"), String).label("activity_type"),
            cast(literal("TRANSACTION"), String).label("source_kind"),
            CollectionTransaction.collection_date.label("collection_date"),
            CollectionTransaction.collected_at.label("recorded_at"),
        )
        .join(
            LoanCycle,
            CollectionTransaction.loan_cycle_id == LoanCycle.id,
        )
        .join(
            Account,
            LoanCycle.account_id == Account.id,
        )
    )

    if account_id:
        query = query.where(Account.id == account_id)

    if customer_id:
        query = query.where(Account.customer_id == customer_id)

    if from_date:
        query = query.where(
            CollectionTransaction.collection_date >= from_date
        )

    if to_date:
        query = query.where(
            CollectionTransaction.collection_date <= to_date
        )

    if payment_method:
        query = query.where(
            CollectionTransaction.payment_method == payment_method
        )

    return query


def _build_audit_leave_select(
    *,
    account_id: UUID | None,
    customer_id: UUID | None,
    from_date: date | None,
    to_date: date | None,
):
    cycle_id_text = AuditLog.new_values["loan_cycle_id"].astext
    collection_date_text = AuditLog.new_values["collection_date"].astext

    leave_collection_date = case(
        (
            collection_date_text.op("~")(r"^\d{4}-\d{2}-\d{2}$"),
            cast(collection_date_text, Date),
        ),
        else_=None,
    )

    query = (
        select(
            AuditLog.id.label("activity_id"),
            cast(literal("LEAVE"), String).label("activity_type"),
            cast(literal("AUDIT_LEAVE"), String).label("source_kind"),
            leave_collection_date.label("collection_date"),
            AuditLog.modified_at.label("recorded_at"),
        )
        .join(
            LoanCycle,
            cycle_id_text == cast(LoanCycle.id, String),
        )
        .join(
            Account,
            LoanCycle.account_id == Account.id,
        )
        .where(
            AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
            AuditLog.action == "LEAVE_MARKED",
            leave_collection_date.is_not(None),
        )
    )

    if account_id:
        query = query.where(Account.id == account_id)

    if customer_id:
        query = query.where(Account.customer_id == customer_id)

    if from_date:
        query = query.where(leave_collection_date >= from_date)

    if to_date:
        query = query.where(leave_collection_date <= to_date)

    return query


def _build_unaudited_status_leave_select(
    *,
    account_id: UUID | None,
    customer_id: UUID | None,
    from_date: date | None,
    to_date: date | None,
):
    audited_leave_exists = exists(
        select(1).where(
            AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
            AuditLog.action == "LEAVE_MARKED",
            AuditLog.record_id == DailyAccountStatus.id,
        )
    )

    query = (
        select(
            DailyAccountStatus.id.label("activity_id"),
            cast(literal("LEAVE"), String).label("activity_type"),
            cast(literal("STATUS_LEAVE"), String).label("source_kind"),
            DailyAccountStatus.collection_date.label("collection_date"),
            DailyAccountStatus.created_at.label("recorded_at"),
        )
        .join(
            LoanCycle,
            DailyAccountStatus.loan_cycle_id == LoanCycle.id,
        )
        .join(
            Account,
            LoanCycle.account_id == Account.id,
        )
        .where(
            DailyAccountStatus.status == "LEAVE",
            ~audited_leave_exists,
        )
    )

    if account_id:
        query = query.where(Account.id == account_id)

    if customer_id:
        query = query.where(Account.customer_id == customer_id)

    if from_date:
        query = query.where(
            DailyAccountStatus.collection_date >= from_date
        )

    if to_date:
        query = query.where(
            DailyAccountStatus.collection_date <= to_date
        )

    return query


def _hydrate_payment_items(
    db: Session,
    transaction_ids: list[UUID],
) -> dict[tuple[str, UUID], dict]:
    if not transaction_ids:
        return {}

    transactions = db.scalars(
        select(CollectionTransaction)
        .where(CollectionTransaction.id.in_(transaction_ids))
        .options(
            joinedload(CollectionTransaction.loan_cycle)
            .joinedload(LoanCycle.account),
            joinedload(CollectionTransaction.batch)
            .joinedload(CollectionBatch.submitted_by_owner),
            joinedload(CollectionTransaction.created_by_owner),
            joinedload(CollectionTransaction.updated_by_owner),
        )
    ).unique().all()

    corrections = db.scalars(
        select(CollectionTransactionCorrection)
        .where(
            or_(
                CollectionTransactionCorrection.original_transaction_id.in_(
                    transaction_ids
                ),
                CollectionTransactionCorrection.replacement_transaction_id.in_(
                    transaction_ids
                ),
            )
        )
        .options(
            joinedload(
                CollectionTransactionCorrection.corrected_by_owner
            )
        )
    ).unique().all()

    correction_as_original = {}
    correction_as_replacement = {}

    for correction in corrections:
        detail = {
            "correction_id": correction.id,
            "original_transaction_id": correction.original_transaction_id,
            "replacement_transaction_id": correction.replacement_transaction_id,
            "reason": correction.reason,
            "corrected_by": correction.corrected_by,
            "corrected_by_name": correction.corrected_by_owner.full_name,
            "corrected_at": correction.corrected_at,
        }

        correction_as_original[
            correction.original_transaction_id
        ] = detail

        correction_as_replacement[
            correction.replacement_transaction_id
        ] = detail

    leave_conversions = db.scalars(
        select(CollectionTransactionLeaveConversion)
        .where(
            CollectionTransactionLeaveConversion.original_transaction_id.in_(
                transaction_ids
            )
        )
        .options(
            joinedload(
                CollectionTransactionLeaveConversion.corrected_by_owner
            )
        )
    ).unique().all()

    leave_conversion_by_tx_id = {
        conversion.original_transaction_id: {
            "conversion_id": conversion.id,
            "original_transaction_id": conversion.original_transaction_id,
            "daily_account_status_id": conversion.daily_account_status_id,
            "reason": conversion.reason,
            "leave_reason": conversion.leave_reason,
            "corrected_by": conversion.corrected_by,
            "corrected_by_name": conversion.corrected_by_owner.full_name,
            "corrected_at": conversion.corrected_at,
        }
        for conversion in leave_conversions
    }

    items_by_key: dict[tuple[str, UUID], dict] = {}

    for transaction in transactions:
        cycle = transaction.loan_cycle
        account = cycle.account
        batch = transaction.batch
        leave_conversion = leave_conversion_by_tx_id.get(transaction.id)
        superseded = (
            transaction.id in correction_as_original
            or leave_conversion is not None
        )

        items_by_key[("TRANSACTION", transaction.id)] = {
            "activity_id": transaction.id,
            "activity_type": "PAYMENT",
            "recorded_at": transaction.collected_at,

            "transaction_id": transaction.id,

            "amount": transaction.amount,
            "payment_method": transaction.payment_method,
            "collection_date": transaction.collection_date,
            "collected_at": transaction.collected_at,

            "created_by": transaction.created_by,
            "created_by_name": transaction.created_by_owner.full_name,
            "updated_by": transaction.updated_by,
            "updated_by_name": (
                transaction.updated_by_owner.full_name
                if transaction.updated_by_owner else None
            ),

            "account_id": account.id,
            "account_number": account.account_number,
            "loan_cycle_id": cycle.id,
            "cycle_number": cycle.cycle_number,

            "batch_id": batch.id,
            "batch_submitted_at": batch.submitted_at,
            "batch_submitted_by": batch.submitted_by,
            "batch_submitted_by_name": (
                batch.submitted_by_owner.full_name
            ),

            "correction_status": (
                "SUPERSEDED" if superseded else "EFFECTIVE"
            ),

            "correction_as_original": correction_as_original.get(
                transaction.id
            ),
            "correction_as_replacement": correction_as_replacement.get(
                transaction.id
            ),
            "leave_conversion": leave_conversion,
        }

    return items_by_key


def _hydrate_audit_leave_items(
    db: Session,
    audit_ids: list[UUID],
) -> dict[tuple[str, UUID], dict]:
    if not audit_ids:
        return {}

    audits = db.scalars(
        select(AuditLog)
        .where(AuditLog.id.in_(audit_ids))
        .options(joinedload(AuditLog.modified_by_owner))
    ).unique().all()

    cycle_ids = {
        UUID(audit.new_values["loan_cycle_id"])
        for audit in audits
        if isinstance(audit.new_values, dict)
        and audit.new_values.get("loan_cycle_id")
    }
    daily_status_ids = [audit.record_id for audit in audits]

    cycles = (
        db.scalars(
            select(LoanCycle)
            .where(LoanCycle.id.in_(cycle_ids))
            .options(joinedload(LoanCycle.account))
        ).unique().all()
        if cycle_ids
        else []
    )
    cycles_by_id = {cycle.id: cycle for cycle in cycles}

    daily_statuses = (
        db.scalars(
            select(DailyAccountStatus).where(
                DailyAccountStatus.id.in_(daily_status_ids)
            )
        ).all()
        if daily_status_ids
        else []
    )
    statuses_by_id = {status_row.id: status_row for status_row in daily_statuses}

    lifecycle_logs = (
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                AuditLog.record_id.in_(daily_status_ids),
                AuditLog.action.in_(
                    ("LEAVE_MARKED", *LEAVE_OVERRIDE_AND_REMOVAL_ACTIONS)
                ),
            )
            .order_by(
                AuditLog.modified_at.desc(),
                AuditLog.id.desc(),
            )
        ).all()
        if daily_status_ids
        else []
    )

    logs_by_record_id: dict[UUID, list[AuditLog]] = {}
    for log in lifecycle_logs:
        logs_by_record_id.setdefault(log.record_id, []).append(log)

    items_by_key: dict[tuple[str, UUID], dict] = {}

    for audit in audits:
        cycle_id = UUID(audit.new_values["loan_cycle_id"])
        collection_date = date.fromisoformat(
            audit.new_values["collection_date"]
        )
        cycle = cycles_by_id[cycle_id]
        account = cycle.account

        daily_status = statuses_by_id.get(audit.record_id)
        record_logs = logs_by_record_id.get(audit.record_id, [])
        leave_status = _derive_leave_status(
            audit,
            daily_status,
            record_logs,
        )

        leave_reason = (
            audit.new_values.get("leave_reason")
            if isinstance(audit.new_values, dict)
            and "leave_reason" in audit.new_values
            else audit.reason
        )

        items_by_key[("AUDIT_LEAVE", audit.id)] = {
            "activity_id": audit.id,
            "activity_type": "LEAVE",
            "collection_date": collection_date,
            "recorded_at": audit.modified_at,
            "created_by": audit.modified_by,
            "created_by_name": audit.modified_by_owner.full_name,
            "account_id": account.id,
            "account_number": account.account_number,
            "loan_cycle_id": cycle.id,
            "cycle_number": cycle.cycle_number,
            "leave_reason": leave_reason,
            "status": leave_status,
        }

    return items_by_key


def _hydrate_unaudited_status_leave_items(
    db: Session,
    status_ids: list[UUID],
) -> dict[tuple[str, UUID], dict]:
    if not status_ids:
        return {}

    statuses = db.scalars(
        select(DailyAccountStatus)
        .where(DailyAccountStatus.id.in_(status_ids))
        .options(
            joinedload(DailyAccountStatus.loan_cycle)
            .joinedload(LoanCycle.account),
            joinedload(DailyAccountStatus.created_by_owner),
        )
    ).unique().all()

    items_by_key: dict[tuple[str, UUID], dict] = {}

    for daily_status in statuses:
        cycle = daily_status.loan_cycle
        account = cycle.account

        items_by_key[("STATUS_LEAVE", daily_status.id)] = {
            "activity_id": daily_status.id,
            "activity_type": "LEAVE",
            "collection_date": daily_status.collection_date,
            "recorded_at": daily_status.created_at,
            "created_by": daily_status.created_by,
            "created_by_name": daily_status.created_by_owner.full_name,
            "account_id": account.id,
            "account_number": account.account_number,
            "loan_cycle_id": cycle.id,
            "cycle_number": cycle.cycle_number,
            "leave_reason": daily_status.leave_reason,
            "status": "LEAVE",
        }

    return items_by_key


def _get_history(
    db: Session,
    *,
    account_id: UUID | None = None,
    customer_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    payment_method: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    if from_date and to_date and from_date > to_date:
        raise ValueError("from_date cannot be later than to_date.")

    if limit < 1 or limit > 500:
        raise ValueError("limit must be between 1 and 500.")

    if offset < 0:
        raise ValueError("offset cannot be negative.")

    if payment_method and payment_method not in ("CASH", "UPI"):
        raise ValueError("payment_method must be CASH or UPI.")

    if account_id and not db.get(Account, account_id):
        raise ValueError("Account not found.")

    if customer_id and not db.get(Customer, customer_id):
        raise ValueError("Customer not found.")

    payment_select = _build_payment_select(
        account_id=account_id,
        customer_id=customer_id,
        from_date=from_date,
        to_date=to_date,
        payment_method=payment_method,
    )

    if payment_method is not None:
        feed_subquery = payment_select.subquery("history_feed")
    else:
        audit_leave_select = _build_audit_leave_select(
            account_id=account_id,
            customer_id=customer_id,
            from_date=from_date,
            to_date=to_date,
        )
        status_leave_select = _build_unaudited_status_leave_select(
            account_id=account_id,
            customer_id=customer_id,
            from_date=from_date,
            to_date=to_date,
        )
        feed_subquery = union_all(
            payment_select,
            audit_leave_select,
            status_leave_select,
        ).subquery("history_feed")

    total_count = (
        db.scalar(select(func.count()).select_from(feed_subquery)) or 0
    )

    page_rows = db.execute(
        select(
            feed_subquery.c.activity_id,
            feed_subquery.c.activity_type,
            feed_subquery.c.source_kind,
            feed_subquery.c.collection_date,
            feed_subquery.c.recorded_at,
        )
        .order_by(
            feed_subquery.c.collection_date.desc(),
            feed_subquery.c.recorded_at.desc(),
            feed_subquery.c.activity_id.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    transaction_ids = [
        row.activity_id
        for row in page_rows
        if row.source_kind == "TRANSACTION"
    ]
    audit_leave_ids = [
        row.activity_id
        for row in page_rows
        if row.source_kind == "AUDIT_LEAVE"
    ]
    status_leave_ids = [
        row.activity_id
        for row in page_rows
        if row.source_kind == "STATUS_LEAVE"
    ]

    hydrated_items: dict[tuple[str, UUID], dict] = {}
    hydrated_items.update(_hydrate_payment_items(db, transaction_ids))
    hydrated_items.update(_hydrate_audit_leave_items(db, audit_leave_ids))
    hydrated_items.update(
        _hydrate_unaudited_status_leave_items(db, status_leave_ids)
    )

    items = [
        hydrated_items[(row.source_kind, row.activity_id)]
        for row in page_rows
    ]

    return {
        "total_count": total_count,
        "limit": limit,
        "offset": offset,
        "items": items,
    }


def get_account_collection_history(
    db: Session,
    account_id: UUID,
    **filters,
):
    return _get_history(
        db,
        account_id=account_id,
        **filters,
    )


def get_customer_collection_history(
    db: Session,
    customer_id: UUID,
    **filters,
):
    return _get_history(
        db,
        customer_id=customer_id,
        **filters,
    )
