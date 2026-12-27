"""add annual loan reference numbers

Revision ID: 07bf4dadd51f
Revises: 856c3a397e7c
Create Date: 2026-12-24 22:38:07.064250

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "07bf4dadd51f"
down_revision: Union[str, Sequence[str], None] = "856c3a397e7c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        "loan_reference_counters",
        sa.Column("reference_year", sa.Integer(), nullable=False),
        sa.Column("last_number", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint(
            "last_number >= 0",
            name="ck_loan_reference_counters_non_negative",
        ),
        sa.PrimaryKeyConstraint("reference_year"),
    )

    op.add_column(
        "loan_cycles",
        sa.Column("reference_year", sa.Integer(), nullable=True),
    )

    op.add_column(
        "loan_cycles",
        sa.Column("reference_number", sa.Integer(), nullable=True),
    )

    op.create_check_constraint(
        "ck_loan_cycles_reference_pair",
        "loan_cycles",
        "(reference_year IS NULL) = (reference_number IS NULL)",
    )

    op.create_check_constraint(
        "ck_loan_cycles_reference_number_positive",
        "loan_cycles",
        "reference_number IS NULL OR reference_number > 0",
    )

    op.create_unique_constraint(
        "uq_loan_cycles_reference_year_number",
        "loan_cycles",
        ["reference_year", "reference_number"],
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        "uq_loan_cycles_reference_year_number",
        "loan_cycles",
        type_="unique",
    )

    op.drop_constraint(
        "ck_loan_cycles_reference_number_positive",
        "loan_cycles",
        type_="check",
    )

    op.drop_constraint(
        "ck_loan_cycles_reference_pair",
        "loan_cycles",
        type_="check",
    )

    op.drop_column("loan_cycles", "reference_number")
    op.drop_column("loan_cycles", "reference_year")

    op.drop_table("loan_reference_counters")