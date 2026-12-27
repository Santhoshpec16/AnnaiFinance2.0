from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING

from sqlalchemy import Integer, case, func, literal, select
from sqlalchemy.orm import Session, aliased

from app.core.timezone import get_ist_today, get_period_bounds, parse_month_bounds, to_ist
from app.models.account import Account
from app.models.closure import Closure
from app.models.collection_batch import CollectionBatch
from app.models.collection_transaction import CollectionTransaction
from app.models.collection_transaction_correction import (
    CollectionTransactionCorrection,
)
from app.models.customer import Customer
from app.models.daily_account_status import DailyAccountStatus
from app.models.loan_cycle import LoanCycle
from app.services.collection_financial_service import (
    is_effective_transaction_clause,
)


ZERO_MONEY = Decimal("0.00")


def _money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _format_reference(year: int | None, number: int | None) -> str | None:
    if year is None or number is None:
        return None
    return f"{year}/{number:03d}"


def _ceil_financial_days(outstanding: Decimal, daily_amount: Decimal) -> int:
    if outstanding <= ZERO_MONEY:
        return 0
    return int((outstanding / daily_amount).to_integral_value(rounding=ROUND_CEILING))


def _classify_closure_band(outstanding: Decimal, remaining_days: int) -> str:
    if outstanding <= ZERO_MONEY:
        return "READY_FOR_CLOSURE"
    if remaining_days <= 5:
        return "RED"
    if remaining_days <= 10:
        return "YELLOW"
    if remaining_days <= 15:
        return "GREEN"
    return "GREY"


def _matches_account_search(
    search: str,
    customer_name: str,
    account_number: int | None = None,
    mobile_number: str | None = None,
) -> bool:
    q = (search or "").strip().lower()
    if not q:
        return True
    if q in (customer_name or "").lower():
        return True
    if mobile_number and q in mobile_number.lower():
        return True
    if account_number is not None:
        acc_str = str(account_number)
        if q == acc_str or q == f"#{acc_str}" or q in acc_str:
            return True
    return False


# --------------------------------------------------
# Report 1 — Daily Collection Report
# --------------------------------------------------


def get_daily_collection_report(
    db: Session,
    collection_date: date | None = None,
) -> dict:
    """
    Return customer-wise effective collection events for collection_date.

    Corrected transactions are traced back through CollectionTransactionCorrection
    to their root original CollectionBatch using a recursive CTE so that
    replacements stay grouped under the original event and timestamp.
    """
    target_date = collection_date or get_ist_today()

    orig_tx = aliased(CollectionTransaction, name="orig_tx")
    effective_clause = is_effective_transaction_clause()

    # Anchor: effective transactions belonging to target_date
    chain_cte = (
        select(
            CollectionTransaction.id.label("current_tx_id"),
            CollectionTransaction.id.label("ancestor_tx_id"),
            CollectionTransaction.batch_id.label("ancestor_batch_id"),
            literal(0, type_=Integer).label("depth"),
        )
        .where(
            CollectionTransaction.collection_date == target_date,
            effective_clause,
        )
        .cte(name="correction_chain", recursive=True)
    )

    chain_step = (
        select(
            chain_cte.c.current_tx_id,
            orig_tx.id.label("ancestor_tx_id"),
            orig_tx.batch_id.label("ancestor_batch_id"),
            (chain_cte.c.depth + 1).label("depth"),
        )
        .join(
            CollectionTransactionCorrection,
            CollectionTransactionCorrection.replacement_transaction_id
            == chain_cte.c.ancestor_tx_id,
        )
        .join(
            orig_tx,
            orig_tx.id == CollectionTransactionCorrection.original_transaction_id,
        )
    )

    chain_cte = chain_cte.union_all(chain_step)

    # Pick the deepest ancestor (root original transaction/batch) per current_tx_id
    root_map = (
        select(
            chain_cte.c.current_tx_id,
            chain_cte.c.ancestor_batch_id.label("root_batch_id"),
        )
        .distinct(chain_cte.c.current_tx_id)
        .order_by(chain_cte.c.current_tx_id, chain_cte.c.depth.desc())
        .subquery("root_batch_map")
    )

    root_batch = aliased(CollectionBatch, name="root_batch")
    current_tx = aliased(CollectionTransaction, name="current_tx")

    rows = db.execute(
        select(
            root_batch.id.label("event_id"),
            root_batch.submitted_at.label("recorded_at"),
            Customer.id.label("customer_id"),
            Customer.full_name.label("customer_name"),
            func.coalesce(
                func.sum(
                    case(
                        (current_tx.payment_method == "CASH", current_tx.amount),
                        else_=ZERO_MONEY,
                    )
                ),
                ZERO_MONEY,
            ).label("cash_amount"),
            func.coalesce(
                func.sum(
                    case(
                        (current_tx.payment_method == "UPI", current_tx.amount),
                        else_=ZERO_MONEY,
                    )
                ),
                ZERO_MONEY,
            ).label("gpay_amount"),
            func.coalesce(func.sum(current_tx.amount), ZERO_MONEY).label(
                "total_amount"
            ),
            func.count(func.distinct(Account.id)).label("account_count"),
        )
        .select_from(root_map)
        .join(current_tx, current_tx.id == root_map.c.current_tx_id)
        .join(root_batch, root_batch.id == root_map.c.root_batch_id)
        .join(LoanCycle, LoanCycle.id == current_tx.loan_cycle_id)
        .join(Account, Account.id == LoanCycle.account_id)
        .join(Customer, Customer.id == Account.customer_id)
        .group_by(
            root_batch.id,
            root_batch.submitted_at,
            Customer.id,
            Customer.full_name,
        )
        .order_by(
            root_batch.submitted_at.asc(),
            Customer.full_name.asc(),
            root_batch.id.asc(),
        )
    ).all()

    items = []
    total_cash = ZERO_MONEY
    total_gpay = ZERO_MONEY
    grand_total = ZERO_MONEY

    for row in rows:
        cash = _money(row.cash_amount)
        gpay = _money(row.gpay_amount)
        total = _money(row.total_amount)
        total_cash += cash
        total_gpay += gpay
        grand_total += total

        items.append(
            {
                "event_id": row.event_id,
                "customer_id": row.customer_id,
                "customer_name": row.customer_name,
                "recorded_at": to_ist(row.recorded_at),
                "cash_amount": cash,
                "gpay_amount": gpay,
                "total_amount": total,
                "account_count": int(row.account_count or 0),
            }
        )

    return {
        "collection_date": target_date,
        "total_cash": _money(total_cash),
        "total_gpay": _money(total_gpay),
        "grand_total": _money(grand_total),
        "event_count": len(items),
        "items": items,
    }


# --------------------------------------------------
# Report 2 — Accounts Leading to Closure
# --------------------------------------------------


def get_closure_leaderboard(
    db: Session,
    search: str | None = None,
    band: str | None = None,
) -> dict:
    """
    Return active accounts and their active LoanCycles ordered by closure urgency.

    Reuses is_effective_transaction_clause() in a single aggregate subquery
    to avoid N+1 queries and duplicate principal counting.
    """
    normalized_band = (band or "").strip().upper() or None
    allowed_bands = {"READY_FOR_CLOSURE", "RED", "YELLOW", "GREEN", "GREY"}
    if normalized_band and normalized_band not in allowed_bands:
        raise ValueError(
            "Invalid band. Must be one of: READY_FOR_CLOSURE, RED, YELLOW, GREEN, GREY."
        )

    collected_subq = (
        select(
            CollectionTransaction.loan_cycle_id.label("loan_cycle_id"),
            func.coalesce(func.sum(CollectionTransaction.amount), ZERO_MONEY).label(
                "total_collected"
            ),
        )
        .where(is_effective_transaction_clause())
        .group_by(CollectionTransaction.loan_cycle_id)
        .subquery("effective_collected_by_cycle")
    )

    rows = db.execute(
        select(
            Account.id.label("account_id"),
            Account.account_number.label("account_number"),
            Customer.id.label("customer_id"),
            Customer.full_name.label("customer_name"),
            Customer.mobile_number.label("mobile_number"),
            LoanCycle.principal_amount.label("principal_amount"),
            LoanCycle.daily_collection_amount.label("daily_collection_amount"),
            LoanCycle.disbursement_date.label("disbursement_date"),
            func.coalesce(collected_subq.c.total_collected, ZERO_MONEY).label(
                "total_collected"
            ),
        )
        .join(Customer, Customer.id == Account.customer_id)
        .join(LoanCycle, LoanCycle.account_id == Account.id)
        .outerjoin(collected_subq, collected_subq.c.loan_cycle_id == LoanCycle.id)
        .where(
            Account.status == "ACTIVE",
            LoanCycle.status == "ACTIVE",
        )
    ).all()

    items = []

    for row in rows:
        principal = _money(row.principal_amount)
        collected = _money(row.total_collected)
        daily = _money(row.daily_collection_amount)
        outstanding = _money(principal - collected)

        if outstanding < ZERO_MONEY:
            raise RuntimeError(
                "Financial data integrity error: outstanding balance is negative."
            )
        if daily <= ZERO_MONEY:
            raise RuntimeError(
                "Financial data integrity error: daily collection amount must be positive."
            )

        remaining_days = _ceil_financial_days(outstanding, daily)
        indicator = _classify_closure_band(outstanding, remaining_days)
        is_ready = outstanding == ZERO_MONEY

        if search and not _matches_account_search(
            search,
            row.customer_name,
            row.account_number,
            row.mobile_number,
        ):
            continue

        if normalized_band and indicator != normalized_band:
            continue

        items.append(
            {
                "account_id": row.account_id,
                "account_number": row.account_number,
                "customer_id": row.customer_id,
                "customer_name": row.customer_name,
                "mobile_number": row.mobile_number,
                "original_principal": principal,
                "total_collected": collected,
                "outstanding_balance": outstanding,
                "daily_collection_amount": daily,
                "disbursement_date": row.disbursement_date,
                "remaining_financial_days": remaining_days,
                "closure_indicator": indicator,
                "ready_for_closure": is_ready,
            }
        )

    items.sort(
        key=lambda item: (
            0 if item["ready_for_closure"] else 1,
            item["remaining_financial_days"],
            item["outstanding_balance"],
            item["customer_name"].lower(),
            item["account_number"],
        )
    )

    return {
        "total_accounts": len(items),
        "ready_for_closure_count": sum(
            1 for item in items if item["ready_for_closure"]
        ),
        "items": items,
    }


# --------------------------------------------------
# Report 3 — Daily Customer Leave List
# --------------------------------------------------


def get_daily_leave_report(
    db: Session,
    leave_date: date | None = None,
) -> dict:
    """
    Return leave entries for leave_date from DailyAccountStatus(status='LEAVE').

    Dynamically consolidates into FULL_CUSTOMER_LEAVE when every eligible
    active LoanCycle for that customer on leave_date has an effective LEAVE status.
    """
    target_date = leave_date or get_ist_today()

    # 1. All effective LEAVE rows for target_date (include historical/closed too)
    leave_rows = db.execute(
        select(
            Customer.id.label("customer_id"),
            Customer.full_name.label("customer_name"),
            Account.id.label("account_id"),
            Account.account_number.label("account_number"),
            LoanCycle.id.label("loan_cycle_id"),
            DailyAccountStatus.leave_reason.label("leave_reason"),
        )
        .join(LoanCycle, LoanCycle.id == DailyAccountStatus.loan_cycle_id)
        .join(Account, Account.id == LoanCycle.account_id)
        .join(Customer, Customer.id == Account.customer_id)
        .where(
            DailyAccountStatus.collection_date == target_date,
            DailyAccountStatus.status == "LEAVE",
        )
        .order_by(Customer.full_name.asc(), Account.account_number.asc())
    ).all()

    if not leave_rows:
        return {
            "leave_date": target_date,
            "total_entries": 0,
            "total_leave_accounts": 0,
            "items": [],
        }

    leaves_by_customer: dict = defaultdict(list)
    for row in leave_rows:
        leaves_by_customer[row.customer_id].append(row)

    customer_ids = list(leaves_by_customer.keys())

    # 2. Eligible distinct accounts per customer on target_date reconstructed
    #    from disbursement_date and Closure.closure_date so closing/renewing an
    #    account later never changes historical full-customer leave classification.
    eligible_counts_rows = db.execute(
        select(
            Account.customer_id,
            func.count(func.distinct(LoanCycle.account_id)),
        )
        .join(LoanCycle, LoanCycle.account_id == Account.id)
        .outerjoin(Closure, Closure.loan_cycle_id == LoanCycle.id)
        .where(
            Account.customer_id.in_(customer_ids),
            LoanCycle.disbursement_date < target_date,
            (Closure.id.is_(None)) | (Closure.closure_date >= target_date),
        )
        .group_by(Account.customer_id)
    ).all()

    eligible_counts = {
        cust_id: int(cnt or 0) for cust_id, cnt in eligible_counts_rows
    }

    items = []

    for customer_id, cust_leaves in leaves_by_customer.items():
        customer_name = cust_leaves[0].customer_name
        eligible_count = eligible_counts.get(customer_id, 0)
        leave_account_count = len({r.account_id for r in cust_leaves})

        # Full-customer leave when every eligible account on target_date is on leave
        is_full_customer_leave = (
            eligible_count > 1 and leave_account_count >= eligible_count
        ) or (
            eligible_count == 0 and leave_account_count > 1
        )

        if is_full_customer_leave:
            distinct_reasons = list(
                dict.fromkeys(
                    r.leave_reason.strip()
                    for r in cust_leaves
                    if r.leave_reason and r.leave_reason.strip()
                )
            )
            combined_reason = (
                " | ".join(distinct_reasons) if distinct_reasons else None
            )
            items.append(
                {
                    "leave_type": "FULL_CUSTOMER_LEAVE",
                    "customer_id": customer_id,
                    "customer_name": customer_name,
                    "account_id": None,
                    "account_number": None,
                    "affected_accounts_count": leave_account_count,
                    "leave_date": target_date,
                    "leave_reason": combined_reason,
                }
            )
        else:
            for row in cust_leaves:
                items.append(
                    {
                        "leave_type": "ACCOUNT_LEAVE",
                        "customer_id": customer_id,
                        "customer_name": customer_name,
                        "account_id": row.account_id,
                        "account_number": row.account_number,
                        "affected_accounts_count": 1,
                        "leave_date": target_date,
                        "leave_reason": row.leave_reason,
                    }
                )

    items.sort(
        key=lambda item: (
            0 if item["leave_type"] == "FULL_CUSTOMER_LEAVE" else 1,
            item["customer_name"].lower(),
            item["account_number"] or 0,
        )
    )

    return {
        "leave_date": target_date,
        "total_entries": len(items),
        "total_leave_accounts": len(leave_rows),
        "items": items,
    }


# --------------------------------------------------
# Report 4 — Monthly Loan Lending Registry
# --------------------------------------------------


def get_lending_registry_report(
    db: Session,
    month: str | None = None,
    search: str | None = None,
) -> dict:
    """
    Return all loan disbursements (initial & renewal) for the selected YYYY-MM month.

    Reads directly from LoanCycle without exposing cycle_number or internal terminology.
    """
    if not month:
        today = get_ist_today()
        month = f"{today.year:04d}-{today.month:02d}"

    month_start, next_month_start, _, _, _ = parse_month_bounds(month)
    month_end = next_month_start - timedelta(days=1)

    rows = db.execute(
        select(
            LoanCycle.disbursement_date,
            Customer.id.label("customer_id"),
            Customer.full_name.label("customer_name"),
            Account.id.label("account_id"),
            Account.account_number.label("account_number"),
            LoanCycle.principal_amount,
            LoanCycle.interest_rate,
            LoanCycle.upfront_interest,
            LoanCycle.net_handover_amount,
            LoanCycle.duration_days,
            LoanCycle.reference_year,
            LoanCycle.reference_number,
        )
        .join(Account, Account.id == LoanCycle.account_id)
        .join(Customer, Customer.id == Account.customer_id)
        .where(
            LoanCycle.disbursement_date >= month_start,
            LoanCycle.disbursement_date < next_month_start,
        )
        .order_by(
            LoanCycle.disbursement_date.asc(),
            LoanCycle.reference_year.asc().nulls_last(),
            LoanCycle.reference_number.asc().nulls_last(),
            Customer.full_name.asc(),
            Account.account_number.asc(),
        )
    ).all()

    items = []
    total_principal = ZERO_MONEY
    total_upfront = ZERO_MONEY
    total_handover = ZERO_MONEY

    for row in rows:
        if search and not _matches_account_search(
            search,
            row.customer_name,
            row.account_number,
        ):
            continue

        principal = _money(row.principal_amount)
        upfront = _money(row.upfront_interest)
        handover = _money(row.net_handover_amount)

        total_principal += principal
        total_upfront += upfront
        total_handover += handover

        items.append(
            {
                "disbursement_date": row.disbursement_date,
                "customer_id": row.customer_id,
                "customer_name": row.customer_name,
                "account_id": row.account_id,
                "account_number": row.account_number,
                "principal_amount": principal,
                "interest_rate": row.interest_rate,
                "upfront_interest": upfront,
                "net_handover_amount": handover,
                "duration_days": row.duration_days,
                "reference_year": row.reference_year,
                "reference_number": row.reference_number,
                "formatted_reference_number": _format_reference(
                    row.reference_year,
                    row.reference_number,
                ),
            }
        )

    return {
        "month": month.strip(),
        "period_start": month_start,
        "period_end": month_end,
        "total_loans": len(items),
        "total_principal": _money(total_principal),
        "total_upfront_interest": _money(total_upfront),
        "total_net_handover": _money(total_handover),
        "items": items,
    }


# --------------------------------------------------
# Report 5 — Weekly & Monthly Customer Payment Records
# --------------------------------------------------


def get_payment_records_report(
    db: Session,
    view: str = "CUSTOMER",
    period: str = "CURRENT_WEEK",
    from_date: date | None = None,
    to_date: date | None = None,
    search: str | None = None,
) -> dict:
    """
    Return daily effective collection totals grouped by CUSTOMER or ACCOUNT
    across Monday-Sunday weeks, calendar months, or a custom date range.
    """
    normalized_view = (view or "").strip().upper()
    if normalized_view not in ("CUSTOMER", "ACCOUNT"):
        raise ValueError("Invalid view. Must be CUSTOMER or ACCOUNT.")

    normalized_period = (period or "").strip().upper()
    period_start, period_end = get_period_bounds(
        period=normalized_period,
        from_date=from_date,
        to_date=to_date,
    )

    if normalized_view == "CUSTOMER":
        stmt = (
            select(
                Customer.id.label("customer_id"),
                Customer.full_name.label("customer_name"),
                CollectionTransaction.collection_date.label("collection_date"),
                func.coalesce(func.sum(CollectionTransaction.amount), ZERO_MONEY).label(
                    "total_payment"
                ),
            )
            .select_from(CollectionTransaction)
            .join(LoanCycle, LoanCycle.id == CollectionTransaction.loan_cycle_id)
            .join(Account, Account.id == LoanCycle.account_id)
            .join(Customer, Customer.id == Account.customer_id)
            .where(
                CollectionTransaction.collection_date >= period_start,
                CollectionTransaction.collection_date <= period_end,
                is_effective_transaction_clause(),
            )
            .group_by(
                Customer.id,
                Customer.full_name,
                CollectionTransaction.collection_date,
            )
            .order_by(
                Customer.full_name.asc(),
                CollectionTransaction.collection_date.asc(),
            )
        )
    else:
        stmt = (
            select(
                Customer.id.label("customer_id"),
                Customer.full_name.label("customer_name"),
                Account.id.label("account_id"),
                Account.account_number.label("account_number"),
                CollectionTransaction.collection_date.label("collection_date"),
                func.coalesce(func.sum(CollectionTransaction.amount), ZERO_MONEY).label(
                    "total_payment"
                ),
            )
            .select_from(CollectionTransaction)
            .join(LoanCycle, LoanCycle.id == CollectionTransaction.loan_cycle_id)
            .join(Account, Account.id == LoanCycle.account_id)
            .join(Customer, Customer.id == Account.customer_id)
            .where(
                CollectionTransaction.collection_date >= period_start,
                CollectionTransaction.collection_date <= period_end,
                is_effective_transaction_clause(),
            )
            .group_by(
                Customer.id,
                Customer.full_name,
                Account.id,
                Account.account_number,
                CollectionTransaction.collection_date,
            )
            .order_by(
                Customer.full_name.asc(),
                Account.account_number.asc(),
                CollectionTransaction.collection_date.asc(),
            )
        )

    rows = db.execute(stmt).all()
    items = []
    total_collection = ZERO_MONEY

    for row in rows:
        acc_num = row.account_number if normalized_view == "ACCOUNT" else None
        acc_id = row.account_id if normalized_view == "ACCOUNT" else None

        if search and not _matches_account_search(
            search,
            row.customer_name,
            acc_num,
        ):
            continue

        payment = _money(row.total_payment)
        total_collection += payment

        items.append(
            {
                "customer_id": row.customer_id,
                "customer_name": row.customer_name,
                "account_id": acc_id,
                "account_number": acc_num,
                "collection_date": row.collection_date,
                "total_payment": payment,
            }
        )

    return {
        "view": normalized_view,
        "period": normalized_period,
        "period_start": period_start,
        "period_end": period_end,
        "total_collection": _money(total_collection),
        "record_count": len(items),
        "items": items,
    }


# --------------------------------------------------
# Report 6 — Monthly Account Payment Attendance
# --------------------------------------------------


def get_monthly_attendance_report(
    db: Session,
    month: str | None = None,
    search: str | None = None,
) -> dict:
    """
    Return the calendar-day attendance matrix for a YYYY-MM month.

    Includes only accounts with at least one effective collection in the month
    (including subsequently closed accounts). Cells show aggregated effective
    amount if > 0, '-' exclusively for LEAVE, or None otherwise.
    """
    if not month:
        today = get_ist_today()
        month = f"{today.year:04d}-{today.month:02d}"

    month_start, next_month_start, year, month_num, days_in_month = parse_month_bounds(
        month
    )
    day_columns = list(range(1, days_in_month + 1))

    # Query 1: Aggregated effective collections per (account_id, collection_date)
    tx_rows = db.execute(
        select(
            Account.id.label("account_id"),
            Account.account_number.label("account_number"),
            Account.status.label("account_status"),
            Customer.id.label("customer_id"),
            Customer.full_name.label("customer_name"),
            CollectionTransaction.collection_date.label("collection_date"),
            func.coalesce(func.sum(CollectionTransaction.amount), ZERO_MONEY).label(
                "daily_amount"
            ),
        )
        .select_from(CollectionTransaction)
        .join(LoanCycle, LoanCycle.id == CollectionTransaction.loan_cycle_id)
        .join(Account, Account.id == LoanCycle.account_id)
        .join(Customer, Customer.id == Account.customer_id)
        .where(
            CollectionTransaction.collection_date >= month_start,
            CollectionTransaction.collection_date < next_month_start,
            is_effective_transaction_clause(),
        )
        .group_by(
            Account.id,
            Account.account_number,
            Account.status,
            Customer.id,
            Customer.full_name,
            CollectionTransaction.collection_date,
        )
    ).all()

    accounts_meta: dict = {}
    payments_by_account: dict = defaultdict(dict)

    for row in tx_rows:
        amount = _money(row.daily_amount)
        if amount <= ZERO_MONEY:
            continue
        if search and not _matches_account_search(
            search,
            row.customer_name,
            row.account_number,
        ):
            continue
        accounts_meta[row.account_id] = {
            "account_id": row.account_id,
            "account_number": row.account_number,
            "account_status": row.account_status,
            "customer_id": row.customer_id,
            "customer_name": row.customer_name,
        }
        payments_by_account[row.account_id][row.collection_date.day] = amount

    qualifying_account_ids = list(accounts_meta.keys())

    # Query 2: LEAVE records strictly for qualifying accounts in this month
    leaves_by_account: dict = defaultdict(set)
    if qualifying_account_ids:
        leave_rows = db.execute(
            select(
                LoanCycle.account_id,
                DailyAccountStatus.collection_date,
            )
            .join(LoanCycle, LoanCycle.id == DailyAccountStatus.loan_cycle_id)
            .where(
                LoanCycle.account_id.in_(qualifying_account_ids),
                DailyAccountStatus.collection_date >= month_start,
                DailyAccountStatus.collection_date < next_month_start,
                DailyAccountStatus.status == "LEAVE",
            )
            .distinct()
        ).all()
        for acc_id, col_date in leave_rows:
            leaves_by_account[acc_id].add(col_date.day)

    rows = []
    grand_total = ZERO_MONEY

    for acc_id in sorted(
        qualifying_account_ids,
        key=lambda aid: (
            accounts_meta[aid]["customer_name"].lower(),
            accounts_meta[aid]["account_number"],
            str(aid),
        ),
    ):
        meta = accounts_meta[acc_id]
        pay_map = payments_by_account[acc_id]
        leave_days = leaves_by_account.get(acc_id, set())

        daily_values: dict[int, Decimal | str | None] = {}
        row_total = ZERO_MONEY

        for day in day_columns:
            if day in pay_map:
                daily_values[day] = pay_map[day]
                row_total += pay_map[day]
            elif day in leave_days:
                daily_values[day] = "-"
            else:
                daily_values[day] = None

        row_total = _money(row_total)
        grand_total += row_total

        rows.append(
            {
                **meta,
                "daily_values": daily_values,
                "row_total": row_total,
            }
        )

    return {
        "month": month.strip(),
        "year": year,
        "month_number": month_num,
        "days_in_month": days_in_month,
        "day_columns": day_columns,
        "account_count": len(rows),
        "grand_total": _money(grand_total),
        "rows": rows,
    }
