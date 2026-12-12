import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class Account(Base):
    __tablename__ = "accounts"

    __table_args__ = (

        # Only ACTIVE accounts must have unique
        # display numbers for the same customer.
        Index(
            "uq_accounts_active_customer_account_number",
            "customer_id",
            "account_number",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),

        # Preserve existing composite uniqueness.
        UniqueConstraint(
            "id",
            "customer_id",
            name="uq_accounts_id_customer"
        ),

        CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_accounts_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    account_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
        nullable=False
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    customer = relationship(
        "Customer",
        backref="accounts"
    )

    loan_cycles = relationship(
        "LoanCycle",
        back_populates="account"
    )