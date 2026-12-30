"""Add one-use cross-origin superadmin-to-admin handoff grants.

Revision ID: 0003_impersonation_grants
Revises: 0002_staff_role_flags
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_impersonation_grants"
down_revision = "0002_staff_role_flags"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "impersonationgrant",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code_hash", sa.String(), nullable=False),
        sa.Column("admin_id", sa.Integer(), sa.ForeignKey("teacher.id"), nullable=False),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("requested_by", sa.String(), nullable=False),
        sa.Column("expires_at", sa.String(), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index("ix_impersonationgrant_code_hash", "impersonationgrant", ["code_hash"], unique=True)
    op.create_index("ix_impersonationgrant_admin_id", "impersonationgrant", ["admin_id"])
    op.create_index("ix_impersonationgrant_school_id", "impersonationgrant", ["school_id"])


def downgrade() -> None:
    op.drop_index("ix_impersonationgrant_school_id", table_name="impersonationgrant")
    op.drop_index("ix_impersonationgrant_admin_id", table_name="impersonationgrant")
    op.drop_index("ix_impersonationgrant_code_hash", table_name="impersonationgrant")
    op.drop_table("impersonationgrant")
