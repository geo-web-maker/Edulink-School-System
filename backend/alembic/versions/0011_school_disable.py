"""Let the operator disable a school.

Revision ID: 0011_school_disable
Revises: 0010_school_databases
"""
import sqlalchemy as sa
from alembic import op

revision = "0011_school_disable"
down_revision = "0010_school_databases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "disabled_at" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("school")}:
        op.add_column("school", sa.Column("disabled_at", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("school", "disabled_at")
