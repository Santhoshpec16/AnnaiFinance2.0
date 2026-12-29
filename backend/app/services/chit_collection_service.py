from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.chit_account import ChitAccount
from app.models.chit_collection import ChitCollection
from app.models.chit_daily_status import ChitDailyStatus
from app.models.chit_group import ChitGroup
from app.models.chit_period import ChitPeriod
from app.models.customer import Customer
from app.schemas.chit_collection import ChitCollectionCreate, ChitLeaveCreate
from app.services.audit_service import add_audit_log


ZERO = Decimal("0.00")


def _to_decimal(val) -> Decimal:
    if val is None:
        return ZERO
    if isinstance(val, Decimal):
        return val.quantize(Decimal("0.01"))
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _format_collection_row(
    col: ChitCollection,
    customer: Customer,
    group: ChitGroup,
    period: ChitPeriod,
    *,
    replayed: bool = False,
) -> dict:
    return {
        "id": col.id,
        "chit_account_id": col.chit_account_id,
        "chit_group_id": col.chit_group_id,
        "chit_period_id": col.chit_period_id,
        "customer_name": customer.full_name,
        "group_code": group.group_code,
        "display_name": f"{customer.full_name} #{group.group_code}",
        "period_number": period.period_number,
        "collection_date": col.collection_date,
        "collected_at": col.collected_at,
        "amount": _to_decimal(col.amount),
        "payment_method": col.payment_method,
        "notes": col.notes,
        "idempotency_key": col.idempotency_key,
        "replayed": replayed,
    }


def _same_payload(existing: ChitCollection, data: ChitCollectionCreate) -> bool:
    return (
        existing.chit_account_id == data.chit_account_id
        and existing.collection_date == data.collection_date
        and _to_decimal(existing.amount) == _to_decimal(data.amount)
        and existing.payment_method == data.payment_method
        and (existing.notes or None) == (data.notes or None)
    )


def _fetch_collection_detail(
    db: Session,
    collection_id: UUID,
    *,
    replayed: bool = False,
) -> dict:
    row = db.execute(
        select(ChitCollection, ChitAccount, Customer, ChitGroup, ChitPeriod)
        .join(ChitAccount, ChitAccount.id == ChitCollection.chit_account_id)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .join(ChitGroup, ChitGroup.id == ChitCollection.chit_group_id)
        .join(ChitPeriod, ChitPeriod.id == ChitCollection.chit_period_id)
        .where(ChitCollection.id == collection_id)
    ).first()
    if row is None:
        raise ValueError("Chit collection not found.")
    col, _acc, customer, group, period = row
    return _format_collection_row(col, customer, group, period, replayed=replayed)


def _handle_idempotency_collision(
    db: Session,
    data: ChitCollectionCreate,
) -> dict:
    # Safe, DB-agnostic handling: avoid brittle driver-specific constraint string
    # parsing. Never expose SQL error details or misclassify an unknown integrity
    # failure as an idempotency replay.
    existing = db.scalar(
        select(ChitCollection).where(
            ChitCollection.idempotency_key == data.idempotency_key
        )
    )
    if existing is None:
        raise ValueError("Payment could not be recorded due to a conflict.")
    if not _same_payload(existing, data):
        raise ValueError(
            "Idempotency key has already been used with different payment details."
        )
    return _fetch_collection_detail(db, existing.id, replayed=True)


# --------------------------------------------------
# Stage 4A — Payment Recording
# --------------------------------------------------


def record_chit_payment(
    db: Session,
    data: ChitCollectionCreate,
    created_by: UUID,
) -> dict:
    # Fast idempotency check before locking group
    existing = db.scalar(
        select(ChitCollection).where(
            ChitCollection.idempotency_key == data.idempotency_key
        )
    )
    if existing is not None:
        if not _same_payload(existing, data):
            raise ValueError(
                "Idempotency key has already been used with different payment details."
            )
        return _fetch_collection_detail(db, existing.id, replayed=True)

    try:
        account = db.get(ChitAccount, data.chit_account_id)
        if account is None:
            raise ValueError("Chit account not found.")
        if account.status != "ACTIVE":
            raise ValueError("Payments can only be recorded for ACTIVE chit accounts.")

        group = db.scalar(
            select(ChitGroup)
            .where(ChitGroup.id == account.chit_group_id)
            .with_for_update()
        )
        if group is None:
            raise ValueError("Chit group not found.")
        if group.status != "ACTIVE":
            raise ValueError("Payments can only be recorded for ACTIVE chit groups.")

        period = db.scalar(
            select(ChitPeriod)
            .where(
                ChitPeriod.chit_group_id == group.id,
                ChitPeriod.status == "ACTIVE",
            )
            .with_for_update()
        )
        if period is None:
            raise ValueError("No active payment period exists for this chit group.")

        if not (period.start_date <= data.collection_date <= period.end_date):
            raise ValueError(
                f"Collection date must fall within the active period "
                f"({period.start_date} to {period.end_date})."
            )

        existing_leave = db.scalar(
            select(ChitDailyStatus.id).where(
                ChitDailyStatus.chit_account_id == account.id,
                ChitDailyStatus.chit_period_id == period.id,
                ChitDailyStatus.collection_date == data.collection_date,
                ChitDailyStatus.status == "LEAVE",
            )
        )
        if existing_leave is not None:
            raise ValueError(
                "Cannot record payment on a date marked as leave. "
                "Remove the leave first to record a payment."
            )

        customer = db.get(Customer, account.customer_id)
        if customer is None:
            raise ValueError("Customer not found.")

        col = ChitCollection(
            chit_group_id=group.id,
            chit_account_id=account.id,
            chit_period_id=period.id,
            amount=data.amount,
            payment_method=data.payment_method,
            collection_date=data.collection_date,
            idempotency_key=data.idempotency_key,
            notes=data.notes,
            created_by=created_by,
        )
        db.add(col)
        db.flush()

        add_audit_log(
            db,
            record_type="CHIT_COLLECTION",
            record_id=col.id,
            action="CREATE",
            modified_by=created_by,
            new_values={
                "chit_group_id": str(group.id),
                "chit_account_id": str(account.id),
                "chit_period_id": str(period.id),
                "period_number": period.period_number,
                "collection_date": str(data.collection_date),
                "amount": str(data.amount),
                "payment_method": data.payment_method,
            },
        )
        db.commit()
        return _format_collection_row(col, customer, group, period, replayed=False)
    except IntegrityError:
        db.rollback()
        return _handle_idempotency_collision(db, data)
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Stage 4A — Transaction History & Account Period Summary
# --------------------------------------------------


def list_account_chit_collections(
    db: Session,
    account_id: UUID,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    account = db.get(ChitAccount, account_id)
    if account is None:
        raise ValueError("Chit account not found.")

    filters = [ChitCollection.chit_account_id == account_id]
    if date_from is not None:
        filters.append(ChitCollection.collection_date >= date_from)
    if date_to is not None:
        filters.append(ChitCollection.collection_date <= date_to)

    total = int(
        db.scalar(select(func.count(ChitCollection.id)).where(*filters)) or 0
    )

    rows = db.execute(
        select(ChitCollection, Customer, ChitGroup, ChitPeriod)
        .join(ChitAccount, ChitAccount.id == ChitCollection.chit_account_id)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .join(ChitGroup, ChitGroup.id == ChitCollection.chit_group_id)
        .join(ChitPeriod, ChitPeriod.id == ChitCollection.chit_period_id)
        .where(*filters)
        .order_by(
            ChitCollection.collection_date.desc(),
            ChitCollection.collected_at.desc(),
            ChitCollection.created_at.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    return {
        "items": [
            _format_collection_row(col, customer, group, period)
            for col, customer, group, period in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def list_period_chit_collections(
    db: Session,
    group_id: UUID,
    period_number: int,
    *,
    payment_method: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    group = db.get(ChitGroup, group_id)
    if group is None:
        raise ValueError("Chit group not found.")

    period = db.scalar(
        select(ChitPeriod).where(
            ChitPeriod.chit_group_id == group_id,
            ChitPeriod.period_number == period_number,
        )
    )
    if period is None:
        raise ValueError("Chit period not found for this group.")

    filters = [
        ChitCollection.chit_group_id == group_id,
        ChitCollection.chit_period_id == period.id,
    ]
    if payment_method:
        normalized = payment_method.strip().upper()
        if normalized not in ("CASH", "UPI"):
            raise ValueError("Invalid payment method filter. Use CASH or UPI.")
        filters.append(ChitCollection.payment_method == normalized)
    if date_from is not None:
        filters.append(ChitCollection.collection_date >= date_from)
    if date_to is not None:
        filters.append(ChitCollection.collection_date <= date_to)

    total = int(
        db.scalar(select(func.count(ChitCollection.id)).where(*filters)) or 0
    )

    rows = db.execute(
        select(ChitCollection, Customer, ChitGroup, ChitPeriod)
        .join(ChitAccount, ChitAccount.id == ChitCollection.chit_account_id)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .join(ChitGroup, ChitGroup.id == ChitCollection.chit_group_id)
        .join(ChitPeriod, ChitPeriod.id == ChitCollection.chit_period_id)
        .where(*filters)
        .order_by(
            ChitCollection.collection_date.desc(),
            ChitCollection.collected_at.desc(),
            ChitCollection.created_at.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    return {
        "items": [
            _format_collection_row(col, customer, group, period)
            for col, customer, group, period in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def get_account_period_summary(
    db: Session,
    account_id: UUID,
    period_number: int,
) -> dict:
    acc_row = db.execute(
        select(ChitAccount, Customer, ChitGroup)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .join(ChitGroup, ChitGroup.id == ChitAccount.chit_group_id)
        .where(ChitAccount.id == account_id)
    ).first()
    if acc_row is None:
        raise ValueError("Chit account not found.")
    account, customer, group = acc_row

    period = db.scalar(
        select(ChitPeriod).where(
            ChitPeriod.chit_group_id == group.id,
            ChitPeriod.period_number == period_number,
        )
    )
    if period is None:
        raise ValueError("Chit period not found for this group.")

    agg = db.execute(
        select(
            func.coalesce(func.sum(ChitCollection.amount), 0).label("total_collected"),
            func.count(ChitCollection.id).label("transaction_count"),
            func.coalesce(
                func.sum(
                    case(
                        (ChitCollection.payment_method == "CASH", ChitCollection.amount),
                        else_=0,
                    )
                ),
                0,
            ).label("cash_total"),
            func.coalesce(
                func.sum(
                    case(
                        (ChitCollection.payment_method == "UPI", ChitCollection.amount),
                        else_=0,
                    )
                ),
                0,
            ).label("upi_total"),
            func.min(ChitCollection.collection_date).label("first_payment_date"),
            func.max(ChitCollection.collection_date).label("latest_payment_date"),
        ).where(
            ChitCollection.chit_account_id == account.id,
            ChitCollection.chit_period_id == period.id,
        )
    ).first()

    payment_dates = list(
        db.scalars(
            select(ChitCollection.collection_date)
            .where(
                ChitCollection.chit_account_id == account.id,
                ChitCollection.chit_period_id == period.id,
            )
            .distinct()
            .order_by(ChitCollection.collection_date.asc())
        ).all()
    )

    leave_dates = list(
        db.scalars(
            select(ChitDailyStatus.collection_date)
            .where(
                ChitDailyStatus.chit_account_id == account.id,
                ChitDailyStatus.chit_period_id == period.id,
                ChitDailyStatus.status == "LEAVE",
            )
            .order_by(ChitDailyStatus.collection_date.asc())
        ).all()
    )

    return {
        "chit_account_id": account.id,
        "customer_id": customer.id,
        "customer_name": customer.full_name,
        "group_code": group.group_code,
        "group_name": group.group_name,
        "display_name": f"{customer.full_name} #{group.group_code}",
        "period_number": period.period_number,
        "start_date": period.start_date,
        "end_date": period.end_date,
        "total_collected": _to_decimal(agg.total_collected if agg else 0),
        "transaction_count": int(agg.transaction_count if agg else 0),
        "cash_total": _to_decimal(agg.cash_total if agg else 0),
        "upi_total": _to_decimal(agg.upi_total if agg else 0),
        "first_payment_date": agg.first_payment_date if agg else None,
        "latest_payment_date": agg.latest_payment_date if agg else None,
        "payment_dates": payment_dates,
        "leave_dates": leave_dates,
    }


# --------------------------------------------------
# Stage 4B — Explicit Leave Management
# --------------------------------------------------


def mark_chit_leave(
    db: Session,
    account_id: UUID,
    data: ChitLeaveCreate,
    created_by: UUID,
) -> dict:
    try:
        account = db.get(ChitAccount, account_id)
        if account is None:
            raise ValueError("Chit account not found.")
        if account.status != "ACTIVE":
            raise ValueError("Leave can only be marked for ACTIVE chit accounts.")

        group = db.scalar(
            select(ChitGroup)
            .where(ChitGroup.id == account.chit_group_id)
            .with_for_update()
        )
        if group is None:
            raise ValueError("Chit group not found.")
        if group.status != "ACTIVE":
            raise ValueError("Leave can only be marked for ACTIVE chit groups.")

        period = db.scalar(
            select(ChitPeriod)
            .where(
                ChitPeriod.chit_group_id == group.id,
                ChitPeriod.status == "ACTIVE",
            )
            .with_for_update()
        )
        if period is None:
            raise ValueError("No active payment period exists for this chit group.")

        if not (period.start_date <= data.collection_date <= period.end_date):
            raise ValueError(
                f"Leave date must fall within the active period "
                f"({period.start_date} to {period.end_date})."
            )

        existing_payment = db.scalar(
            select(ChitCollection.id).where(
                ChitCollection.chit_account_id == account.id,
                ChitCollection.chit_period_id == period.id,
                ChitCollection.collection_date == data.collection_date,
            )
        )
        if existing_payment is not None:
            raise ValueError(
                "Cannot mark leave on a date where a payment has already been recorded."
            )

        existing_leave = db.scalar(
            select(ChitDailyStatus.id).where(
                ChitDailyStatus.chit_account_id == account.id,
                ChitDailyStatus.chit_period_id == period.id,
                ChitDailyStatus.collection_date == data.collection_date,
            )
        )
        if existing_leave is not None:
            raise ValueError("Leave is already marked for this account on this date.")

        leave_row = ChitDailyStatus(
            chit_group_id=group.id,
            chit_account_id=account.id,
            chit_period_id=period.id,
            collection_date=data.collection_date,
            status="LEAVE",
            leave_reason=data.leave_reason,
            created_by=created_by,
        )
        db.add(leave_row)
        db.flush()

        add_audit_log(
            db,
            record_type="CHIT_DAILY_STATUS",
            record_id=leave_row.id,
            action="MARK_LEAVE",
            modified_by=created_by,
            new_values={
                "chit_group_id": str(group.id),
                "chit_account_id": str(account.id),
                "chit_period_id": str(period.id),
                "collection_date": str(data.collection_date),
                "status": "LEAVE",
                "leave_reason": data.leave_reason,
            },
        )
        db.commit()
        return {
            "id": leave_row.id,
            "chit_account_id": leave_row.chit_account_id,
            "chit_group_id": leave_row.chit_group_id,
            "chit_period_id": leave_row.chit_period_id,
            "period_number": period.period_number,
            "collection_date": leave_row.collection_date,
            "status": "LEAVE",
            "leave_reason": leave_row.leave_reason,
            "created_at": leave_row.created_at,
        }
    except IntegrityError:
        db.rollback()
        raise ValueError("Leave is already marked for this account on this date.")
    except Exception:
        db.rollback()
        raise


def remove_chit_leave(
    db: Session,
    account_id: UUID,
    collection_date: date,
    modified_by: UUID,
) -> dict:
    try:
        account = db.get(ChitAccount, account_id)
        if account is None:
            raise ValueError("Chit account not found.")

        group = db.scalar(
            select(ChitGroup)
            .where(ChitGroup.id == account.chit_group_id)
            .with_for_update()
        )
        if group is None:
            raise ValueError("Chit group not found.")
        if group.status != "ACTIVE":
            raise ValueError("Cannot remove leave for a non-ACTIVE chit group.")

        period = db.scalar(
            select(ChitPeriod)
            .where(
                ChitPeriod.chit_group_id == group.id,
                ChitPeriod.status == "ACTIVE",
            )
            .with_for_update()
        )
        if period is None:
            raise ValueError("No active payment period exists for this chit group.")

        if not (period.start_date <= collection_date <= period.end_date):
            raise ValueError(
                "Leave cannot be removed outside the active payment period."
            )

        leave_row = db.scalar(
            select(ChitDailyStatus)
            .where(
                ChitDailyStatus.chit_account_id == account.id,
                ChitDailyStatus.chit_period_id == period.id,
                ChitDailyStatus.collection_date == collection_date,
                ChitDailyStatus.status == "LEAVE",
            )
            .with_for_update()
        )
        if leave_row is None:
            raise ValueError("Leave record not found for this account and date.")

        add_audit_log(
            db,
            record_type="CHIT_DAILY_STATUS",
            record_id=leave_row.id,
            action="REMOVE_LEAVE",
            modified_by=modified_by,
            old_values={
                "chit_group_id": str(group.id),
                "chit_account_id": str(account.id),
                "chit_period_id": str(period.id),
                "collection_date": str(collection_date),
                "status": "LEAVE",
                "leave_reason": leave_row.leave_reason,
            },
        )
        db.delete(leave_row)
        db.commit()
        return {
            "deleted": True,
            "chit_account_id": account.id,
            "period_number": period.period_number,
            "collection_date": collection_date,
        }
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Stage 4B — Daily Attendance, Period Attendance & Period Summary
# --------------------------------------------------


def get_daily_chit_attendance(
    db: Session,
    group_id: UUID,
    attendance_date: date,
) -> dict:
    group = db.get(ChitGroup, group_id)
    if group is None:
        raise ValueError("Chit group not found.")

    period = db.scalar(
        select(ChitPeriod).where(
            ChitPeriod.chit_group_id == group_id,
            ChitPeriod.start_date <= attendance_date,
            ChitPeriod.end_date >= attendance_date,
        )
    )

    account_rows = db.execute(
        select(ChitAccount, Customer)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .where(ChitAccount.chit_group_id == group_id)
        .order_by(Customer.full_name.asc())
    ).all()

    pay_map: dict[UUID, tuple[Decimal, Decimal, Decimal, int]] = {}
    leave_map: dict[UUID, str | None] = {}

    if period is not None:
        pay_rows = db.execute(
            select(
                ChitCollection.chit_account_id.label("chit_account_id"),
                func.coalesce(func.sum(ChitCollection.amount), 0).label("total_paid"),
                func.coalesce(
                    func.sum(
                        case(
                            (ChitCollection.payment_method == "CASH", ChitCollection.amount),
                            else_=0,
                        )
                    ),
                    0,
                ).label("cash_amount"),
                func.coalesce(
                    func.sum(
                        case(
                            (ChitCollection.payment_method == "UPI", ChitCollection.amount),
                            else_=0,
                        )
                    ),
                    0,
                ).label("upi_amount"),
                func.count(ChitCollection.id).label("transaction_count"),
            )
            .where(
                ChitCollection.chit_group_id == group_id,
                ChitCollection.chit_period_id == period.id,
                ChitCollection.collection_date == attendance_date,
            )
            .group_by(ChitCollection.chit_account_id)
        ).all()
        for r in pay_rows:
            pay_map[r.chit_account_id] = (
                _to_decimal(r.total_paid),
                _to_decimal(r.cash_amount),
                _to_decimal(r.upi_amount),
                int(r.transaction_count),
            )

        leave_rows = db.scalars(
            select(ChitDailyStatus).where(
                ChitDailyStatus.chit_group_id == group_id,
                ChitDailyStatus.chit_period_id == period.id,
                ChitDailyStatus.collection_date == attendance_date,
                ChitDailyStatus.status == "LEAVE",
            )
        ).all()
        for lv in leave_rows:
            leave_map[lv.chit_account_id] = lv.leave_reason

    items: list[dict] = []
    grand_total = ZERO
    grand_cash = ZERO
    grand_upi = ZERO
    grand_count = 0

    for acc, cust in account_rows:
        paid_tuple = pay_map.get(acc.id)
        has_leave = acc.id in leave_map
        if paid_tuple is not None:
            total_paid, cash_amt, upi_amt, tx_count = paid_tuple
            status = "PAID"
            has_conflict = has_leave
            leave_reason = leave_map.get(acc.id) if has_leave else None
            grand_total += total_paid
            grand_cash += cash_amt
            grand_upi += upi_amt
            grand_count += tx_count
        elif has_leave:
            total_paid = ZERO
            cash_amt = ZERO
            upi_amt = ZERO
            tx_count = 0
            status = "LEAVE"
            has_conflict = False
            leave_reason = leave_map.get(acc.id)
        else:
            total_paid = ZERO
            cash_amt = ZERO
            upi_amt = ZERO
            tx_count = 0
            status = "NO_PAYMENT"
            has_conflict = False
            leave_reason = None

        items.append(
            {
                "chit_account_id": acc.id,
                "customer_id": cust.id,
                "customer_name": cust.full_name,
                "group_code": group.group_code,
                "display_name": f"{cust.full_name} #{group.group_code}",
                "status": status,
                "total_paid": total_paid,
                "cash_amount": cash_amt,
                "upi_amount": upi_amt,
                "transaction_count": tx_count,
                "leave_reason": leave_reason,
                "has_conflict": has_conflict,
            }
        )

    return {
        "chit_group_id": group.id,
        "group_code": group.group_code,
        "group_name": group.group_name,
        "period_number": period.period_number if period else None,
        "date": attendance_date,
        "total_collected": grand_total,
        "cash_total": grand_cash,
        "upi_total": grand_upi,
        "transaction_count": grand_count,
        "items": items,
    }


def get_period_chit_attendance(
    db: Session,
    group_id: UUID,
    period_number: int,
) -> dict:
    group = db.get(ChitGroup, group_id)
    if group is None:
        raise ValueError("Chit group not found.")

    period = db.scalar(
        select(ChitPeriod).where(
            ChitPeriod.chit_group_id == group_id,
            ChitPeriod.period_number == period_number,
        )
    )
    if period is None:
        raise ValueError("Chit period not found for this group.")

    # Generate exact dates from persisted ChitPeriod boundaries
    dates: list[date] = []
    cur = period.start_date
    while cur <= period.end_date:
        dates.append(cur)
        cur += timedelta(days=1)

    account_rows = db.execute(
        select(ChitAccount, Customer)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .where(ChitAccount.chit_group_id == group_id)
        .order_by(Customer.full_name.asc())
    ).all()

    pay_rows = db.execute(
        select(
            ChitCollection.chit_account_id.label("chit_account_id"),
            ChitCollection.collection_date.label("collection_date"),
            func.coalesce(func.sum(ChitCollection.amount), 0).label("total_paid"),
            func.coalesce(
                func.sum(
                    case(
                        (ChitCollection.payment_method == "CASH", ChitCollection.amount),
                        else_=0,
                    )
                ),
                0,
            ).label("cash_amount"),
            func.coalesce(
                func.sum(
                    case(
                        (ChitCollection.payment_method == "UPI", ChitCollection.amount),
                        else_=0,
                    )
                ),
                0,
            ).label("upi_amount"),
            func.count(ChitCollection.id).label("transaction_count"),
        )
        .where(
            ChitCollection.chit_group_id == group_id,
            ChitCollection.chit_period_id == period.id,
        )
        .group_by(ChitCollection.chit_account_id, ChitCollection.collection_date)
    ).all()

    pay_map: dict[tuple[UUID, date], tuple[Decimal, Decimal, Decimal, int]] = {}
    for r in pay_rows:
        pay_map[(r.chit_account_id, r.collection_date)] = (
            _to_decimal(r.total_paid),
            _to_decimal(r.cash_amount),
            _to_decimal(r.upi_amount),
            int(r.transaction_count),
        )

    leave_rows = db.scalars(
        select(ChitDailyStatus).where(
            ChitDailyStatus.chit_group_id == group_id,
            ChitDailyStatus.chit_period_id == period.id,
            ChitDailyStatus.status == "LEAVE",
        )
    ).all()
    leave_map: dict[tuple[UUID, date], str | None] = {
        (lv.chit_account_id, lv.collection_date): lv.leave_reason
        for lv in leave_rows
    }

    items: list[dict] = []
    grand_total = ZERO
    grand_cash = ZERO
    grand_upi = ZERO
    grand_count = 0

    for acc, cust in account_rows:
        acc_total = ZERO
        acc_cash = ZERO
        acc_upi = ZERO
        acc_count = 0
        cells: list[dict] = []
        for d in dates:
            paid_tuple = pay_map.get((acc.id, d))
            has_leave = (acc.id, d) in leave_map
            if paid_tuple is not None:
                tp, ca, ua, tc = paid_tuple
                acc_total += tp
                acc_cash += ca
                acc_upi += ua
                acc_count += tc
                cells.append(
                    {
                        "date": d,
                        "status": "PAID",
                        "total_paid": tp,
                        "cash_amount": ca,
                        "upi_amount": ua,
                        "transaction_count": tc,
                        "leave_reason": leave_map.get((acc.id, d)) if has_leave else None,
                        "has_conflict": has_leave,
                    }
                )
            elif has_leave:
                cells.append(
                    {
                        "date": d,
                        "status": "LEAVE",
                        "total_paid": ZERO,
                        "cash_amount": ZERO,
                        "upi_amount": ZERO,
                        "transaction_count": 0,
                        "leave_reason": leave_map.get((acc.id, d)),
                        "has_conflict": False,
                    }
                )
            else:
                cells.append(
                    {
                        "date": d,
                        "status": "NO_PAYMENT",
                        "total_paid": ZERO,
                        "cash_amount": ZERO,
                        "upi_amount": ZERO,
                        "transaction_count": 0,
                        "leave_reason": None,
                        "has_conflict": False,
                    }
                )

        grand_total += acc_total
        grand_cash += acc_cash
        grand_upi += acc_upi
        grand_count += acc_count

        items.append(
            {
                "chit_account_id": acc.id,
                "customer_id": cust.id,
                "customer_name": cust.full_name,
                "group_code": group.group_code,
                "display_name": f"{cust.full_name} #{group.group_code}",
                "period_total": acc_total,
                "cash_total": acc_cash,
                "upi_total": acc_upi,
                "transaction_count": acc_count,
                "days": cells,
            }
        )

    return {
        "chit_group_id": group.id,
        "group_code": group.group_code,
        "group_name": group.group_name,
        "period_number": period.period_number,
        "start_date": period.start_date,
        "end_date": period.end_date,
        "period_status": period.status,
        "dates": dates,
        "total_collected": grand_total,
        "cash_total": grand_cash,
        "upi_total": grand_upi,
        "transaction_count": grand_count,
        "items": items,
    }


def get_period_payment_summary(
    db: Session,
    group_id: UUID,
    period_number: int,
) -> dict:
    group = db.get(ChitGroup, group_id)
    if group is None:
        raise ValueError("Chit group not found.")

    period = db.scalar(
        select(ChitPeriod).where(
            ChitPeriod.chit_group_id == group_id,
            ChitPeriod.period_number == period_number,
        )
    )
    if period is None:
        raise ValueError("Chit period not found for this group.")

    account_rows = db.execute(
        select(ChitAccount, Customer)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .where(ChitAccount.chit_group_id == group_id)
        .order_by(Customer.full_name.asc())
    ).all()

    agg_rows = db.execute(
        select(
            ChitCollection.chit_account_id.label("chit_account_id"),
            func.coalesce(func.sum(ChitCollection.amount), 0).label("total_collected"),
            func.coalesce(
                func.sum(
                    case(
                        (ChitCollection.payment_method == "CASH", ChitCollection.amount),
                        else_=0,
                    )
                ),
                0,
            ).label("cash_total"),
            func.coalesce(
                func.sum(
                    case(
                        (ChitCollection.payment_method == "UPI", ChitCollection.amount),
                        else_=0,
                    )
                ),
                0,
            ).label("upi_total"),
            func.count(ChitCollection.id).label("transaction_count"),
        )
        .where(
            ChitCollection.chit_group_id == group_id,
            ChitCollection.chit_period_id == period.id,
        )
        .group_by(ChitCollection.chit_account_id)
    ).all()

    agg_map = {
        r.chit_account_id: (
            _to_decimal(r.total_collected),
            _to_decimal(r.cash_total),
            _to_decimal(r.upi_total),
            int(r.transaction_count),
        )
        for r in agg_rows
    }

    grand_total = ZERO
    grand_cash = ZERO
    grand_upi = ZERO
    grand_count = 0
    paying_count = 0
    accounts: list[dict] = []

    for acc, cust in account_rows:
        tot, ca, ua, tc = agg_map.get(acc.id, (ZERO, ZERO, ZERO, 0))
        if tc > 0:
            paying_count += 1
        grand_total += tot
        grand_cash += ca
        grand_upi += ua
        grand_count += tc
        accounts.append(
            {
                "chit_account_id": acc.id,
                "customer_id": cust.id,
                "customer_name": cust.full_name,
                "group_code": group.group_code,
                "display_name": f"{cust.full_name} #{group.group_code}",
                "total_collected": tot,
                "cash_total": ca,
                "upi_total": ua,
                "transaction_count": tc,
            }
        )

    return {
        "chit_group_id": group.id,
        "group_code": group.group_code,
        "group_name": group.group_name,
        "period_number": period.period_number,
        "start_date": period.start_date,
        "end_date": period.end_date,
        "period_status": period.status,
        "total_collected": grand_total,
        "cash_total": grand_cash,
        "upi_total": grand_upi,
        "transaction_count": grand_count,
        "paying_account_count": paying_count,
        "accounts": accounts,
    }
