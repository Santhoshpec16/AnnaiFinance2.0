from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.account import Account
from app.models.loan_cycle import LoanCycle
from app.models.daily_account_status import DailyAccountStatus
from app.models.collection_transaction import CollectionTransaction
from app.services.collection_financial_service import (
    is_effective_transaction_clause,
)


def _money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(
        Decimal("0.01")
    )


def _get_effective_collection_totals(
    db: Session,
    cycle_ids: list[UUID],
    collection_date: date,
):
    """
    Retrieve correction-aware lifetime and daily totals.

    Superseded transactions are excluded.
    Replacement transactions remain effective unless
    they are subsequently superseded themselves.
    """

    if not cycle_ids:
        return {}, {}

    effective_transaction = is_effective_transaction_clause()

    lifetime_rows = db.execute(
        select(
            CollectionTransaction.loan_cycle_id,
            func.sum(CollectionTransaction.amount),
        )
        .where(
            CollectionTransaction.loan_cycle_id.in_(cycle_ids),
            effective_transaction,
        )
        .group_by(CollectionTransaction.loan_cycle_id)
    ).all()

    lifetime_totals = {
        cycle_id: _money(amount)
        for cycle_id, amount in lifetime_rows
    }

    daily_rows = db.execute(
        select(
            CollectionTransaction.loan_cycle_id,
            func.sum(CollectionTransaction.amount),
            func.count(CollectionTransaction.id),
        )
        .where(
            CollectionTransaction.loan_cycle_id.in_(cycle_ids),
            CollectionTransaction.collection_date == collection_date,
            effective_transaction,
        )
        .group_by(CollectionTransaction.loan_cycle_id)
    ).all()

    daily_totals = {}
    daily_counts = {}

    for cycle_id, amount, count in daily_rows:
        daily_totals[cycle_id] = _money(amount)
        daily_counts[cycle_id] = count

    return (
        lifetime_totals,
        {
            cycle_id: (
                daily_totals.get(cycle_id, Decimal("0.00")),
                daily_counts.get(cycle_id, 0),
            )
            for cycle_id in cycle_ids
        },
    )


def _get_daily_collection_records(
    db: Session,
    collection_date: date,
):
    """
    Retrieve eligible active accounts and their active LoanCycles.
    """

    if collection_date > date.today():
        raise ValueError(
            "Collection date cannot be in the future."
        )

    rows = db.execute(
        select(
            Customer,
            Account,
            LoanCycle,
            DailyAccountStatus,
        )
        .join(
            Account,
            Account.customer_id == Customer.id,
        )
        .join(
            LoanCycle,
            LoanCycle.account_id == Account.id,
        )
        .outerjoin(
            DailyAccountStatus,
            and_(
                DailyAccountStatus.loan_cycle_id == LoanCycle.id,
                DailyAccountStatus.collection_date == collection_date,
            ),
        )
        .where(
            Customer.status == "ACTIVE",
            Account.status == "ACTIVE",
            LoanCycle.status == "ACTIVE",
            LoanCycle.disbursement_date < collection_date,
        )
        .order_by(
            Customer.full_name,
            Account.account_number,
            LoanCycle.cycle_number,
        )
    ).all()

    cycle_ids = [
        cycle.id
        for _, _, cycle, _ in rows
    ]

    lifetime_totals, daily_data = (
        _get_effective_collection_totals(
            db,
            cycle_ids,
            collection_date,
        )
    )

    records_by_customer = {}

    for customer, account, cycle, daily_status in rows:

        total_collected = lifetime_totals.get(
            cycle.id,
            Decimal("0.00"),
        )

        principal = _money(cycle.principal_amount)

        outstanding = _money(
            principal - total_collected
        )

        if outstanding < Decimal("0.00"):
            raise RuntimeError(
                "Financial data integrity error: "
                "outstanding balance is negative."
            )

        collected_today, transactions_today = (
            daily_data.get(
                cycle.id,
                (Decimal("0.00"), 0),
            )
        )

        status_value = (
            daily_status.status
            if daily_status is not None
            else None
        )

        account_item = {
            "account_id": account.id,
            "account_number": account.account_number,

            "loan_cycle_id": cycle.id,
            "cycle_number": cycle.cycle_number,

            "principal_amount": principal,
            "daily_collection_amount": _money(
                cycle.daily_collection_amount
            ),
            "duration_days": cycle.duration_days,
            "disbursement_date": cycle.disbursement_date,

            "total_collected": total_collected,
            "outstanding_principal": outstanding,

            "daily_status": status_value,
            "leave_reason": (
                daily_status.leave_reason
                if status_value == "LEAVE"
                else None
            ),

            "collected_today": collected_today,
            "transactions_today": transactions_today,
        }

        if customer.id not in records_by_customer:
            records_by_customer[customer.id] = {
                "customer": customer,
                "accounts": [],
            }

        records_by_customer[customer.id]["accounts"].append(
            account_item
        )

    return records_by_customer


def get_daily_collection_list(
    db: Session,
    collection_date: date,
    status_filter: str = "ALL",
):
    """
    Return customer summaries for the Daily Collection page.

    The filter is read-only. No daily status is created here.
    """

    normalized_filter = status_filter.strip().upper()

    allowed_filters = {
        "ALL",
        "COLLECTED",
        "LEAVE",
        "UNMARKED",
    }

    if normalized_filter not in allowed_filters:
        raise ValueError(
            "Invalid collection filter."
        )

    records = _get_daily_collection_records(
        db,
        collection_date,
    )

    customers = []
    matching_account_count = 0

    for customer_data in records.values():

        customer = customer_data["customer"]
        accounts = customer_data["accounts"]

        matching_accounts = [
            account
            for account in accounts
            if (
                normalized_filter == "ALL"
                or (
                    normalized_filter == "COLLECTED"
                    and account["daily_status"] == "COLLECTED"
                )
                or (
                    normalized_filter == "LEAVE"
                    and account["daily_status"] == "LEAVE"
                )
                or (
                    normalized_filter == "UNMARKED"
                    and account["daily_status"] is None
                )
            )
        ]

        if not matching_accounts:
            continue

        matching_account_count += len(matching_accounts)

        customers.append({
            "customer_id": customer.id,
            "customer_name": customer.full_name,
            "mobile_number": customer.mobile_number,
            "area": customer.area,

            "total_accounts": len(accounts),
            "matching_accounts": len(matching_accounts),

            "collected_accounts": sum(
                account["daily_status"] == "COLLECTED"
                for account in accounts
            ),

            "leave_accounts": sum(
                account["daily_status"] == "LEAVE"
                for account in accounts
            ),

            "total_collected_today": _money(
                sum(
                    (
                        account["collected_today"]
                        for account in accounts
                    ),
                    Decimal("0.00"),
                )
            ),
        })

    return {
        "collection_date": collection_date,
        "total_customers": len(customers),
        "total_accounts": matching_account_count,
        "customers": customers,
    }


def get_customer_daily_collection(
    db: Session,
    customer_id: UUID,
    collection_date: date,
):
    """
    Return all eligible active accounts for one customer.

    This intentionally ignores the list filter so the
    workspace always displays all eligible accounts.
    """

    records = _get_daily_collection_records(
        db,
        collection_date,
    )

    customer_data = records.get(customer_id)

    if customer_data is None:
        customer = db.get(Customer, customer_id)

        if customer is None:
            raise ValueError("Customer not found.")

        if customer.status != "ACTIVE":
            raise ValueError("Customer is not active.")

        return {
            "collection_date": collection_date,
            "customer_id": customer.id,
            "customer_name": customer.full_name,
            "mobile_number": customer.mobile_number,
            "area": customer.area,
            "total_accounts": 0,
            "collected_accounts": 0,
            "leave_accounts": 0,
            "total_collected_today": Decimal("0.00"),
            "accounts": [],
        }

    customer = customer_data["customer"]
    accounts = customer_data["accounts"]

    return {
        "collection_date": collection_date,

        "customer_id": customer.id,
        "customer_name": customer.full_name,
        "mobile_number": customer.mobile_number,
        "area": customer.area,

        "total_accounts": len(accounts),

        "collected_accounts": sum(
            account["daily_status"] == "COLLECTED"
            for account in accounts
        ),

        "leave_accounts": sum(
            account["daily_status"] == "LEAVE"
            for account in accounts
        ),

        "total_collected_today": _money(
            sum(
                (
                    account["collected_today"]
                    for account in accounts
                ),
                Decimal("0.00"),
            )
        ),

        "accounts": accounts,
    }