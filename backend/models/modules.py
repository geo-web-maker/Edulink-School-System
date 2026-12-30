"""Models for the deferred EduLink modules (M01-M15).

All school-owned records carry school_id. JSON payloads are stored as text so
SQLite and PostgreSQL share the same portable schema without vendor-specific
JSON mutation behaviour.
"""
from datetime import datetime
from ..services.clock import school_today_iso
from typing import Optional

from sqlalchemy import UniqueConstraint, Index
from sqlmodel import Field, SQLModel


def utcnow() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


# M15: owner-managed grading profiles and selective mirrors.
class GradingPreset(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    description: str = ""
    data_json: str = "{}"
    created_by: str = "superadmin"
    version: int = 1
    created_at: str = Field(default_factory=utcnow)


class GradingProfile(SQLModel, table=True):
    __table_args__ = (Index("ix_gradingprofile_school_scope", "school_id", "scope_type", "scope_value"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    scope_type: str = "school"  # school | level | class
    scope_value: Optional[str] = None
    term: Optional[str] = None
    year: Optional[int] = None
    data_json: str = "{}"
    version: int = 1
    preset_id: Optional[int] = Field(default=None, foreign_key="gradingpreset.id")
    updated_by_type: str = "superadmin"
    updated_by_id: str = ""
    updated_at: str = Field(default_factory=utcnow)


class GradingMirror(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "scope_type", "scope_value", "setting_key", name="uq_gradingmirror_scope_key"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    scope_type: str = "school"
    scope_value: Optional[str] = None
    setting_key: str
    access: str = "hidden"
    updated_by: str = ""
    updated_at: str = Field(default_factory=utcnow)


class GradingChange(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    profile_id: int = Field(foreign_key="gradingprofile.id", index=True)
    version: int
    actor_type: str
    actor_id: str
    setting_key: str
    before_json: str = "null"
    after_json: str = "null"
    at: str = Field(default_factory=utcnow)
    reason: str = ""


# M12: staff page scopes and append-only audit events.
class StaffPageAccess(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "teacher_id", "page", name="uq_staff_page_access"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    teacher_id: int = Field(foreign_key="teacher.id", index=True)
    page: str
    level: str = "off"


class AuditLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    at: str = Field(default_factory=utcnow, index=True)
    actor_id: str = ""
    actor_name: str = ""
    action: str
    category: str = "other"
    target: str = ""
    detail_json: str = "{}"
    client_ip: Optional[str] = None


# M01: component scores alongside the legacy final StudentMark.
class StudentComponentScore(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("mark_id", "component_name", name="uq_student_component_score"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    mark_id: int = Field(foreign_key="studentmark.id", index=True)
    component_name: str
    score: Optional[float] = None
    max_score: float = 100
    updated_at: str = Field(default_factory=utcnow)
    version: int = 1


# M03/M04: optional subject choices and class teacher assignment.
class StudentSubject(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "student_id", "subject", "year", name="uq_student_subject"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    subject: str
    year: int
    optional: bool = True


class ClassTeacher(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "class_name", name="uq_class_teacher_class"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    class_name: str
    teacher_id: int = Field(foreign_key="teacher.id", index=True)


# M06: timetabling and date-specific cover.
class Period(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "number", name="uq_period_school_number"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    number: int
    start: str
    end: str


class TimetableSlot(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "class_name", "day", "period", name="uq_timetable_slot"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    class_name: str
    day: int
    period: int
    subject: str
    teacher_id: int = Field(foreign_key="teacher.id", index=True)
    effective_from: str = ""


class CoverRequest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    date: str = Field(index=True)
    period: int
    class_name: str
    original_teacher_id: int = Field(foreign_key="teacher.id", index=True)
    covering_teacher_id: int = Field(foreign_key="teacher.id", index=True)
    status: str = "requested"
    origin: str = "request"
    created_at: str = Field(default_factory=utcnow)
    resolved_at: Optional[str] = None
    resolved_by: Optional[str] = None
    client_id: Optional[str] = Field(default=None, index=True)


# M07: registers, entries and correction workflow.
class AttendanceRegister(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("school_id", "class_name", "date", "period", name="uq_attendance_register_slot"),
        Index("ix_attendance_school_date_class", "school_id", "date", "class_name"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    class_name: str
    date: str
    period: Optional[int] = None
    mode: str = "per_period"
    recorded_by: int = Field(foreign_key="teacher.id")
    authority_teacher_id: int = Field(foreign_key="teacher.id")
    covering_for: Optional[int] = None
    authority_state: str = "confirmed"
    locked: bool = False
    locked_at: Optional[str] = None
    version: int = 1
    client_id: Optional[str] = Field(default=None, index=True)
    created_at: str = Field(default_factory=utcnow)
    updated_at: str = Field(default_factory=utcnow)


class AttendanceEntry(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("register_id", "student_id", name="uq_attendance_entry_student"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    register_id: int = Field(foreign_key="attendanceregister.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    status: str
    note: str = ""
    flagged_midday: bool = False


class AttendanceCorrection(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    register_id: int = Field(foreign_key="attendanceregister.id", index=True)
    requested_by: int = Field(foreign_key="teacher.id")
    kind: str = "correction"
    reason: str
    proposed_json: str = "{}"
    versions_json: str = "{}"
    status: str = "open"
    resolved_by: Optional[str] = None
    resolved_at: Optional[str] = None


# M08: fee structure and receipt ledger. Balances are calculated, not stored.
class FeeTerm(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "term", "year", name="uq_fee_term"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    term: str
    year: int
    due_date: Optional[str] = None
    brought_forward_json: str = "{}"


class FeeItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    term: str
    year: int
    name: str
    amount_ugx: int
    applies_to_json: str = "[]"
    optional: bool = False
    sort_order: int = 0


class StudentFeeAdjustment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    term: str
    year: int
    label: str
    amount_ugx: int
    reason: str
    created_by: str
    created_at: str = Field(default_factory=utcnow)


class StudentFeeOptIn(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("student_id", "fee_item_id", name="uq_student_fee_optin"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    fee_item_id: int = Field(foreign_key="feeitem.id", index=True)


class Payment(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("school_id", "receipt_no", name="uq_payment_receipt_school"),
        UniqueConstraint("school_id", "client_id", name="uq_payment_client_school"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    term: str
    year: int
    amount_ugx: int
    method: str
    reference: str = ""
    receipt_no: str = Field(index=True)
    received_at: str = Field(default_factory=utcnow)
    recorded_by: str
    voided: bool = False
    void_reason: str = ""
    voided_by: Optional[str] = None
    client_id: str


class FeeReminderLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    sent_at: str = Field(default_factory=utcnow, index=True)
    notice_id: Optional[int] = Field(default=None, foreign_key="notice.id")
    sent_by: str = ""


# M09: school-configurable discipline categories and history.
class DisciplineCategory(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "name", name="uq_discipline_category_school_name"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    name: str
    active: bool = True
    created_by: str = ""
    created_at: str = Field(default_factory=utcnow)


class DisciplineEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    date: str = Field(default_factory=school_today_iso, index=True)
    category: str
    severity: str = "minor"  # minor | moderate | severe
    description: str
    action_taken: str = ""
    logged_by_type: str = "teacher"  # teacher | staff
    logged_by_id: str = ""
    teacher_id: Optional[int] = Field(default=None, foreign_key="teacher.id", index=True)
    escalated: bool = False
    parent_visible: bool = False
    notify_parent: bool = False
    notified_at: Optional[str] = None
    status: str = "open"  # open | reviewed | closed
    follow_up_note: str = ""
    client_id: Optional[str] = Field(default=None, index=True)
    created_at: str = Field(default_factory=utcnow)
    updated_at: str = Field(default_factory=utcnow)


# M10: notices and per-channel delivery/read state.
class Notice(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    audience_type: str
    audience_value: Optional[str] = None
    subject: str
    body: str
    priority: str = "general"
    channels_json: str = '["in_app"]'
    send_at: Optional[str] = None
    status: str = "scheduled"
    created_by: str
    created_at: str = Field(default_factory=utcnow)
    source: str = "manual"


class NoticeDelivery(SQLModel, table=True):
    __table_args__ = (Index("ix_notice_delivery_notice_channel", "notice_id", "channel", "status"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    notice_id: int = Field(foreign_key="notice.id", index=True)
    recipient_type: str
    recipient_phone: str
    channel: str
    status: str = "queued"
    error: str = ""
    sent_at: Optional[str] = None
    read_at: Optional[str] = None
    claimed_at: Optional[str] = None


class NotificationPreference(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "phone", name="uq_notification_preference"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    phone: str
    push_enabled: bool = False


class PushToken(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "phone", "device_id", name="uq_push_token_device"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    phone: str
    device_id: str
    token: str
    platform: str = "android"


class PlatformSetting(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(unique=True, index=True)
    value: str = ""
    updated_at: str = Field(default_factory=utcnow)


# M13: school subscription, feature flags and support.
class SchoolFeature(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "feature", name="uq_school_feature"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    feature: str
    enabled: bool = True


class Invoice(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "number", name="uq_invoice_number"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    number: str
    period: str
    amount_ugx: int
    due_date: str
    status: str = "due"
    paid_at: Optional[str] = None
    created_at: str = Field(default_factory=utcnow)


class SubscriptionPayment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    invoice_id: Optional[int] = Field(default=None, foreign_key="invoice.id", index=True)
    amount_ugx: int
    method: str
    reference: str
    received_at: str = Field(default_factory=utcnow)
    recorded_by: str
    extends_access_to: str


class ScheduledPayment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    amount_ugx: int
    expected_date: str
    method: str
    status: str = "scheduled"
    created_at: str = Field(default_factory=utcnow)


class SupportMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    thread_id: str = Field(index=True)
    from_type: str
    subject: str
    body: str
    created_at: str = Field(default_factory=utcnow)
    status: str = "awaiting_reply"


class SubscriptionNoticeLog(SQLModel, table=True):
    """Idempotent record of owner subscription-expiry SMS notices."""
    __table_args__ = (UniqueConstraint("school_id", "access_end", "warn_days", name="uq_subscription_notice_school_end_days"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    access_end: str
    warn_days: int
    status: str = "sending"  # sending | sent | failed
    claimed_at: str = Field(default_factory=utcnow)
    sent_at: Optional[str] = None
    error: str = ""


class ReportJob(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    requested_by: str = ""
    kind: str
    params_json: str = "{}"
    status: str = "queued"  # queued | generating | ready | failed
    object_key: Optional[str] = None
    content_b64: Optional[str] = None
    error: str = ""
    created_at: str = Field(default_factory=utcnow)
    completed_at: Optional[str] = None

class IdempotencyRecord(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "client_id", name="uq_idempotency_school_client"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    client_id: str
    kind: str
    result_json: str = "{}"
    created_at: str = Field(default_factory=utcnow)


class UnebCandidateSubject(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("school_id", "student_id", "subject", "year", name="uq_uneb_candidate_subject"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    subject: str
    year: int
