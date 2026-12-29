import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class ChitCollection(Base):
    __tablename__ = "chit_collections"

    __table_args__ = (
        ForeignKeyConstraint(
            ["chit_account_id", "chit_group_id"],
            ["chit_accounts.id", "chit_accounts.chit_group_id"],
            name="fk_chit_collections_account_group",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["chit_period_id", "chit_group_id"],
            ["chit_periods.id", "chit_periods.chit_group_id"],
            name="fk_chit_collections_period_group",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "amount > 0",
            name="ck_chit_collections_positive_amount",
        ),
        CheckConstraint(
            "payment_method IN ('CASH', 'UPI')",
            name="ck_chit_collections_payment_method",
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

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    payment_method: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    collection_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    idempotency_key: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        unique=True,
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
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

    chit_group = relationship(
        "ChitGroup",
        overlaps="chit_account,chit_period,collections",
    )
    chit_account = relationship(
        "ChitAccount",
        back_populates="collections",
        overlaps="chit_period,collections,chit_group",
    )
    chit_period = relationship(
        "ChitPeriod",
        back_populates="collections",
        overlaps="chit_account,collections,chit_group",
    )
    created_by_owner = relationship("Owner")
