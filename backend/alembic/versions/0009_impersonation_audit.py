"""Read-only superadmin visits and a log of changes made during them.

Revision ID: 0009_impersonation_audit
Revises: 0008_platform_monitoring
"""
from alembic import op
import sqlalchemy as sa
from sqlmodel import SQLModel

revision = "0009_impersonation_audit"
down_revision = "0008_platform_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from backend.models import ImpersonationAction
    inspector = sa.inspect(op.get_bind())
    if "can_edit" not in {c["name"] for c in inspector.get_columns("impersonationgrant")}:
        op.add_column("impersonationgrant",
                      sa.Column("can_edit", sa.Boolean(), nullable=False, server_default=sa.false()))
    ImpersonationAction.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("impersonationaction")
    op.drop_column("impersonationgrant", "can_edit")
