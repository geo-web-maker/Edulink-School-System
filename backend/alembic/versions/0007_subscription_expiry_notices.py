"""Add retry-safe subscription expiry SMS notice records.

Revision ID: 0007_subscription_expiry_notices
Revises: 0006_completion_integrity
"""
from alembic import op

revision = "0007_subscription_expiry_notices"
down_revision = "0006_completion_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from backend.models import SubscriptionNoticeLog
    SubscriptionNoticeLog.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    from backend.models import SubscriptionNoticeLog
    SubscriptionNoticeLog.__table__.drop(bind=op.get_bind(), checkfirst=True)
