"""enforce loan cycle interest rate maximum

Revision ID: cda74d7e714f
Revises: d02dee6d835a
Create Date: 2026-12-11 16:51:09.259971
"""

from typing import Sequence, Union

from alembic import op


revision: str = 'cda74d7e714f'
down_revision: Union[str, Sequence[str], None] = 'd02dee6d835a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove the existing constraint (interest_rate >= 0).
    op.drop_constraint(
        'ck_loan_cycles_interest_rate',
        'loan_cycles',
        type_='check',
    )

    # Enforce the permitted interest-rate range: 0–100%.
    op.create_check_constraint(
        'ck_loan_cycles_interest_rate',
        'loan_cycles',
        'interest_rate BETWEEN 0 AND 100',
    )


def downgrade() -> None:
    # Remove the 0–100% constraint.
    op.drop_constraint(
        'ck_loan_cycles_interest_rate',
        'loan_cycles',
        type_='check',
    )

    # Restore the previous constraint.
    op.create_check_constraint(
        'ck_loan_cycles_interest_rate',
        'loan_cycles',
        'interest_rate >= 0',
    )