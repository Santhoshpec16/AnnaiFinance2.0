import uuid
from datetime import datetime

from sqlalchemy import (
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


class CollectionTransactionLeaveConversion(Base):
    __tablename__ = "collection_transaction_leave_conversions"

    __table_args__ = (
        UniqueConstraint(
            "original_transaction_id",
            name="uq_collection_leave_conv_original",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    original_transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "collection_transactions.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    daily_account_status_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "daily_account_statuses.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    leave_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    corrected_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=False,
    )

    corrected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    original_transaction = relationship(
        "CollectionTransaction",
        foreign_keys=[original_transaction_id],
    )

    daily_account_status = relationship(
        "DailyAccountStatus",
        foreign_keys=[daily_account_status_id],
    )

    corrected_by_owner = relationship(
        "Owner",
        foreign_keys=[corrected_by],
    )
