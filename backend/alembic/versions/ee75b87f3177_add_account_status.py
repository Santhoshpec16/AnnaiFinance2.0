"""add account status

Revision ID: ee75b87f3177
Revises: 5b10f0c5f705
Create Date: 2026-12-10 00:55:48.237647

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ee75b87f3177'
down_revision: Union[str, Sequence[str], None] = '5b10f0c5f705'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
    )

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

    op.drop_column("accounts", "status")
