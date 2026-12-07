import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class FinalSettlement(Base):
    __tablename__ = "final_settlements"

    __table_args__ = (
        UniqueConstraint(
            "loan_cycle_id",
            name="uq_final_settlements_loan_cycle"
        ),
        CheckConstraint(
            "amount > 0",
            name="ck_final_settlements_positive_amount"
        ),
        CheckConstraint(
            "payment_method IS NULL OR "
            "payment_method IN ('CASH', 'UPI')",
            name="ck_final_settlements_payment_method"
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

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    payment_method: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    settlement_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    settled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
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
    created_by_owner = relationship("Owner")