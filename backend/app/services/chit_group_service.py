import calendar
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.chit_account import ChitAccount
from app.models.chit_auction import ChitAuction
from app.models.chit_collection import ChitCollection
from app.models.chit_daily_status import ChitDailyStatus
from app.models.chit_group import ChitGroup
from app.models.chit_period import ChitPeriod
from app.models.customer import Customer
from app.schemas.chit_group import (
    ChitAccountNotesUpdate,
    ChitAuctionComplete,
    ChitAuctionReschedule,
    ChitGroupCreate,
    ChitGroupUpdate,
    ChitParticipantAdd,
)
from app.services.audit_service import add_audit_log


def add_months_clamped(anchor: date, months: int) -> date:
    """
    Add `months` calendar months to `anchor`, clamping day to the last valid
    day of the target month (e.g. Jan 31 + 1 month -> Feb 28/29).
    """
    total_months = (anchor.year * 12 + (anchor.month - 1)) + months
    target_year = total_months // 12
    target_month = (total_months % 12) + 1
    last_day = calendar.monthrange(target_year, target_month)[1]
    return date(target_year, target_month, min(anchor.day, last_day))


def _format_participant(
    account: ChitAccount,
    customer: Customer,
    group_code: str,
    group_name: str,
) -> dict:
    return {
        "id": account.id,
        "customer_id": customer.id,
        "customer_name": customer.full_name,
        "mobile_number": customer.mobile_number,
        "chit_group_id": account.chit_group_id,
        "group_code": group_code,
        "group_name": group_name,
        "display_name": f"{customer.full_name} #{group_code}",
        "status": account.status,
        "notes": account.notes,
        "created_at": account.created_at,
    }


def _format_account_detail(
    account: ChitAccount,
    customer: Customer,
    group: ChitGroup,
) -> dict:
    return {
        **_format_participant(account, customer, group.group_code, group.group_name),
        "updated_at": account.updated_at,
    }


def _effective_auction_date(auction: ChitAuction) -> date:
    return auction.actual_auction_date or auction.scheduled_auction_date


def _lock_group(db: Session, group_id: UUID) -> ChitGroup:
    group = db.scalar(
        select(ChitGroup).where(ChitGroup.id == group_id).with_for_update()
    )
    if group is None:
        raise ValueError("Chit group not found.")
    return group


# --------------------------------------------------
# Group CRUD & Lifecycle
# --------------------------------------------------


def create_chit_group(
    db: Session,
    data: ChitGroupCreate,
    created_by: UUID,
) -> dict:
    try:
        existing_code = db.scalar(
            select(ChitGroup.id).where(ChitGroup.group_code == data.group_code)
        )
        if existing_code is not None:
            raise ValueError(f"Group code '{data.group_code}' already exists.")

        group = ChitGroup(
            group_code=data.group_code,
            group_name=data.group_name,
            first_auction_date=data.first_auction_date,
            duration_months=data.duration_months,
            status="DRAFT",
            created_by=created_by,
        )
        db.add(group)
        db.flush()

        # Cycle 0 = initial boundary auction; Cycles 1..duration_months = monthly auctions
        auctions: list[ChitAuction] = []
        for cycle_num in range(0, data.duration_months + 1):
            auction = ChitAuction(
                chit_group_id=group.id,
                cycle_number=cycle_num,
                scheduled_auction_date=add_months_clamped(
                    data.first_auction_date,
                    cycle_num,
                ),
                actual_auction_date=None,
                status="SCHEDULED",
            )
            db.add(auction)
            auctions.append(auction)
        db.flush()

        add_audit_log(
            db,
            record_type="CHIT_GROUP",
            record_id=group.id,
            action="CREATE",
            modified_by=created_by,
            new_values={
                "group_code": group.group_code,
                "group_name": group.group_name,
                "first_auction_date": str(group.first_auction_date),
                "duration_months": group.duration_months,
                "status": "DRAFT",
            },
        )

        db.commit()
        return get_chit_group_detail(db, group.id)
    except Exception:
        db.rollback()
        raise


def list_chit_groups(
    db: Session,
    status_filter: str | None = None,
) -> list[dict]:
    normalized = (status_filter or "").strip().upper() or None
    if normalized and normalized not in ("DRAFT", "ACTIVE", "COMPLETED"):
        raise ValueError("Invalid group status filter.")

    counts_subq = (
        select(
            ChitAccount.chit_group_id.label("group_id"),
            func.count(ChitAccount.id).label("participant_count"),
        )
        .group_by(ChitAccount.chit_group_id)
        .subquery()
    )

    stmt = (
        select(
            ChitGroup,
            func.coalesce(counts_subq.c.participant_count, 0).label(
                "participant_count"
            ),
        )
        .outerjoin(counts_subq, counts_subq.c.group_id == ChitGroup.id)
        .order_by(ChitGroup.created_at.desc())
    )
    if normalized:
        stmt = stmt.where(ChitGroup.status == normalized)

    rows = db.execute(stmt).all()
    return [
        {
            "id": group.id,
            "group_code": group.group_code,
            "group_name": group.group_name,
            "first_auction_date": group.first_auction_date,
            "duration_months": group.duration_months,
            "status": group.status,
            "participant_count": int(count or 0),
            "created_by": group.created_by,
            "created_at": group.created_at,
            "updated_at": group.updated_at,
        }
        for group, count in rows
    ]


def get_chit_group_detail(db: Session, group_id: UUID) -> dict:
    group = db.get(ChitGroup, group_id)
    if group is None:
        raise ValueError("Chit group not found.")

    participant_rows = db.execute(
        select(ChitAccount, Customer)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .where(ChitAccount.chit_group_id == group.id)
        .order_by(Customer.full_name.asc())
    ).all()

    auctions = list(
        db.scalars(
            select(ChitAuction)
            .where(ChitAuction.chit_group_id == group.id)
            .order_by(ChitAuction.cycle_number.asc())
        ).all()
    )

    periods = list(
        db.scalars(
            select(ChitPeriod)
            .where(ChitPeriod.chit_group_id == group.id)
            .order_by(ChitPeriod.period_number.asc())
        ).all()
    )

    return {
        "id": group.id,
        "group_code": group.group_code,
        "group_name": group.group_name,
        "first_auction_date": group.first_auction_date,
        "duration_months": group.duration_months,
        "status": group.status,
        "created_by": group.created_by,
        "created_at": group.created_at,
        "updated_at": group.updated_at,
        "participants": [
            _format_participant(acc, cust, group.group_code, group.group_name)
            for acc, cust in participant_rows
        ],
        "auctions": auctions,
        "periods": periods,
    }


def update_chit_group(
    db: Session,
    group_id: UUID,
    data: ChitGroupUpdate,
    modified_by: UUID,
) -> dict:
    try:
        group = _lock_group(db, group_id)
        if group.status != "DRAFT":
            raise ValueError("Only DRAFT groups can be edited.")

        updates = data.model_dump(exclude_unset=True)
        if "group_code" in updates and updates["group_code"] != group.group_code:
            existing = db.scalar(
                select(ChitGroup.id).where(
                    ChitGroup.group_code == updates["group_code"]
                )
            )
            if existing is not None:
                raise ValueError(
                    f"Group code '{updates['group_code']}' already exists."
                )

        old_values = {}
        new_values = {}
        for field, new_val in updates.items():
            old_val = getattr(group, field)
            if old_val != new_val:
                old_values[field] = old_val
                new_values[field] = new_val
                setattr(group, field, new_val)

        if new_values:
            add_audit_log(
                db,
                record_type="CHIT_GROUP",
                record_id=group.id,
                action="UPDATE",
                modified_by=modified_by,
                old_values=old_values,
                new_values=new_values,
            )
            db.commit()
        else:
            db.rollback()

        return get_chit_group_detail(db, group.id)
    except Exception:
        db.rollback()
        raise


def activate_chit_group(
    db: Session,
    group_id: UUID,
    modified_by: UUID,
) -> dict:
    try:
        group = _lock_group(db, group_id)
        if group.status != "DRAFT":
            raise ValueError("Only DRAFT groups can be activated.")

        auctions = list(
            db.scalars(
                select(ChitAuction)
                .where(ChitAuction.chit_group_id == group.id)
                .order_by(ChitAuction.cycle_number.asc())
                .with_for_update()
            ).all()
        )
        auction_by_cycle = {a.cycle_number: a for a in auctions}
        initial_auction = auction_by_cycle.get(0)
        first_payment_auction = auction_by_cycle.get(1)
        if initial_auction is None or first_payment_auction is None:
            raise ValueError("Group auction schedule is incomplete.")

        # Complete initial boundary auction (cycle 0) and open Period 1
        initial_auction.actual_auction_date = (
            initial_auction.actual_auction_date
            or initial_auction.scheduled_auction_date
        )
        initial_auction.status = "COMPLETED"

        period_start = initial_auction.actual_auction_date + timedelta(days=1)
        period_end = first_payment_auction.scheduled_auction_date
        if period_end < period_start:
            raise ValueError(
                "Auction 1 date must be after the initial auction date."
            )

        period_1 = ChitPeriod(
            chit_group_id=group.id,
            period_number=1,
            start_date=period_start,
            end_date=period_end,
            status="ACTIVE",
        )
        db.add(period_1)
        group.status = "ACTIVE"
        db.flush()

        add_audit_log(
            db,
            record_type="CHIT_GROUP",
            record_id=group.id,
            action="ACTIVATE",
            modified_by=modified_by,
            old_values={"status": "DRAFT"},
            new_values={
                "status": "ACTIVE",
                "period_1_start": str(period_start),
                "period_1_end": str(period_end),
            },
        )
        db.commit()
        return get_chit_group_detail(db, group.id)
    except Exception:
        db.rollback()
        raise


def complete_chit_group(
    db: Session,
    group_id: UUID,
    modified_by: UUID,
) -> dict:
    try:
        group = _lock_group(db, group_id)
        if group.status != "ACTIVE":
            raise ValueError("Only ACTIVE groups can be completed.")

        incomplete_auction = db.scalar(
            select(ChitAuction.id).where(
                ChitAuction.chit_group_id == group.id,
                ChitAuction.status != "COMPLETED",
            )
        )
        if incomplete_auction is not None:
            raise ValueError(
                "Cannot complete group while scheduled auctions remain."
            )

        active_period = db.scalar(
            select(ChitPeriod.id).where(
                ChitPeriod.chit_group_id == group.id,
                ChitPeriod.status == "ACTIVE",
            )
        )
        if active_period is not None:
            raise ValueError(
                "Cannot complete group while an active payment period remains."
            )

        group.status = "COMPLETED"
        add_audit_log(
            db,
            record_type="CHIT_GROUP",
            record_id=group.id,
            action="COMPLETE",
            modified_by=modified_by,
            old_values={"status": "ACTIVE"},
            new_values={"status": "COMPLETED"},
        )
        db.commit()
        return get_chit_group_detail(db, group.id)
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Membership (Locked once ACTIVE or COMPLETED)
# --------------------------------------------------


def list_group_participants(db: Session, group_id: UUID) -> list[dict]:
    group = db.get(ChitGroup, group_id)
    if group is None:
        raise ValueError("Chit group not found.")

    rows = db.execute(
        select(ChitAccount, Customer)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .where(ChitAccount.chit_group_id == group.id)
        .order_by(Customer.full_name.asc())
    ).all()
    return [
        _format_participant(acc, cust, group.group_code, group.group_name)
        for acc, cust in rows
    ]


def add_participant_to_group(
    db: Session,
    group_id: UUID,
    data: ChitParticipantAdd,
    created_by: UUID,
) -> dict:
    try:
        group = _lock_group(db, group_id)
        if group.status != "DRAFT":
            raise ValueError(
                "Participants cannot be added after a group is activated."
            )

        customer = db.get(Customer, data.customer_id)
        if customer is None:
            raise ValueError("Customer not found.")
        if customer.status != "ACTIVE":
            raise ValueError("Only ACTIVE customers can join a chit group.")

        existing = db.scalar(
            select(ChitAccount.id).where(
                ChitAccount.chit_group_id == group.id,
                ChitAccount.customer_id == customer.id,
            )
        )
        if existing is not None:
            raise ValueError("Customer is already a member of this group.")

        account = ChitAccount(
            customer_id=customer.id,
            chit_group_id=group.id,
            status="ACTIVE",
            notes=data.notes.strip() if data.notes else None,
            created_by=created_by,
        )
        db.add(account)
        db.flush()

        add_audit_log(
            db,
            record_type="CHIT_ACCOUNT",
            record_id=account.id,
            action="ADD_PARTICIPANT",
            modified_by=created_by,
            new_values={
                "chit_group_id": str(group.id),
                "group_code": group.group_code,
                "customer_id": str(customer.id),
            },
        )
        db.commit()
        return _format_participant(account, customer, group.group_code, group.group_name)
    except Exception:
        db.rollback()
        raise


def remove_participant_from_group(
    db: Session,
    group_id: UUID,
    customer_id: UUID,
    modified_by: UUID,
) -> None:
    try:
        group = _lock_group(db, group_id)
        if group.status != "DRAFT":
            raise ValueError(
                "Participants cannot be removed after a group is activated."
            )

        account = db.scalar(
            select(ChitAccount)
            .where(
                ChitAccount.chit_group_id == group.id,
                ChitAccount.customer_id == customer_id,
            )
            .with_for_update()
        )
        if account is None:
            raise ValueError("Participant not found in this group.")

        has_collection = db.scalar(
            select(ChitCollection.id).where(
                ChitCollection.chit_account_id == account.id
            )
        )
        has_status = db.scalar(
            select(ChitDailyStatus.id).where(
                ChitDailyStatus.chit_account_id == account.id
            )
        )
        if has_collection is not None or has_status is not None:
            raise ValueError(
                "Cannot remove participant because historical chit records exist for this account."
            )

        add_audit_log(
            db,
            record_type="CHIT_ACCOUNT",
            record_id=account.id,
            action="REMOVE_PARTICIPANT",
            modified_by=modified_by,
            old_values={
                "chit_group_id": str(group.id),
                "customer_id": str(customer_id),
            },
        )
        db.delete(account)
        db.commit()
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Chit Account Details & Notes
# --------------------------------------------------


def get_chit_account_detail(db: Session, account_id: UUID) -> dict:
    row = db.execute(
        select(ChitAccount, Customer, ChitGroup)
        .join(Customer, Customer.id == ChitAccount.customer_id)
        .join(ChitGroup, ChitGroup.id == ChitAccount.chit_group_id)
        .where(ChitAccount.id == account_id)
    ).first()
    if row is None:
        raise ValueError("Chit account not found.")

    account, customer, group = row
    return _format_account_detail(account, customer, group)


def update_chit_account_notes(
    db: Session,
    account_id: UUID,
    data: ChitAccountNotesUpdate,
    modified_by: UUID,
) -> dict:
    try:
        account = db.scalar(
            select(ChitAccount)
            .where(ChitAccount.id == account_id)
            .with_for_update()
        )
        if account is None:
            raise ValueError("Chit account not found.")

        old_notes = account.notes
        new_notes = data.notes
        if old_notes != new_notes:
            account.notes = new_notes
            add_audit_log(
                db,
                record_type="CHIT_ACCOUNT",
                record_id=account.id,
                action="UPDATE_NOTES",
                modified_by=modified_by,
                old_values={"notes": old_notes},
                new_values={"notes": new_notes},
            )
            db.commit()
        else:
            db.rollback()

        return get_chit_account_detail(db, account.id)
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Auction Schedule Management
# --------------------------------------------------


def reschedule_chit_auction(
    db: Session,
    group_id: UUID,
    cycle_number: int,
    data: ChitAuctionReschedule,
    modified_by: UUID,
) -> ChitAuction:
    try:
        group = _lock_group(db, group_id)
        if group.status == "COMPLETED":
            raise ValueError("Cannot reschedule auctions for a COMPLETED group.")

        auctions = list(
            db.scalars(
                select(ChitAuction)
                .where(ChitAuction.chit_group_id == group.id)
                .order_by(ChitAuction.cycle_number.asc())
                .with_for_update()
            ).all()
        )
        by_cycle = {a.cycle_number: a for a in auctions}
        target = by_cycle.get(cycle_number)
        if target is None:
            raise ValueError("Auction not found.")
        if target.status == "COMPLETED":
            raise ValueError("Completed auctions cannot be rescheduled.")

        new_date = data.scheduled_auction_date
        prev_auction = by_cycle.get(cycle_number - 1)
        next_auction = by_cycle.get(cycle_number + 1)

        if prev_auction is not None:
            prev_date = _effective_auction_date(prev_auction)
            if new_date <= prev_date:
                raise ValueError(
                    "Auction date must be strictly after the previous auction date."
                )
        if next_auction is not None:
            next_date = _effective_auction_date(next_auction)
            if new_date >= next_date:
                raise ValueError(
                    "Auction date must be strictly before the next auction date."
                )

        old_date = target.scheduled_auction_date
        target.scheduled_auction_date = new_date

        if cycle_number == 0 and group.status == "DRAFT":
            group.first_auction_date = new_date

        # If this auction ends the currently ACTIVE period, update its end_date
        if cycle_number >= 1:
            active_period = db.scalar(
                select(ChitPeriod)
                .where(
                    ChitPeriod.chit_group_id == group.id,
                    ChitPeriod.period_number == cycle_number,
                    ChitPeriod.status == "ACTIVE",
                )
                .with_for_update()
            )
            if active_period is not None:
                if new_date < active_period.start_date:
                    raise ValueError(
                        "Auction date cannot precede the active period start date."
                    )
                active_period.end_date = new_date

        add_audit_log(
            db,
            record_type="CHIT_AUCTION",
            record_id=target.id,
            action="RESCHEDULE",
            modified_by=modified_by,
            old_values={"scheduled_auction_date": str(old_date)},
            new_values={"scheduled_auction_date": str(new_date)},
        )
        db.commit()
        return target
    except Exception:
        db.rollback()
        raise


def complete_chit_auction(
    db: Session,
    group_id: UUID,
    cycle_number: int,
    data: ChitAuctionComplete,
    modified_by: UUID,
) -> ChitAuction:
    try:
        group = _lock_group(db, group_id)
        if group.status != "ACTIVE":
            raise ValueError("Auctions can only be completed for ACTIVE groups.")
        if cycle_number < 1:
            raise ValueError("Only payment-period auctions (cycle >= 1) can be completed here.")

        auctions = list(
            db.scalars(
                select(ChitAuction)
                .where(ChitAuction.chit_group_id == group.id)
                .order_by(ChitAuction.cycle_number.asc())
                .with_for_update()
            ).all()
        )
        by_cycle = {a.cycle_number: a for a in auctions}
        target = by_cycle.get(cycle_number)
        if target is None:
            raise ValueError("Auction not found.")
        if target.status == "COMPLETED":
            raise ValueError("This auction is already completed.")

        active_period = db.scalar(
            select(ChitPeriod)
            .where(
                ChitPeriod.chit_group_id == group.id,
                ChitPeriod.period_number == cycle_number,
                ChitPeriod.status == "ACTIVE",
            )
            .with_for_update()
        )
        if active_period is None:
            raise ValueError(
                "Only the auction for the currently active payment period can be completed."
            )

        actual_date = data.actual_auction_date
        if actual_date < active_period.start_date:
            raise ValueError(
                "Actual auction date cannot be earlier than the active period start date."
            )

        next_auction = by_cycle.get(cycle_number + 1)
        if next_auction is not None and actual_date >= next_auction.scheduled_auction_date:
            raise ValueError(
                "Actual auction date must be strictly before the next scheduled auction date."
            )

        target.actual_auction_date = actual_date
        target.status = "COMPLETED"

        # Close current period on actual_auction_date
        active_period.end_date = actual_date
        active_period.status = "CLOSED"
        db.flush()

        # Open next period starting the day after actual_auction_date
        if next_auction is not None:
            next_period = ChitPeriod(
                chit_group_id=group.id,
                period_number=cycle_number + 1,
                start_date=actual_date + timedelta(days=1),
                end_date=next_auction.scheduled_auction_date,
                status="ACTIVE",
            )
            db.add(next_period)
            db.flush()

        add_audit_log(
            db,
            record_type="CHIT_AUCTION",
            record_id=target.id,
            action="COMPLETE",
            modified_by=modified_by,
            new_values={
                "cycle_number": cycle_number,
                "actual_auction_date": str(actual_date),
                "status": "COMPLETED",
            },
        )
        db.commit()
        return target
    except Exception:
        db.rollback()
        raise
