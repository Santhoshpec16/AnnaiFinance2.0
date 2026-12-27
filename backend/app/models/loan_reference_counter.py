from sqlalchemy import CheckConstraint, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class LoanReferenceCounter(Base):
    __tablename__ = "loan_reference_counters"

    __table_args__ = (
        CheckConstraint(
            "last_number >= 0",
            name="ck_loan_reference_counters_non_negative"
        ),
    )

    reference_year: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    last_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0"
    )