"""Add the deferred product modules and staff permissions.

Revision ID: 0005_deferred_modules
Revises: 0004_phase2_delivery

The module tables are defined centrally in backend.models.modules. This
migration adds the legacy-table columns first, then asks SQLModel metadata to
create only the new tables (checkfirst=True leaves existing tables intact).
Existing admin accounts are preserved; the oldest active admin in each school
becomes its owner and receives full page access. Other existing admins receive
view access so the migration cannot accidentally expand their former rights.
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_deferred_modules"
down_revision = "0004_phase2_delivery"
branch_labels = None
depends_on = None

PAGES = (
    "dashboard", "analytics", "students", "teachers", "attendance", "timetable",
    "bursar", "discipline", "communications", "submissions", "settings", "staff",
)


def _add_column_if_missing(table: str, column: sa.Column) -> None:
    inspector = sa.inspect(op.get_bind())
    if column.name not in {item["name"] for item in inspector.get_columns(table)}:
        op.add_column(table, column)


def upgrade() -> None:
    _add_column_if_missing("student", sa.Column("status", sa.String(), nullable=False, server_default="active"))
    _add_column_if_missing("student", sa.Column("status_changed_at", sa.String(), nullable=True))
    _add_column_if_missing("student", sa.Column("status_note", sa.String(), nullable=False, server_default=""))
    _add_column_if_missing("teacher", sa.Column("is_staff", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_column_if_missing("teacher", sa.Column("is_owner", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_column_if_missing("teacher", sa.Column("removed_at", sa.String(), nullable=True))
    _add_column_if_missing("school", sa.Column("access_start", sa.String(), nullable=True))
    _add_column_if_missing("school", sa.Column("access_end", sa.String(), nullable=True))
    _add_column_if_missing("school", sa.Column("status", sa.String(), nullable=False, server_default="active"))
    _add_column_if_missing("school", sa.Column("grace_days", sa.Integer(), nullable=False, server_default="7"))
    _add_column_if_missing("school", sa.Column("sms_credit_balance", sa.Integer(), nullable=False, server_default="0"))
    _add_column_if_missing("resultsrelease", sa.Column("grading_version", sa.Integer(), nullable=False, server_default="0"))
    _add_column_if_missing("resultsrelease", sa.Column("snapshot_json", sa.Text(), nullable=False, server_default="{}"))

    # Import all table declarations and create only the new module tables.
    from sqlmodel import SQLModel as _SQLModel
    from backend import models as _models  # noqa: F401 - register metadata
    _SQLModel.metadata.create_all(bind=op.get_bind(), checkfirst=True)

    connection = op.get_bind()
    # Map the legacy labels to the explicit feature plans without extending
    # access or silently granting premium functionality.
    connection.execute(sa.text("UPDATE school SET plan = 'basic_trial' WHERE plan = 'free' OR plan IS NULL OR plan = ''"))
    connection.execute(sa.text("UPDATE school SET plan = 'standard' WHERE plan = 'paid'"))
    # Keep legacy role flags; M12 adds independent staff/owner lifecycle flags.
    connection.execute(sa.text("UPDATE teacher SET is_staff = is_admin WHERE is_admin IS TRUE"))
    schools = connection.execute(
        sa.text("SELECT DISTINCT school_id FROM teacher WHERE is_admin IS TRUE AND active IS TRUE ORDER BY school_id")
    ).fetchall()
    for row in schools:
        school_id = row[0]
        owner = connection.execute(
            sa.text("SELECT id FROM teacher WHERE school_id = :sid AND is_admin IS TRUE AND active IS TRUE ORDER BY id LIMIT 1"),
            {"sid": school_id},
        ).first()
        if owner is None:
            continue
        owner_id = owner[0]
        connection.execute(sa.text("UPDATE teacher SET is_owner = :yes WHERE id = :tid"), {"tid": owner_id, "yes": True})
        for teacher_row in connection.execute(
            sa.text("SELECT id FROM teacher WHERE school_id = :sid AND is_admin IS TRUE AND active IS TRUE"),
            {"sid": school_id},
        ).fetchall():
            teacher_id = teacher_row[0]
            level = "edit" if teacher_id == owner_id else "view"
            for page in PAGES:
                exists = connection.execute(
                    sa.text("SELECT id FROM staffpageaccess WHERE school_id=:sid AND teacher_id=:tid AND page=:page"),
                    {"sid": school_id, "tid": teacher_id, "page": page},
                ).first()
                if not exists:
                    connection.execute(
                        sa.text("INSERT INTO staffpageaccess (school_id, teacher_id, page, level) VALUES (:sid,:tid,:page,:level)"),
                        {"sid": school_id, "tid": teacher_id, "page": page, "level": level},
                    )

    # Preserve existing scheme configuration as M15 level-default profiles.
    import json
    schemes = connection.execute(sa.text("SELECT id, school_id, level, outcome_type FROM gradingscheme WHERE active IS TRUE ORDER BY id" )).fetchall()
    migrated = set()
    for scheme_id, school_id, level, outcome_type in schemes:
        key = (school_id, level)
        if key in migrated:
            continue
        components = connection.execute(sa.text(
            "SELECT name, weight_percent, standalone FROM gradingcomponent WHERE scheme_id=:sid ORDER BY sort_order"
        ), {"sid": scheme_id}).fetchall()
        bands = connection.execute(sa.text(
            "SELECT label, min_percent, max_percent, points, is_principal_subject_band FROM gradeband WHERE scheme_id=:sid ORDER BY min_percent"
        ), {"sid": scheme_id}).fetchall()
        profile_data = {
            "components": [{"name": c[0], "max_score": float(c[1]) if float(c[1]) > 0 else 100.0,
                            "weight_percent": float(c[1]), "standalone": bool(c[2])} for c in components],
            "bands": [{"label": b[0], "min_percent": float(b[1]), "max_percent": float(b[2]),
                       "points": b[3], "is_principal_subject_band": bool(b[4])} for b in bands],
            "outcome_type": "division" if outcome_type == "division_points" else outcome_type,
            "pass_mark": 50, "rounding": {"decimals": 0, "method": "half_up"},
            "missing_mark_policy": "excluded",
        }
        connection.execute(sa.text(
            "INSERT INTO gradingprofile (school_id, scope_type, scope_value, term, year, data_json, version, preset_id, updated_by_type, updated_by_id, updated_at) "
            "VALUES (:school_id, 'level', :level, NULL, NULL, :data_json, 1, NULL, 'superadmin', 'migration', :updated_at)"
        ), {"school_id": school_id, "level": level, "data_json": json.dumps(profile_data), "updated_at": "migration"})
        migrated.add(key)


def downgrade() -> None:
    # Drop only module tables. Keep legacy data columns intact: downgrading the
    # app must not silently demote owners or erase student lifecycle metadata.
    tables = [
        "reportjob", "supportmessage", "scheduledpayment", "subscriptionpayment", "invoice", "schoolfeature",
        "platformsetting", "pushtoken", "notificationpreference", "feereminderlog", "noticedelivery", "notice", "disciplinecategory", "disciplineentry", "payment",
        "studentfeeoptin", "studentfeeadjustment", "feeitem", "feeterm",
        "attendancecorrection", "attendanceentry", "attendanceregister", "coverrequest",
        "timetableslot", "period", "classteacher", "studentsubject", "studentcomponentscore",
        "auditlog", "staffpageaccess", "gradingchange", "gradingmirror", "gradingprofile", "gradingpreset",
    ]
    for table in tables:
        op.drop_table(table)
