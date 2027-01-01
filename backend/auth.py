"""JWT issuing and audience-aware role/school-scope guards.

Every access token carries a single audience: parent, teacher, admin or
superadmin. The role and audience must agree at every protected route.
School scope continues to come only from the signed token.
"""
from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from .services import metrics
from .services.plans import PLAN_DEFAULTS
from .services.school_access import ensure_open
from .config import JWT_ALGORITHM, JWT_EXPIRY_DAYS, SECRET_KEY
from .database import get_session

security = HTTPBearer(auto_error=False)
VALID_AUDIENCES = {"parent", "teacher", "admin", "superadmin"}
RESERVED_CLAIMS = {"sub", "role", "school_id", "exp", "aud"}


def _audience_for_role(role: str) -> str:
    if role.startswith("pending_2fa:") or role.startswith("must_change_password:"):
        audience = role.split(":", 1)[1]
    else:
        audience = role
    if audience not in VALID_AUDIENCES:
        raise ValueError(f"Unsupported token role/audience: {role}")
    return audience


def make_token(
    sub: str,
    role: str,
    school_id: Optional[int],
    extra: dict = None,
    expiry_minutes: Optional[int] = None,
):
    extra = extra or {}
    collisions = RESERVED_CLAIMS & extra.keys()
    if collisions:
        raise ValueError(f"make_token: extra claims collide with reserved fields: {collisions}")
    audience = _audience_for_role(role)
    exp = (
        datetime.utcnow() + timedelta(minutes=expiry_minutes)
        if expiry_minutes is not None
        else datetime.utcnow() + timedelta(days=JWT_EXPIRY_DAYS)
    )
    payload = {"sub": sub, "role": role, "school_id": school_id, "aud": audience, "exp": exp, **extra}
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


PENDING_2FA_MINUTES = 5


def make_pending_2fa_token(sub: str, pending_role: str, phone: str, school_id: Optional[int] = None, extra: dict = None):
    """Tie the OTP step to the password-verified role and identity."""
    return make_token(
        sub,
        f"pending_2fa:{pending_role}",
        school_id,
        {"phone": phone, **(extra or {})},
        expiry_minutes=PENDING_2FA_MINUTES,
    )


def require_pending_2fa(pending_role: str):
    def _check(payload=Depends(decode_token)):
        if payload.get("role") != f"pending_2fa:{pending_role}" or payload.get("aud") != pending_role:
            raise HTTPException(status_code=401, detail="Password verification required first")
        return payload
    return _check


MUST_CHANGE_PASSWORD_MINUTES = 15


def make_must_change_password_token(sub: str, role: str, school_id: Optional[int]):
    return make_token(
        sub,
        f"must_change_password:{role}",
        school_id,
        expiry_minutes=MUST_CHANGE_PASSWORD_MINUTES,
    )


def require_must_change_password_token(*roles: str):
    def _check(payload=Depends(decode_token)):
        prefix = payload.get("role", "")
        target_role = prefix.split(":", 1)[1] if prefix.startswith("must_change_password:") else None
        if target_role not in roles or payload.get("aud") != target_role:
            raise HTTPException(status_code=401, detail="Password change required first")
        return payload
    return _check


def decode_token_raw(token: str) -> dict:
    """Decode tokens supplied in a request body (OTP/password handoffs)."""
    try:
        # PyJWT otherwise rejects a token merely because it contains an
        # audience when no expected audience was supplied. Route guards
        # below perform the explicit role/audience comparison.
        return jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM], options={"verify_aud": False})
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Code expired, please log in again")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")


def decode_token(request: Request, creds: HTTPAuthorizationCredentials = Depends(security),
                 db: Session = Depends(get_session)):
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_token_raw(creds.credentials)
    if payload.get("school_id") is not None:
        request.state.school_id = int(payload["school_id"])  # picks the school's database
    if payload.get("impersonated_by"):
        # Read by the middleware, which logs every change attempted in a visit.
        request.state.impersonation = (payload.get("school_id"), payload["impersonated_by"])
        if not payload.get("can_edit") and request.method not in {"GET", "HEAD", "OPTIONS"}:
            raise HTTPException(status_code=403, detail="This visit is view only. Reopen with editing to make changes.")
    elif payload.get("school_id") is not None:  # the operator may still look
        ensure_open(db, payload["school_id"])
    return payload


ADMIN_PAGE_PREFIXES = {
    "/api/admin/dashboard": "dashboard",
    "/api/admin/performance": "analytics",
    "/api/admin/analytics": "analytics",
    "/api/admin/reports": "analytics",
    "/api/admin/students": "students",
    "/api/admin/teachers": "teachers",
    "/api/admin/attendance": "attendance",
    "/api/admin/timetable": "timetable",
    "/api/admin/periods": "timetable",
    "/api/admin/cover-requests": "timetable",
    "/api/admin/bursar": "bursar",
    "/api/admin/discipline": "discipline",
    "/api/admin/communications": "communications",
    "/api/admin/submissions": "submissions",
    "/api/admin/uneb": "submissions",
    "/api/admin/grading-schemes": "settings",
    "/api/admin/grading": "settings",
    "/api/admin/settings": "settings",
    "/api/admin/results": "settings",
    "/api/admin/staff": "staff",
}
PAGE_MODULES = {
    "analytics": "analytics", "attendance": "attendance", "timetable": "timetable",
    "bursar": "bursar", "discipline": "discipline", "communications": "communications",
    "submissions": "uneb",
}


ROLE_PATH_MODULES = (
    ("/api/teacher/attendance", "attendance"),
    ("/api/teacher/timetable", "timetable"),
    ("/api/teacher/discipline", "discipline"),
    ("/api/teacher/analytics", "analytics"),
    ("/api/teacher/uneb", "uneb"),
    ("/api/teacher/messages", "communications"),
    ("/api/parent/fees", "bursar"),
    ("/api/parent/discipline", "discipline"),
    ("/api/parent/messages", "communications"),
    ("/api/parent/notification-settings", "communications"),
)

def _check_path_module(db, school_id: int, path: str):
    for prefix, module in ROLE_PATH_MODULES:
        if path == prefix or path.startswith(prefix + "/"):
            if not school_module_enabled(db, school_id, module):
                raise HTTPException(status_code=402, detail={"detail": "module_not_enabled", "module": module})
            return


def school_module_enabled(db, school_id: int, module: str) -> bool:
    """Cached feature lookup; writes to School or SchoolFeature invalidate it."""
    from .services.cache import cache
    return bool(cache.fetch("features", school_id, module, 24 * 3600,
                            lambda: _load_school_module(db, school_id, module)))


def _load_school_module(db, school_id: int, module: str) -> bool:
    """Return the effective school feature value (explicit override wins)."""
    from .models import School, SchoolFeature
    from sqlmodel import select
    feature = db.exec(select(SchoolFeature).where(
        SchoolFeature.school_id == school_id, SchoolFeature.feature == module
    )).first()
    if feature is not None:
        return bool(feature.enabled)
    school = db.get(School, school_id)
    defaults = PLAN_DEFAULTS.get(getattr(school, "plan", "basic_trial"), PLAN_DEFAULTS["basic_trial"])
    return bool(defaults.get(module, False))


def ensure_feature(db, school_id: int, feature: str):
    if not school_module_enabled(db, school_id, feature):
        raise HTTPException(status_code=402, detail={"detail": "module_not_enabled", "module": feature})


def _check_school_module(db, school_id: int, page: str):
    module = PAGE_MODULES.get(page)
    if module and not school_module_enabled(db, school_id, module):
        raise HTTPException(status_code=402, detail={"detail": "module_not_enabled", "module": module})


def _check_subscription(db, school_id: int, role: str, path: str):
    if role not in {"admin", "teacher"}:
        return
    if path.startswith("/api/admin/subscription") or path.startswith("/api/admin/support"):
        return
    from datetime import date, timedelta
    from .models import School
    from .services.clock import school_today
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    if school.status == "suspended":
        raise HTTPException(status_code=402, detail="subscription_suspended")
    if school.access_end:
        try:
            end = date.fromisoformat(school.access_end[:10])
        except ValueError:
            return
        grace = int(getattr(school, "grace_days", 7) or 7) if role == "teacher" else 0
        if school_today() > end + timedelta(days=grace):
            raise HTTPException(status_code=402, detail="subscription_expired")


def _check_admin_page(db, payload: dict, request: Request, required_level: str | None = None):
    path = request.url.path
    page = next((value for prefix, value in ADMIN_PAGE_PREFIXES.items() if path == prefix or path.startswith(prefix + "/")), None)
    if not page:
        return
    school_id = scoped_school_id(payload)
    _check_subscription(db, school_id, "admin", path)
    _check_school_module(db, school_id, page)
    from .models import Teacher, StaffPageAccess
    from sqlmodel import select
    teacher = db.get(Teacher, int(payload["sub"]))
    if teacher and teacher.is_owner:
        return
    access = db.exec(select(StaffPageAccess).where(
        StaffPageAccess.school_id == school_id, StaffPageAccess.teacher_id == int(payload["sub"]),
        StaffPageAccess.page == page,
    )).first()
    level = access.level if access else "off"
    needed = required_level or ("view" if request.method in {"GET", "HEAD", "OPTIONS"} else "edit")
    if needed == "edit" and level != "edit":
        raise HTTPException(status_code=403, detail=f"You do not have edit access to {page}")
    if needed == "view" and level not in {"view", "edit"}:
        raise HTTPException(status_code=403, detail=f"You do not have access to {page}")


def require_page(page: str, level: str = "view"):
    if level not in {"view", "edit"}:
        raise ValueError("level must be view or edit")
    def _check(request: Request, payload=Depends(decode_token), db: Session = Depends(get_session)):
        if payload.get("role") != "admin" or payload.get("aud") != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        school_id = scoped_school_id(payload)
        _check_subscription(db, school_id, "admin", request.url.path)
        _check_school_module(db, school_id, page)
        from .models import Teacher, StaffPageAccess
        from sqlmodel import select
        teacher = db.get(Teacher, int(payload["sub"]))
        if teacher and teacher.is_owner:
            return payload
        access = db.exec(select(StaffPageAccess).where(
            StaffPageAccess.school_id == school_id, StaffPageAccess.teacher_id == int(payload["sub"]),
            StaffPageAccess.page == page,
        )).first()
        allowed = access.level if access else "off"
        if level == "edit" and allowed != "edit":
            raise HTTPException(status_code=403, detail=f"You do not have edit access to {page}")
        if level == "view" and allowed not in {"view", "edit"}:
            raise HTTPException(status_code=403, detail=f"You do not have access to {page}")
        return payload
    return _check


def require_role(*roles: str):
    """Require both the named role and its matching token audience.

    Teacher/admin sessions are also checked against their independent
    Teacher.can_teach / Teacher.is_admin identity flags on every request,
    so revocation and permission changes take effect immediately.
    """
    def _check(request: Request, payload=Depends(decode_token), db: Session = Depends(get_session)):
        role = payload.get("role")
        if role not in roles or payload.get("aud") != role:
            raise HTTPException(status_code=403, detail="Forbidden")

        resolved_school_id = getattr(request.state, "resolved_school_id", None)
        if resolved_school_id is not None and payload.get("school_id") != resolved_school_id:
            raise HTTPException(status_code=404, detail="Resource not found")

        if role in ("teacher", "admin"):
            from .models import Teacher
            try:
                teacher_id = int(payload["sub"])
            except (KeyError, TypeError, ValueError):
                raise HTTPException(status_code=401, detail="Invalid account")
            teacher = db.get(Teacher, teacher_id)
            if not teacher or not teacher.active or teacher.removed_at:
                raise HTTPException(status_code=401, detail="Account revoked")
            if role == "teacher" and not teacher.can_teach:
                raise HTTPException(status_code=403, detail="Teacher access not enabled")
            if role == "admin" and not teacher.is_admin:
                raise HTTPException(status_code=403, detail="Admin access not enabled")
            token_school_id = payload.get("school_id")
            if token_school_id is None:
                raise HTTPException(status_code=403, detail="No school scope on token")
            # Subscription enforcement must not depend on a verified Host header;
            # local/dev and native clients still carry a signed school scope.
            request.state.school_id = int(token_school_id)
            _check_subscription(db, int(token_school_id), role, request.url.path)
            if not payload.get("impersonated_by"):  # operator visits are not school activity
                metrics.note_staff(int(token_school_id), role)
            if role == "admin":
                _check_admin_page(db, payload, request)
            else:
                _check_path_module(db, int(token_school_id), request.url.path)
        elif role == "parent":
            token_school_id = payload.get("school_id")
            if token_school_id is None:
                raise HTTPException(status_code=403, detail="No school scope on token")
            request.state.school_id = int(token_school_id)
            # Parent APIs must apply the same school feature entitlements as
            # the staff workspace; native clients cannot bypass this via Host.
            _check_path_module(db, int(token_school_id), request.url.path)
        return payload
    return _check


def require_owner():
    """Admin role plus school-owner status, for settings that must not be
    delegated through page access (domains, mobile builds)."""
    base = require_role("admin")
    def _check(request: Request, payload=Depends(base), db: Session = Depends(get_session)):
        from .models import Teacher
        teacher = db.get(Teacher, int(payload["sub"]))
        if not teacher or not teacher.is_owner:
            raise HTTPException(status_code=403, detail="Only the school owner can do this")
        return payload
    return _check


def require_superadmin(payload=Depends(decode_token)):
    if payload.get("role") != "superadmin" or payload.get("aud") != "superadmin" or not payload.get("is_superadmin"):
        raise HTTPException(status_code=403, detail="Superadmin only")
    return payload


def scoped_school_id(payload: dict) -> int:
    school_id = payload.get("school_id")
    if school_id is None and not payload.get("is_superadmin"):
        raise HTTPException(status_code=403, detail="No school scope on token")
    return school_id
