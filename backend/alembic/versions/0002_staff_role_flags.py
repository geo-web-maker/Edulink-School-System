"""Split staff identity into independent teacher and admin permissions.

Revision ID: 0002_staff_role_flags
Revises: 0001_initial_schema

Existing role='teacher' rows become can_teach=true/is_admin=false, and
role='admin' rows become can_teach=false/is_admin=true. The old role column
is removed after the values have been copied. A staff account may now hold
both permissions and log into each app with a separate JWT audience.
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_staff_role_flags"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "teacher",
        sa.Column("can_teach", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "teacher",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        sa.text(
            "UPDATE teacher SET can_teach = CASE WHEN role = 'teacher' THEN TRUE ELSE FALSE END, "
            "is_admin = CASE WHEN role = 'admin' THEN TRUE ELSE FALSE END"
        )
    )
    with op.batch_alter_table("teacher") as batch_op:
        batch_op.drop_column("role")


def downgrade() -> None:
    op.add_column(
        "teacher",
        sa.Column("role", sa.String(), nullable=False, server_default="teacher"),
    )
    # The former schema supported only one role. Dual-role records are
    # represented as admin on downgrade; the old schema cannot preserve
    # both capabilities. This is documented in the owner verification note.
    op.execute(
        sa.text(
            "UPDATE teacher SET role = CASE WHEN is_admin IS TRUE THEN 'admin' "
            "WHEN can_teach IS TRUE THEN 'teacher' ELSE 'teacher' END"
        )
    )
    with op.batch_alter_table("teacher") as batch_op:
        batch_op.drop_column("can_teach")
        batch_op.drop_column("is_admin")
