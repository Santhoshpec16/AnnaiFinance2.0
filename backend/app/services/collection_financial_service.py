from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, func, exists, or_
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.collection_transaction import CollectionTransaction
from app.models.collection_transaction_correction import (
    CollectionTransactionCorrection,
)
from app.models.collection_transaction_leave_conversion import (
    CollectionTransactionLeaveConversion,
)
from app.models.daily_account_status import DailyAccountStatus


def is_superseded_transaction_clause():
    """
    Predicate matching CollectionTransaction rows superseded by either a
    Payment->Payment correction or a Payment->Leave conversion.
    """

    corrected_exists = exists(
        select(1).where(
            CollectionTransactionCorrection.original_transaction_id
            == CollectionTransaction.id
        )
    )
    converted_to_leave_exists = exists(
        select(1).where(
            CollectionTransactionLeaveConversion.original_transaction_id
            == CollectionTransaction.id
        )
    )

    return or_(corrected_exists, converted_to_leave_exists)


def is_effective_transaction_clause():
    """
    Predicate matching effective (non-superseded, non-converted) transactions.
    """

    return ~is_superseded_transaction_clause()


def get_effective_total_collected(
    db: Session,
    loan_cycle_id: UUID,
) -> Decimal:
    """
    Calculate total collected using only effective transactions.

    A transaction is excluded if it has been superseded
    by a correction.

    The latest replacement in a correction chain remains
    effective until it is itself corrected.
    """

    total = db.scalar(
        select(
            func.coalesce(
                func.sum(CollectionTransaction.amount),
                Decimal("0.00"),
            )
        ).where(
            CollectionTransaction.loan_cycle_id == loan_cycle_id,
            is_effective_transaction_clause(),
        )
    )

    return Decimal(
        str(total or 0)
    ).quantize(Decimal("0.01"))

def get_historical_leave_days(
    db: Session,
    loan_cycle_id: UUID,
) -> int:
    """
    Count distinct dates historically marked as LEAVE.

    A later LEAVE override does not erase the original
    historical leave event.
    """

    leave_count = db.scalar(
        select(
            func.count(
                func.distinct(
                    AuditLog.new_values["collection_date"].astext
                )
            )
        ).where(
            AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
            AuditLog.action == "LEAVE_MARKED",
            AuditLog.new_values["loan_cycle_id"].astext
            == str(loan_cycle_id),
        )
    )

    return int(leave_count or 0)


def get_effective_leave_days(
    db: Session,
    loan_cycle_id: UUID,
) -> int:
    """
    Count distinct dates whose final effective DailyAccountStatus is LEAVE.

    Leave dates overridden by a payment or payment correction transition
    to COLLECTED and are excluded, while AuditLog history remains intact.
    """

    leave_count = db.scalar(
        select(
            func.count(
                func.distinct(DailyAccountStatus.collection_date)
            )
        ).where(
            DailyAccountStatus.loan_cycle_id == loan_cycle_id,
            DailyAccountStatus.status == "LEAVE",
        )
    )

    return int(leave_count or 0)


def get_actual_completion_date(
    db: Session,
    loan_cycle_id: UUID,
    principal_amount: Decimal,
) -> date | None:
    """
    Find the first collection date on which effective
    transactions cumulatively repay the full principal.
    """

    daily_totals = db.execute(
        select(
            CollectionTransaction.collection_date,
            func.sum(CollectionTransaction.amount).label(
                "daily_total"
            ),
        )
        .where(
            CollectionTransaction.loan_cycle_id == loan_cycle_id,
            is_effective_transaction_clause(),
        )
        .group_by(CollectionTransaction.collection_date)
        .order_by(CollectionTransaction.collection_date)
    ).all()

    cumulative_collected = Decimal("0.00")

    for collection_date, daily_total in daily_totals:

        cumulative_collected += Decimal(
            str(daily_total)
        ).quantize(Decimal("0.01"))

        if cumulative_collected >= principal_amount:
            return collection_date

    return None