"""Initial EduLink schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-20

This migration mirrors the SQLModel table declarations in backend/models.
Keep schema changes in follow-up Alembic revisions; production startup does
not create tables automatically.
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "school",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("location", sa.String(), nullable=False),
        sa.Column("plan", sa.String(), nullable=False),
        sa.Column("level", sa.String(), nullable=False),
        sa.Column("offers_o_level", sa.Boolean(), nullable=False),
        sa.Column("offers_a_level", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=True),
        sa.Column("logo_url", sa.String(), nullable=True),
        sa.Column("primary_color", sa.String(), nullable=False),
        sa.Column("secondary_color", sa.String(), nullable=False),
    )
    op.create_index("ix_school_slug", "school", ["slug"], unique=True)

    op.create_table(
        "student",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("class_name", sa.String(), nullable=False),
        sa.Column("parent_phone", sa.String(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("uneb_index_number", sa.String(), nullable=True),
    )
    op.create_index("ix_student_school_id", "student", ["school_id"])
    op.create_index("ix_student_uneb_index_number", "student", ["uneb_index_number"])

    op.create_table(
        "teacher",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_teacher_school_id", "teacher", ["school_id"])

    op.create_table(
        "teachersubjectassignment",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("teacher.id"), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("class_name", sa.String(), nullable=False),
    )
    op.create_index("ix_teachersubjectassignment_school_id", "teachersubjectassignment", ["school_id"])
    op.create_index("ix_teachersubjectassignment_teacher_id", "teachersubjectassignment", ["teacher_id"])

    op.create_table(
        "superadminaccount",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index("ix_superadminaccount_username", "superadminaccount", ["username"], unique=True)

    op.create_table(
        "gradingscheme",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("level", sa.String(), nullable=False),
        sa.Column("outcome_type", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_gradingscheme_school_id", "gradingscheme", ["school_id"])

    op.create_table(
        "gradingcomponent",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scheme_id", sa.Integer(), sa.ForeignKey("gradingscheme.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("weight_percent", sa.Float(), nullable=False),
        sa.Column("standalone", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
    )
    op.create_index("ix_gradingcomponent_scheme_id", "gradingcomponent", ["scheme_id"])

    op.create_table(
        "gradeband",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scheme_id", sa.Integer(), sa.ForeignKey("gradingscheme.id"), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("min_percent", sa.Float(), nullable=False),
        sa.Column("max_percent", sa.Float(), nullable=False),
        sa.Column("points", sa.Integer(), nullable=True),
        sa.Column("is_principal_subject_band", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_gradeband_scheme_id", "gradeband", ["scheme_id"])

    op.create_table(
        "subjectsubmission",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("teacher.id"), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("class_name", sa.String(), nullable=False),
        sa.Column("term", sa.String(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("teacher_comment", sa.String(), nullable=False),
        sa.Column("query_message", sa.String(), nullable=False),
        sa.Column("submitted_at", sa.String(), nullable=True),
        sa.Column("approved_at", sa.String(), nullable=True),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_subjectsubmission_school_id", "subjectsubmission", ["school_id"])

    op.create_table(
        "studentmark",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), sa.ForeignKey("subjectsubmission.id"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("student.id"), nullable=False),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("mark", sa.Integer(), nullable=False),
        sa.Column("out_of", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_studentmark_submission_id", "studentmark", ["submission_id"])
    op.create_index("ix_studentmark_school_id", "studentmark", ["school_id"])

    op.create_table(
        "teachernote",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("teacher.id"), nullable=False),
        sa.Column("teacher_name", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("class_name", sa.String(), nullable=False),
        sa.Column("share_level", sa.String(), nullable=False),
        sa.Column("file_urls", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index("ix_teachernote_school_id", "teachernote", ["school_id"])

    op.create_table(
        "otpstore",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("otp", sa.String(), nullable=False),
        sa.Column("expires_at", sa.String(), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
        sa.Column("purpose", sa.String(), nullable=False),
    )
    op.create_index("ix_otpstore_phone", "otpstore", ["phone"])

    op.create_table(
        "resultsrelease",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
        sa.Column("class_name", sa.String(), nullable=False),
        sa.Column("term", sa.String(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("published_at", sa.String(), nullable=True),
    )
    op.create_index("ix_resultsrelease_school_id", "resultsrelease", ["school_id"])

    for table_name in ("subjectachievement", "activityofintegration", "projectplanning", "projectimplementation"):
        op.create_table(
            table_name,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("student.id"), nullable=False),
            sa.Column("subject", sa.String(), nullable=False),
            sa.Column("term", sa.String(), nullable=False),
            sa.Column("year", sa.Integer(), nullable=False),
            sa.Column("score", sa.Float(), nullable=True),
            sa.Column("deadline", sa.String(), nullable=True),
            sa.Column("updated_at", sa.String(), nullable=False),
        )
        op.create_index(f"ix_{table_name}_school_id", table_name, ["school_id"])
        op.create_index(f"ix_{table_name}_student_id", table_name, ["student_id"])

    op.create_table(
        "templatemapping",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("fingerprint", sa.String(), nullable=False),
        sa.Column("template_label", sa.String(), nullable=False),
        sa.Column("column_map_json", sa.String(), nullable=False),
        sa.Column("confidence_json", sa.String(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("confirmed_by_school_id", sa.Integer(), sa.ForeignKey("school.id"), nullable=True),
        sa.Column("flagged", sa.Boolean(), nullable=False),
        sa.Column("flagged_reason", sa.String(), nullable=False),
        sa.Column("predecessor_fingerprint", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index("ix_templatemapping_fingerprint", "templatemapping", ["fingerprint"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_templatemapping_fingerprint", table_name="templatemapping")
    op.drop_table("templatemapping")

    for table_name in ("projectimplementation", "projectplanning", "activityofintegration", "subjectachievement"):
        op.drop_index(f"ix_{table_name}_student_id", table_name=table_name)
        op.drop_index(f"ix_{table_name}_school_id", table_name=table_name)
        op.drop_table(table_name)

    op.drop_index("ix_resultsrelease_school_id", table_name="resultsrelease")
    op.drop_table("resultsrelease")
    op.drop_index("ix_otpstore_phone", table_name="otpstore")
    op.drop_table("otpstore")
    op.drop_index("ix_teachernote_school_id", table_name="teachernote")
    op.drop_table("teachernote")
    op.drop_index("ix_studentmark_school_id", table_name="studentmark")
    op.drop_index("ix_studentmark_submission_id", table_name="studentmark")
    op.drop_table("studentmark")
    op.drop_index("ix_subjectsubmission_school_id", table_name="subjectsubmission")
    op.drop_table("subjectsubmission")
    op.drop_index("ix_gradeband_scheme_id", table_name="gradeband")
    op.drop_table("gradeband")
    op.drop_index("ix_gradingcomponent_scheme_id", table_name="gradingcomponent")
    op.drop_table("gradingcomponent")
    op.drop_index("ix_gradingscheme_school_id", table_name="gradingscheme")
    op.drop_table("gradingscheme")
    op.drop_index("ix_superadminaccount_username", table_name="superadminaccount")
    op.drop_table("superadminaccount")
    op.drop_index("ix_teachersubjectassignment_teacher_id", table_name="teachersubjectassignment")
    op.drop_index("ix_teachersubjectassignment_school_id", table_name="teachersubjectassignment")
    op.drop_table("teachersubjectassignment")
    op.drop_index("ix_teacher_school_id", table_name="teacher")
    op.drop_table("teacher")
    op.drop_index("ix_student_uneb_index_number", table_name="student")
    op.drop_index("ix_student_school_id", table_name="student")
    op.drop_table("student")
    op.drop_index("ix_school_slug", table_name="school")
    op.drop_table("school")
