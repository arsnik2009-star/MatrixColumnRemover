"""Добавление необязательной электронной почты клиента."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("customers", sa.Column("email", sa.String(254), nullable=True))


def downgrade():
    op.drop_column("customers", "email")
