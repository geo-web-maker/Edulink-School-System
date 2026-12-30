"""Tenant domains, school signing-key metadata, app builds and web bundles.

Revision ID: 0004_phase2_delivery
Revises: 0003_impersonation_grants
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_phase2_delivery"
down_revision = "0003_impersonation_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "schooldomain",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("domain", sa.String(length=253), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("root_domain", sa.String(length=253), nullable=False),
        sa.Column("verification_token", sa.String(length=128), nullable=False),
        sa.Column("verified_at", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.UniqueConstraint("domain", name="uq_schooldomain_domain"),
    )
    op.create_index("ix_schooldomain_school_id", "schooldomain", ["school_id"])
    op.create_index("ix_schooldomain_domain", "schooldomain", ["domain"])

    op.create_table(
        "schoolsigningkey",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False, unique=True),
        sa.Column("object_key", sa.String(length=500), nullable=False),
        sa.Column("key_alias", sa.String(length=128), nullable=False),
        sa.Column("encrypted_secrets", sa.String(), nullable=False),
        sa.Column("certificate_fingerprint", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
    )
    op.create_index("ix_schoolsigningkey_school_id", "schoolsigningkey", ["school_id"])

    op.create_table(
        "mobilebuild",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("app", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("version_code", sa.Integer(), nullable=False),
        sa.Column("workflow_run_id", sa.String(), nullable=True),
        sa.Column("workflow_run_url", sa.String(), nullable=True),
        sa.Column("apk_object_key", sa.String(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("certificate_fingerprint", sa.String(), nullable=True),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("finished_at", sa.String(), nullable=True),
    )
    op.create_index("ix_mobilebuild_school_id", "mobilebuild", ["school_id"])

    op.create_table(
        "webbundlerelease",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("app", sa.String(length=16), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("min_native_version_code", sa.Integer(), nullable=False),
        sa.Column("bundle_object_key", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("release_notes", sa.String(), nullable=False),
        sa.Column("published_at", sa.String(), nullable=False),
    )
    op.create_index("ix_webbundlerelease_app", "webbundlerelease", ["app"])


def downgrade() -> None:
    op.drop_index("ix_webbundlerelease_app", table_name="webbundlerelease")
    op.drop_table("webbundlerelease")
    op.drop_index("ix_mobilebuild_school_id", table_name="mobilebuild")
    op.drop_table("mobilebuild")
    op.drop_index("ix_schoolsigningkey_school_id", table_name="schoolsigningkey")
    op.drop_table("schoolsigningkey")
    op.drop_index("ix_schooldomain_domain", table_name="schooldomain")
    op.drop_index("ix_schooldomain_school_id", table_name="schooldomain")
    op.drop_table("schooldomain")
