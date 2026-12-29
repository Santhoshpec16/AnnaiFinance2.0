import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class ChitDailyStatus(Base):
    """
    Stores explicit LEAVE markers for Chit attendance.

    Payment attendance is derived directly from ChitCollection rows to avoid
    duplicating monetary data.
    """

    __tablename__ = "chit_daily_statuses"

    __table_args__ = (
        ForeignKeyConstraint(
            ["chit_account_id", "chit_group_id"],
            ["chit_accounts.id", "chit_accounts.chit_group_id"],
            name="fk_chit_daily_statuses_account_group",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["chit_period_id", "chit_group_id"],
            ["chit_periods.id", "chit_periods.chit_group_id"],
            name="fk_chit_daily_statuses_period_group",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "chit_account_id",
            "chit_period_id",
            "collection_date",
            name="uq_chit_daily_statuses_account_period_date",
        ),
        CheckConstraint(
            "status IN ('LEAVE')",
            name="ck_chit_daily_statuses_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    chit_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chit_groups.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    chit_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    chit_period_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    collection_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="LEAVE",
        server_default=text("'LEAVE'"),
    )

    leave_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    chit_group = relationship(
        "ChitGroup",
        overlaps="chit_account,chit_period,daily_statuses",
    )
    chit_account = relationship(
        "ChitAccount",
        back_populates="daily_statuses",
        overlaps="chit_period,daily_statuses,chit_group",
    )
    chit_period = relationship(
        "ChitPeriod",
        back_populates="daily_statuses",
        overlaps="chit_account,daily_statuses,chit_group",
    )
    created_by_owner = relationship("Owner")
