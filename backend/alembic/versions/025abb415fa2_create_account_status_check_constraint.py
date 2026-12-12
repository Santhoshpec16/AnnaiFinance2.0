"""create account status check constraint

Revision ID: 025abb415fa2
Revises: 121241d47e41
Create Date: 2026-12-10 01:02:54.866946

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '025abb415fa2'
down_revision: Union[str, Sequence[str], None] = '121241d47e41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_accounts_status",
        "accounts",
        "status IN ('ACTIVE', 'CLOSED')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_accounts_status",
        "accounts",
        type_="check",
    )