import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class Closure(Base):
    __tablename__ = "closures"

    __table_args__ = (
        UniqueConstraint(
            "loan_cycle_id",
            name="uq_closures_loan_cycle"
        ),
        CheckConstraint(
            "closure_type IN ('RENEWED', 'COMPLETELY_CLOSED')",
            name="ck_closures_type"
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
        nullable=False
    )

    closure_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    closure_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    closed_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    loan_cycle = relationship("LoanCycle")
    closed_by_owner = relationship("Owner")