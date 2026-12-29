import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class ChitAuction(Base):
    __tablename__ = "chit_auctions"

    __table_args__ = (
        UniqueConstraint(
            "chit_group_id",
            "cycle_number",
            name="uq_chit_auctions_group_cycle",
        ),
        CheckConstraint(
            "cycle_number >= 0",
            name="ck_chit_auctions_cycle_non_negative",
        ),
        CheckConstraint(
            "status IN ('SCHEDULED', 'COMPLETED')",
            name="ck_chit_auctions_status",
        ),
        CheckConstraint(
            "status = 'SCHEDULED' OR actual_auction_date IS NOT NULL",
            name="ck_chit_auctions_completed_has_actual_date",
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

    cycle_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    scheduled_auction_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    actual_auction_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="SCHEDULED",
        server_default=text("'SCHEDULED'"),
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

    chit_group = relationship("ChitGroup", back_populates="auctions")
