"""Add school details, database registry and monitoring tables.

Revision ID: 0008_platform_monitoring
Revises: 0007_subscription_expiry_notices
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_platform_monitoring"
down_revision = "0007_subscription_expiry_notices"
branch_labels = None
depends_on = None

# Creation order matters: SchoolProfile refers to DatabaseRegistry.
_TABLES = ("DatabaseRegistry", "SchoolProfile", "SchoolActivity", "DeviceSyncStatus",
           "SystemEvent", "RequestStat", "Heartbeat")


# Lookups made on busy screens that had no matching index.
_INDEXES = (
    ("ix_student_school_class", "student", "school_id, class_name"),
    ("ix_student_school_parent", "student", "school_id, parent_phone"),
    ("ix_studentmark_student", "studentmark", "student_id"),
    ("ix_submission_school_class_term", "subjectsubmission", "school_id, class_name, term, year"),
    ("ix_release_school_term", "resultsrelease", "school_id, term, year"),
    ("ix_delivery_school_recipient", "noticedelivery", "school_id, recipient_phone, channel"),
)


def upgrade() -> None:
    from backend import models
    bind = op.get_bind()
    for name in _TABLES:
        getattr(models, name).__table__.create(bind=bind, checkfirst=True)
    bind.execute(sa.text(
        "INSERT INTO databaseregistry (name, region, purpose, status, secret_name, created_at) "
        "SELECT 'Main database', '', 'primary', 'active', 'DATABASE_URL', '2027-01-01T00:00:00Z' "
        "WHERE NOT EXISTS (SELECT 1 FROM databaseregistry WHERE purpose = 'primary')"
    ))
    for name, table, columns in _INDEXES:
        bind.execute(sa.text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({columns})"))


def downgrade() -> None:
    from backend import models
    for index, _table, _columns in _INDEXES:
        op.get_bind().execute(sa.text(f"DROP INDEX IF EXISTS {index}"))
    for name in reversed(_TABLES):
        getattr(models, name).__table__.drop(bind=op.get_bind(), checkfirst=True)
