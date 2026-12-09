"""Заявки экспертной системы, связанные с клиентами из ЛР №5."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "credit_applications",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("customer_id", sa.Integer(),
                  sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("monthly_income", sa.BigInteger(), nullable=False),
        sa.Column("employment_months", sa.Integer(), nullable=False),
        sa.CheckConstraint("monthly_income >= 0", name="ck_credit_income_nonnegative"),
        sa.CheckConstraint("employment_months >= 0", name="ck_credit_months_nonnegative"),
    )
    op.create_index("ix_credit_applications_customer", "credit_applications", ["customer_id"])


def downgrade():
    op.drop_table("credit_applications")
