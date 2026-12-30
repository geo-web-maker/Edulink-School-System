"""Complete deferred-module schema additions.

Revision ID: 0006_completion_integrity
Revises: 0005_deferred_modules

This revision is deliberately idempotent: owners may already have run the
first deferred-module migration while testing the earlier handoff. It adds
the recoverable notification-dispatch claim timestamp without altering any
existing data and ensures the latest registered module tables exist.
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_completion_integrity"
down_revision = "0005_deferred_modules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "noticedelivery" in inspector.get_table_names():
        columns = {item["name"] for item in inspector.get_columns("noticedelivery")}
        if "claimed_at" not in columns:
            op.add_column("noticedelivery", sa.Column("claimed_at", sa.String(), nullable=True))
    from sqlmodel import SQLModel
    from backend import models as _models  # noqa: F401 - register current metadata
    SQLModel.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    # Tables first introduced by this revision (via create_all). Nullable
    # columns added to existing tables are left in place: removing columns is
    # unsafe across dialects (SQLite) and keeping them is harmless.
    import sqlalchemy as sa

    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())
    for table in ("unebcandidatesubject", "idempotencyrecord"):
        if table in existing:
            op.drop_table(table)
