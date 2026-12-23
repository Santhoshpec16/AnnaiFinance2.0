import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class CollectionTransactionCorrection(Base):
    __tablename__ = "collection_transaction_corrections"

    __table_args__ = (
        UniqueConstraint(
            "original_transaction_id",
            name="uq_collection_correction_original"
        ),
        UniqueConstraint(
            "replacement_transaction_id",
            name="uq_collection_correction_replacement"
        ),
        CheckConstraint(
            "original_transaction_id != replacement_transaction_id",
            name="ck_collection_correction_distinct_transactions"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    original_transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "collection_transactions.id",
            ondelete="RESTRICT"
        ),
        nullable=False,
        index=True
    )

    replacement_transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "collection_transactions.id",
            ondelete="RESTRICT"
        ),
        nullable=False,
        index=True
    )

    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    corrected_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=False
    )

    corrected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    original_transaction = relationship(
        "CollectionTransaction",
        foreign_keys=[original_transaction_id]
    )

    replacement_transaction = relationship(
        "CollectionTransaction",
        foreign_keys=[replacement_transaction_id]
    )

    corrected_by_owner = relationship(
        "Owner",
        foreign_keys=[corrected_by]
    )