import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class CustomerSubmissionIdempotency(Base):
    __tablename__ = "customer_submission_idempotency"

    __table_args__ = (
        CheckConstraint(
            "submission_type IN ('PAYMENT_ONLY', 'LEAVE_ONLY', 'COMBINED')",
            name="ck_customer_submission_idempotency_type",
        ),
        CheckConstraint(
            "(submission_type = 'LEAVE_ONLY' AND batch_id IS NULL) OR "
            "(submission_type IN ('PAYMENT_ONLY', 'COMBINED') AND batch_id IS NOT NULL)",
            name="ck_customer_submission_idempotency_batch_consistency",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    idempotency_key: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        unique=True,
        nullable=False,
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    canonical_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    submission_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("collection_batches.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    response_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    customer = relationship("Customer")
    batch = relationship("CollectionBatch")
