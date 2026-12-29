"""lower minimum loan principal to 5000

Revision ID: c4f2b8d91e7a
Revises: a1c4f9b2e830
Create Date: 2026-12-29 21:18:06.000000

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "c4f2b8d91e7a"
down_revision: Union[str, Sequence[str], None] = "a1c4f9b2e830"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Lower ck_loan_cycles_minimum_principal from 10000 to 5000.

    Preserves ck_loan_cycles_principal_multiple (MOD(principal_amount, 1000) = 0).
    """
    op.drop_constraint(
        "ck_loan_cycles_minimum_principal",
        "loan_cycles",
        type_="check",
    )
    op.create_check_constraint(
        "ck_loan_cycles_minimum_principal",
        "loan_cycles",
        "principal_amount >= 5000",
    )


def downgrade() -> None:
    """Restore ck_loan_cycles_minimum_principal back to 10000."""
    op.drop_constraint(
        "ck_loan_cycles_minimum_principal",
        "loan_cycles",
        type_="check",
    )
    op.create_check_constraint(
        "ck_loan_cycles_minimum_principal",
        "loan_cycles",
        "principal_amount >= 10000",
    )
