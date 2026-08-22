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
from .auth_models import OTPStore
from .results import ResultsRelease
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
    "ResultsRelease",
    "SubjectAchievement",
    "ActivityOfIntegration",
    "ProjectPlanning",
    "ProjectImplementation",
    "TemplateMapping",
]
