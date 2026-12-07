import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class DailyAccountStatus(Base):
    __tablename__ = "daily_account_statuses"

    __table_args__ = (
            UniqueConstraint(
        "loan_cycle_id",
        "collection_date",
        name="uq_daily_status_cycle_date"
    ),
    CheckConstraint(
        "status IN ('COLLECTED', 'LEAVE')",
        name="ck_daily_status_status"
    ),
    CheckConstraint(
        "status = 'LEAVE' OR leave_reason IS NULL",
        name="ck_daily_status_leave_reason"
    ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    loan_cycle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("loan_cycles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    collection_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    leave_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=False
    )

    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    loan_cycle = relationship("LoanCycle")
    created_by_owner = relationship("Owner", foreign_keys=[created_by])
    updated_by_owner = relationship("Owner", foreign_keys=[updated_by])