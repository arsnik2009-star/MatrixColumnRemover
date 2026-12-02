"""Создание клиентов, счетов и журнала операций."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
    )
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("balance_cents", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.CheckConstraint("balance_cents >= 0", name="ck_nonnegative_balance"),
    )
    op.create_index("ix_accounts_customer", "accounts", ["customer_id"])
    op.create_table(
        "operations",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("accounts.id")),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("accounts.id")),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint("amount_cents > 0", name="ck_positive_amount"),
        sa.CheckConstraint(
            "(kind = 'transfer' AND source_id IS NOT NULL AND target_id IS NOT NULL "
            "AND source_id <> target_id) OR "
            "(kind = 'deposit' AND source_id IS NULL AND target_id IS NOT NULL) OR "
            "(kind = 'withdraw' AND source_id IS NOT NULL AND target_id IS NULL)",
            name="ck_operation_accounts",
        ),
    )
    op.create_index("ix_operations_source_time", "operations", ["source_id", "created_at"])
    op.create_index("ix_operations_target_time", "operations", ["target_id", "created_at"])


def downgrade():
    op.drop_table("operations")
    op.drop_table("accounts")
    op.drop_table("customers")
