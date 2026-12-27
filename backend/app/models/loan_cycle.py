import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class LoanCycle(Base):
    __tablename__ = "loan_cycles"

    __table_args__ = (

        Index(
            "uq_loan_cycles_one_active_per_account",
            "account_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'")
        ),

        UniqueConstraint(
            "account_id",
            "cycle_number",
            name="uq_loan_cycles_account_cycle"
        ),
        CheckConstraint(
            "cycle_number > 0",
            name="ck_loan_cycles_cycle_number"
        ),
        CheckConstraint(
            "principal_amount >= 10000",
            name="ck_loan_cycles_minimum_principal"
        ),
        CheckConstraint(
            "MOD(principal_amount, 1000) = 0",
            name="ck_loan_cycles_principal_multiple"
        ),
        CheckConstraint(
            "duration_days > 0",
            name="ck_loan_cycles_duration"
        ),
        CheckConstraint(
            "interest_rate BETWEEN 0 AND 100",
            name="ck_loan_cycles_interest_rate"
        ),
        CheckConstraint(
            "upfront_interest >= 0",
            name="ck_loan_cycles_upfront_interest"
        ),
        CheckConstraint(
            "net_handover_amount >= 0",
            name="ck_loan_cycles_net_handover"
        ),
        CheckConstraint(
            "daily_collection_amount > 0",
            name="ck_loan_cycles_daily_collection"
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_loan_cycles_status"
        ),
        CheckConstraint(
            "disbursement_method IS NULL OR "
            "disbursement_method IN ('CASH', 'UPI')",
            name="ck_loan_cycles_disbursement_method"
        ),
        UniqueConstraint(
            "id",
            "account_id",
            name="uq_loan_cycles_id_account"
        ),
        CheckConstraint(
            "MOD(principal_amount, duration_days) = 0",
            name="ck_loan_cycles_exact_daily_collection"
        ),
        CheckConstraint(
            "upfront_interest = principal_amount * interest_rate / 100",
            name="ck_loan_cycles_interest_calculation"
        ),
        CheckConstraint(
            "net_handover_amount = principal_amount - upfront_interest",
            name="ck_loan_cycles_handover_calculation"
        ),
        CheckConstraint(
            "daily_collection_amount = principal_amount / duration_days",
            name="ck_loan_cycles_daily_calculation"
        ),
        CheckConstraint(
            "(reference_year IS NULL) = (reference_number IS NULL)",
            name="ck_loan_cycles_reference_pair"
        ),
        CheckConstraint(
            "reference_number IS NULL OR reference_number > 0",
            name="ck_loan_cycles_reference_number_positive"
        ),
        UniqueConstraint(
            "reference_year",
            "reference_number",
            name="uq_loan_cycles_reference_year_number"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    cycle_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )
    reference_year: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    reference_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    principal_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    duration_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    interest_rate: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    upfront_interest: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    net_handover_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    disbursement_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    disbursement_method: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    daily_collection_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
        nullable=False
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

    account = relationship(
        "Account",
        back_populates="loan_cycles"
    )

    created_by_owner = relationship("Owner")