"""Record each school's own database.

Revision ID: 0010_school_databases
Revises: 0009_impersonation_audit
"""
from alembic import op

revision = "0010_school_databases"
down_revision = "0009_impersonation_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from backend.models import SchoolDatabase
    SchoolDatabase.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("schooldatabase")
