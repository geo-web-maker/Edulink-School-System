"""What each plan includes. This is the only place to change it."""

# Every school gets these, whatever it pays.
CORE = {
    "Students": "Enrolment, import, promotion and subjects",
    "Teachers and staff": "Accounts and page-by-page access",
    "Marks and results": "Mark entry, approval, release and report cards for parents",
    "Grading": "The school's own grading setup",
    "Apps": "Admin, teacher and parent sign-in",
}

FEATURES = {
    "attendance": "Registers, attendance trends and absence alerts",
    "timetable": "Timetable, cover and period management",
    "uneb": "UNEB candidate readiness and exports when templates are loaded",
    "bursar": "Fee structures, receipts, balances and defaulter lists",
    "communications": "Parent and staff notices by in-app and SMS",
    "discipline": "Incident logging, review and parent-visible history",
    "analytics": "School and class performance analytics",
    "pdf_reports": "Bulk student, class and school reports for the office",
    "custom_domain": "The school adds and verifies its own web address",
    "branded_apps": "The school requests its own branded Android apps",
}

_BASIC = {"attendance", "timetable", "uneb"}
_STANDARD = _BASIC | {"bursar", "communications", "discipline"}

PLAN_LABELS = {"basic_trial": "Basic trial", "standard": "Standard", "premium": "Premium"}
PLAN_DEFAULTS = {
    plan: {key: key in included for key in FEATURES}
    for plan, included in (("basic_trial", _BASIC), ("standard", _STANDARD), ("premium", set(FEATURES)))
}


def catalogue() -> dict:
    return {
        "plans": [{"key": key, "label": label} for key, label in PLAN_LABELS.items()],
        "core": [{"name": name, "description": text} for name, text in CORE.items()],
        "features": [{"key": key, "description": text,
                      "plans": {plan: PLAN_DEFAULTS[plan][key] for plan in PLAN_LABELS}}
                     for key, text in FEATURES.items()],
    }
