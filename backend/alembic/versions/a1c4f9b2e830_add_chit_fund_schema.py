"""add chit fund schema

Revision ID: a1c4f9b2e830
Revises: 07bf4dadd51f
Create Date: 2026-12-28 16:05:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "a1c4f9b2e830"
down_revision: Union[str, Sequence[str], None] = "07bf4dadd51f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create Chit Fund foundation tables."""

    op.create_table(
        "chit_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_code", sa.String(length=30), nullable=False),
        sa.Column("group_name", sa.String(length=150), nullable=False),
        sa.Column("first_auction_date", sa.Date(), nullable=False),
        sa.Column(
            "duration_months",
            sa.Integer(),
            server_default=sa.text("10"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'DRAFT'"),
            nullable=False,
        ),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "duration_months > 0",
            name="ck_chit_groups_duration_positive",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'COMPLETED')",
            name="ck_chit_groups_status",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["owners.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_chit_groups_group_code"),
        "chit_groups",
        ["group_code"],
        unique=True,
    )

    op.create_table(
        "chit_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_chit_accounts_status",
        ),
        sa.ForeignKeyConstraint(["chit_group_id"], ["chit_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["owners.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "customer_id",
            "chit_group_id",
            name="uq_chit_accounts_customer_group",
        ),
        sa.UniqueConstraint(
            "id",
            "chit_group_id",
            name="uq_chit_accounts_id_group",
        ),
    )
    op.create_index(
        op.f("ix_chit_accounts_chit_group_id"),
        "chit_accounts",
        ["chit_group_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chit_accounts_customer_id"),
        "chit_accounts",
        ["customer_id"],
        unique=False,
    )

    op.create_table(
        "chit_auctions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cycle_number", sa.Integer(), nullable=False),
        sa.Column("scheduled_auction_date", sa.Date(), nullable=False),
        sa.Column("actual_auction_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'SCHEDULED'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "cycle_number >= 0",
            name="ck_chit_auctions_cycle_non_negative",
        ),
        sa.CheckConstraint(
            "status IN ('SCHEDULED', 'COMPLETED')",
            name="ck_chit_auctions_status",
        ),
        sa.CheckConstraint(
            "status = 'SCHEDULED' OR actual_auction_date IS NOT NULL",
            name="ck_chit_auctions_completed_has_actual_date",
        ),
        sa.ForeignKeyConstraint(["chit_group_id"], ["chit_groups.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "chit_group_id",
            "cycle_number",
            name="uq_chit_auctions_group_cycle",
        ),
    )
    op.create_index(
        op.f("ix_chit_auctions_chit_group_id"),
        "chit_auctions",
        ["chit_group_id"],
        unique=False,
    )

    op.create_table(
        "chit_periods",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_number", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "period_number > 0",
            name="ck_chit_periods_number_positive",
        ),
        sa.CheckConstraint(
            "end_date >= start_date",
            name="ck_chit_periods_valid_date_range",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_chit_periods_status",
        ),
        sa.ForeignKeyConstraint(["chit_group_id"], ["chit_groups.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "chit_group_id",
            "period_number",
            name="uq_chit_periods_group_number",
        ),
        sa.UniqueConstraint(
            "id",
            "chit_group_id",
            name="uq_chit_periods_id_group",
        ),
    )
    op.create_index(
        op.f("ix_chit_periods_chit_group_id"),
        "chit_periods",
        ["chit_group_id"],
        unique=False,
    )
    op.create_index(
        "uq_chit_periods_one_active_per_group",
        "chit_periods",
        ["chit_group_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_table(
        "chit_collections",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_period_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("payment_method", sa.String(length=20), nullable=False),
        sa.Column("collection_date", sa.Date(), nullable=False),
        sa.Column(
            "collected_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_chit_collections_positive_amount",
        ),
        sa.CheckConstraint(
            "payment_method IN ('CASH', 'UPI')",
            name="ck_chit_collections_payment_method",
        ),
        sa.ForeignKeyConstraint(
            ["chit_account_id", "chit_group_id"],
            ["chit_accounts.id", "chit_accounts.chit_group_id"],
            name="fk_chit_collections_account_group",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["chit_group_id"], ["chit_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["chit_period_id", "chit_group_id"],
            ["chit_periods.id", "chit_periods.chit_group_id"],
            name="fk_chit_collections_period_group",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["owners.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        op.f("ix_chit_collections_chit_account_id"),
        "chit_collections",
        ["chit_account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chit_collections_chit_group_id"),
        "chit_collections",
        ["chit_group_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chit_collections_chit_period_id"),
        "chit_collections",
        ["chit_period_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chit_collections_collection_date"),
        "chit_collections",
        ["collection_date"],
        unique=False,
    )

    op.create_table(
        "chit_daily_statuses",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chit_period_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("collection_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'LEAVE'"),
            nullable=False,
        ),
        sa.Column("leave_reason", sa.String(length=500), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('LEAVE')",
            name="ck_chit_daily_statuses_status",
        ),
        sa.ForeignKeyConstraint(
            ["chit_account_id", "chit_group_id"],
            ["chit_accounts.id", "chit_accounts.chit_group_id"],
            name="fk_chit_daily_statuses_account_group",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["chit_group_id"], ["chit_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["chit_period_id", "chit_group_id"],
            ["chit_periods.id", "chit_periods.chit_group_id"],
            name="fk_chit_daily_statuses_period_group",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["owners.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "chit_account_id",
            "chit_period_id",
            "collection_date",
            name="uq_chit_daily_statuses_account_period_date",
        ),
    )
    op.create_index(
        op.f("ix_chit_daily_statuses_chit_account_id"),
        "chit_daily_statuses",
        ["chit_account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chit_daily_statuses_chit_group_id"),
        "chit_daily_statuses",
        ["chit_group_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chit_daily_statuses_chit_period_id"),
        "chit_daily_statuses",
        ["chit_period_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chit_daily_statuses_collection_date"),
        "chit_daily_statuses",
        ["collection_date"],
        unique=False,
    )


def downgrade() -> None:
    """Drop Chit Fund foundation tables in dependency order."""

    op.drop_index(
        op.f("ix_chit_daily_statuses_collection_date"),
        table_name="chit_daily_statuses",
    )
    op.drop_index(
        op.f("ix_chit_daily_statuses_chit_period_id"),
        table_name="chit_daily_statuses",
    )
    op.drop_index(
        op.f("ix_chit_daily_statuses_chit_group_id"),
        table_name="chit_daily_statuses",
    )
    op.drop_index(
        op.f("ix_chit_daily_statuses_chit_account_id"),
        table_name="chit_daily_statuses",
    )
    op.drop_table("chit_daily_statuses")

    op.drop_index(
        op.f("ix_chit_collections_collection_date"),
        table_name="chit_collections",
    )
    op.drop_index(
        op.f("ix_chit_collections_chit_period_id"),
        table_name="chit_collections",
    )
    op.drop_index(
        op.f("ix_chit_collections_chit_group_id"),
        table_name="chit_collections",
    )
    op.drop_index(
        op.f("ix_chit_collections_chit_account_id"),
        table_name="chit_collections",
    )
    op.drop_table("chit_collections")

    op.drop_index(
        "uq_chit_periods_one_active_per_group",
        table_name="chit_periods",
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.drop_index(
        op.f("ix_chit_periods_chit_group_id"),
        table_name="chit_periods",
    )
    op.drop_table("chit_periods")

    op.drop_index(
        op.f("ix_chit_auctions_chit_group_id"),
        table_name="chit_auctions",
    )
    op.drop_table("chit_auctions")

    op.drop_index(
        op.f("ix_chit_accounts_customer_id"),
        table_name="chit_accounts",
    )
    op.drop_index(
        op.f("ix_chit_accounts_chit_group_id"),
        table_name="chit_accounts",
    )
    op.drop_table("chit_accounts")

    op.drop_index(
        op.f("ix_chit_groups_group_code"),
        table_name="chit_groups",
    )
    op.drop_table("chit_groups")
