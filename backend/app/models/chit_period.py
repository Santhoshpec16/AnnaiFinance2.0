import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class ChitPeriod(Base):
    __tablename__ = "chit_periods"

    __table_args__ = (
        UniqueConstraint(
            "chit_group_id",
            "period_number",
            name="uq_chit_periods_group_number",
        ),
        UniqueConstraint(
            "id",
            "chit_group_id",
            name="uq_chit_periods_id_group",
        ),
        Index(
            "uq_chit_periods_one_active_per_group",
            "chit_group_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        CheckConstraint(
            "period_number > 0",
            name="ck_chit_periods_number_positive",
        ),
        CheckConstraint(
            "end_date >= start_date",
            name="ck_chit_periods_valid_date_range",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_chit_periods_status",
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

    period_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    start_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    end_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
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

    chit_group = relationship("ChitGroup", back_populates="periods")
    collections = relationship(
        "ChitCollection",
        back_populates="chit_period",
        overlaps="chit_account,collections,chit_group",
    )
    daily_statuses = relationship(
        "ChitDailyStatus",
        back_populates="chit_period",
        overlaps="chit_account,daily_statuses,chit_group",
    )
