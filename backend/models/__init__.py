"""
Re-export every table model from one place so routers do
`from ..models import Student, GradingScheme, ...` and never need
to know which file a model actually lives in.
"""
from .school import School
from .people import Student, Teacher, TeacherSubjectAssignment
from .superadmin import SuperadminAccount
from .grading import GradingScheme, GradingComponent, GradeBand
from .submissions import SubjectSubmission, StudentMark
from .notes import TeacherNote
from .auth_models import OTPStore, ImpersonationGrant, ImpersonationAction
from .results import ResultsRelease
from .delivery import SchoolDomain, SchoolSigningKey, MobileBuild, WebBundleRelease
from .uneb import (
    SubjectAchievement,
    ActivityOfIntegration,
    ProjectPlanning,
    ProjectImplementation,
    TemplateMapping,
)

__all__ = [
    "School",
    "Student",
    "Teacher",
    "TeacherSubjectAssignment",
    "SuperadminAccount",
    "GradingScheme",
    "GradingComponent",
    "GradeBand",
    "SubjectSubmission",
    "StudentMark",
    "TeacherNote",
    "OTPStore",
    "ImpersonationGrant",
    "ImpersonationAction",
    "SchoolDomain",
    "SchoolSigningKey",
    "MobileBuild",
    "WebBundleRelease",
    "ResultsRelease",
    "SubjectAchievement",
    "ActivityOfIntegration",
    "ProjectPlanning",
    "ProjectImplementation",
    "TemplateMapping",
]
from .modules import (
    GradingPreset, GradingProfile, GradingMirror, GradingChange,
    StaffPageAccess, AuditLog, StudentComponentScore, StudentSubject,
    ClassTeacher, Period, TimetableSlot, CoverRequest, AttendanceRegister,
    AttendanceEntry, AttendanceCorrection, FeeTerm, FeeItem,
    StudentFeeAdjustment, StudentFeeOptIn, Payment, FeeReminderLog, DisciplineCategory, DisciplineEntry,
    Notice, NoticeDelivery, NotificationPreference, PushToken, PlatformSetting, SchoolFeature, Invoice, ReportJob,
    SubscriptionPayment, ScheduledPayment, SupportMessage, SubscriptionNoticeLog, IdempotencyRecord, UnebCandidateSubject,
)

__all__ += [
    "GradingPreset", "GradingProfile", "GradingMirror", "GradingChange",
    "StaffPageAccess", "AuditLog", "StudentComponentScore", "StudentSubject",
    "ClassTeacher", "Period", "TimetableSlot", "CoverRequest", "AttendanceRegister",
    "AttendanceEntry", "AttendanceCorrection", "FeeTerm", "FeeItem",
    "StudentFeeAdjustment", "StudentFeeOptIn", "Payment", "FeeReminderLog", "DisciplineCategory", "DisciplineEntry",
    "Notice", "NoticeDelivery", "NotificationPreference", "PushToken", "PlatformSetting", "SchoolFeature", "Invoice", "ReportJob",
    "SubscriptionPayment", "ScheduledPayment", "SupportMessage", "SubscriptionNoticeLog", "IdempotencyRecord", "UnebCandidateSubject",
]

from .platform import (
    DatabaseRegistry, SchoolProfile, SchoolActivity, DeviceSyncStatus, SystemEvent, RequestStat, Heartbeat, SchoolDatabase,
)

__all__ += [
    "DatabaseRegistry", "SchoolProfile", "SchoolActivity", "DeviceSyncStatus", "SystemEvent", "RequestStat", "Heartbeat", "SchoolDatabase",
]
