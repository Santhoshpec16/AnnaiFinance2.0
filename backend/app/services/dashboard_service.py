from datetime import date
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.timezone import get_ist_today, to_ist
from app.models.account import Account
from app.models.collection_batch import CollectionBatch
from app.models.collection_transaction import CollectionTransaction
from app.models.customer import Customer
from app.models.daily_account_status import DailyAccountStatus
from app.models.loan_cycle import LoanCycle
from app.services.collection_financial_service import (
    is_effective_transaction_clause,
)
from app.services.report_service import get_closure_leaderboard


ZERO_MONEY = Decimal("0.00")


def _money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def get_dashboard_summary(
    db: Session,
    as_of_date: date | None = None,
) -> dict:
    """
    Return all Home Dashboard KPIs, closure preview (top 5),
    and recent effective collection activity (latest 10).
    """
    target_date = as_of_date or get_ist_today()

    # 1. Business Overview counts
    total_customers = int(db.scalar(select(func.count(Customer.id))) or 0)
    active_customers = int(
        db.scalar(
            select(func.count(func.distinct(Account.customer_id))).where(
                Account.status == "ACTIVE"
            )
        )
        or 0
    )

    account_counts = db.execute(
        select(
            func.count(Account.id).label("total_accounts"),
            func.coalesce(
                func.sum(case((Account.status == "ACTIVE", 1), else_=0)), 0
            ).label("active_accounts"),
            func.coalesce(
                func.sum(case((Account.status == "CLOSED", 1), else_=0)), 0
            ).label("closed_accounts"),
        )
    ).one()

    # 2. Reuse Closure Leaderboard for Total Outstanding, Ready for Closure, and top-5 preview
    leaderboard = get_closure_leaderboard(db)
    total_outstanding = _money(
        sum(
            (item["outstanding_balance"] for item in leaderboard["items"]),
            ZERO_MONEY,
        )
    )
    ready_for_closure = leaderboard["ready_for_closure_count"]
    closure_preview = leaderboard["items"][:5]

    # 3. Today's effective collections (Cash, GPay/UPI, Total)
    today_col = db.execute(
        select(
            func.coalesce(func.sum(CollectionTransaction.amount), ZERO_MONEY).label(
                "total"
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            CollectionTransaction.payment_method == "CASH",
                            CollectionTransaction.amount,
                        ),
                        else_=ZERO_MONEY,
                    )
                ),
                ZERO_MONEY,
            ).label("cash"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            CollectionTransaction.payment_method == "UPI",
                            CollectionTransaction.amount,
                        ),
                        else_=ZERO_MONEY,
                    )
                ),
                ZERO_MONEY,
            ).label("gpay"),
        ).where(
            CollectionTransaction.collection_date == target_date,
            is_effective_transaction_clause(),
        )
    ).one()

    # 4. Today's Loans Issued (principal disbursed on as_of_date)
    today_loans_issued = _money(
        db.scalar(
            select(
                func.coalesce(func.sum(LoanCycle.principal_amount), ZERO_MONEY)
            ).where(LoanCycle.disbursement_date == target_date)
        )
    )

    # 5. Today's Leaves (distinct LoanCycle IDs marked LEAVE on as_of_date)
    today_leaves = int(
        db.scalar(
            select(
                func.count(func.distinct(DailyAccountStatus.loan_cycle_id))
            ).where(
                DailyAccountStatus.collection_date == target_date,
                DailyAccountStatus.status == "LEAVE",
            )
        )
        or 0
    )

    # 6. Recent Collection Activity (latest 10 effective transactions by batch.submitted_at)
    recent_rows = db.execute(
        select(
            CollectionTransaction.id.label("transaction_id"),
            Customer.id.label("customer_id"),
            Customer.full_name.label("customer_name"),
            Account.id.label("account_id"),
            Account.account_number.label("account_number"),
            CollectionTransaction.amount.label("amount"),
            CollectionTransaction.payment_method.label("payment_method"),
            CollectionBatch.submitted_at.label("recorded_at"),
        )
        .select_from(CollectionTransaction)
        .join(CollectionBatch, CollectionBatch.id == CollectionTransaction.batch_id)
        .join(LoanCycle, LoanCycle.id == CollectionTransaction.loan_cycle_id)
        .join(Account, Account.id == LoanCycle.account_id)
        .join(Customer, Customer.id == Account.customer_id)
        .where(is_effective_transaction_clause())
        .order_by(
            CollectionBatch.submitted_at.desc(),
            CollectionTransaction.collected_at.desc(),
            CollectionTransaction.id.desc(),
        )
        .limit(10)
    ).all()

    recent_activity = [
        {
            "transaction_id": row.transaction_id,
            "customer_id": row.customer_id,
            "customer_name": row.customer_name,
            "account_id": row.account_id,
            "account_number": row.account_number,
            "amount": _money(row.amount),
            "payment_method": row.payment_method,
            "recorded_at": to_ist(row.recorded_at),
        }
        for row in recent_rows
    ]

    return {
        "as_of_date": target_date,
        "business_overview": {
            "total_customers": total_customers,
            "active_customers": active_customers,
            "total_accounts": int(account_counts.total_accounts or 0),
            "active_accounts": int(account_counts.active_accounts or 0),
            "closed_accounts": int(account_counts.closed_accounts or 0),
            "total_outstanding": total_outstanding,
        },
        "todays_overview": {
            "today_collection": _money(today_col.total),
            "today_cash_collection": _money(today_col.cash),
            "today_gpay_collection": _money(today_col.gpay),
            "today_loans_issued": today_loans_issued,
            "today_leaves": today_leaves,
            "ready_for_closure": ready_for_closure,
        },
        "closure_preview": closure_preview,
        "recent_activity": recent_activity,
    }
