"""
JWT issuing/verification + role & school-scope guards.

Guide S9 rule #1 and #2, non-negotiable:
  - every /api/admin|teacher|parent/* endpoint validates role from the
    JWT itself, never from which route the client hit.
  - school_id is *derived from the token*, never trusted from the
    request body/query. Routers must use `payload["school_id"]`, not
    a client-supplied school_id, when filtering data.
"""
from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from .config import JWT_ALGORITHM, JWT_EXPIRY_DAYS, SECRET_KEY
from .database import get_session

security = HTTPBearer(auto_error=False)


RESERVED_CLAIMS = {"sub", "role", "school_id", "exp"}


def make_token(sub: str, role: str, school_id: Optional[int], extra: dict = None, expiry_minutes: Optional[int] = None):
    extra = extra or {}
    # A key in `extra` silently overwriting sub/role/school_id/exp is
    # exactly the bug that broke the pending-2FA token below (an
    # "role": teacher.role entry in `extra` overwrote the intended
    # "pending_2fa:teacher" role because dict-merge order let it win
    # silently). Fail loudly instead of relying on every future caller
    # to remember not to do this.
    collisions = RESERVED_CLAIMS & extra.keys()
    if collisions:
        raise ValueError(f"make_token: extra claims collide with reserved fields: {collisions}")
    exp = (
        datetime.utcnow() + timedelta(minutes=expiry_minutes)
        if expiry_minutes is not None
        else datetime.utcnow() + timedelta(days=JWT_EXPIRY_DAYS)
    )
    payload = {"sub": sub, "role": role, "school_id": school_id, "exp": exp, **extra}
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


PENDING_2FA_MINUTES = 5


def make_pending_2fa_token(sub: str, pending_role: str, phone: str, school_id: Optional[int] = None, extra: dict = None):
    """Guide-driven addition: step 1 (password check) and step 2 (OTP
    check) of teacher/superadmin login must be tied together, or
    verify-2fa becomes an OTP-guessing endpoint that never actually
    required the password. This short-lived, single-purpose token is
    what ties them -- role is always "pending_2fa:<...>" so it can
    never be accepted by require_role() on a real endpoint.

    school_id is a real, named parameter here (not stuffed into
    `extra`) for the same reason `make_token` guards against reserved-
    key collisions above -- a teacher login pending-token does need to
    carry which school they're logging into."""
    return make_token(sub, f"pending_2fa:{pending_role}", school_id, {"phone": phone, **(extra or {})}, expiry_minutes=PENDING_2FA_MINUTES)


def require_pending_2fa(pending_role: str):
    def _check(payload=Depends(decode_token)):
        if payload.get("role") != f"pending_2fa:{pending_role}":
            raise HTTPException(status_code=401, detail="Password verification required first")
        return payload
    return _check


MUST_CHANGE_PASSWORD_MINUTES = 15


def make_must_change_password_token(sub: str, role: str, school_id: Optional[int]):
    """Guide-driven addition: an account with must_change_password=True
    (temp password on creation, or after a forgot-password reset) must be
    stuck to *only* the change-password endpoint until it's cleared --
    not just a client-side suggestion. Same short-lived, single-purpose
    token pattern as the pending-2FA handoff; role is prefixed so it can
    never be accepted anywhere a real session token is required."""
    return make_token(sub, f"must_change_password:{role}", school_id, expiry_minutes=MUST_CHANGE_PASSWORD_MINUTES)


def require_must_change_password_token(*roles: str):
    def _check(payload=Depends(decode_token)):
        prefix = payload.get("role", "")
        if not prefix.startswith("must_change_password:") or prefix.split(":", 1)[1] not in roles:
            raise HTTPException(status_code=401, detail="Password change required first")
        return payload
    return _check


def decode_token_raw(token: str) -> dict:
    """For tokens received in a request body rather than the Authorization
    header -- the pending_token round-trip in the two-step teacher/
    superadmin login is the only current use (see routers/teacher_auth.py,
    routers/superadmin.py)."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Code expired, please log in again")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")


def decode_token(creds: HTTPAuthorizationCredentials = Depends(security)):
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return decode_token_raw(creds.credentials)


def require_role(*roles: str):
    """
    Superadmin is modeled as an admin-role token with school_id=None
    plus an `is_superadmin: true` claim (see routers/superadmin.py),
    so `require_role("admin")` naturally covers both unless a route
    calls `require_superadmin` explicitly for cross-school actions.
    """
    def _check(payload=Depends(decode_token), db: Session = Depends(get_session)):
        if payload.get("role") not in roles:
            raise HTTPException(status_code=403, detail="Forbidden")
        # Security-critical fix: revoke_teacher (routers/admin.py) only
        # flips Teacher.active in the DB -- a JWT already issued to that
        # teacher/admin is self-contained and stays valid for up to
        # JWT_EXPIRY_DAYS regardless, so without this check "revoke" did
        # not actually cut off access until the token naturally expired.
        # Only teacher/admin roles map to a Teacher row; superadmin
        # (is_superadmin=True) and parent tokens have nothing to check
        # here and are left alone.
        if payload.get("role") in ("teacher", "admin") and not payload.get("is_superadmin"):
            from .models import Teacher
            teacher = db.get(Teacher, int(payload["sub"]))
            if not teacher or not teacher.active:
                raise HTTPException(status_code=401, detail="Account revoked")
        return payload
    return _check


def require_superadmin(payload=Depends(decode_token)):
    if payload.get("role") != "admin" or not payload.get("is_superadmin"):
        raise HTTPException(status_code=403, detail="Superadmin only")
    return payload


def scoped_school_id(payload: dict) -> int:
    """Every query filter should route through this, not payload['school_id'] directly,
    so there is exactly one place that would need to change if the claim name ever does."""
    school_id = payload.get("school_id")
    if school_id is None and not payload.get("is_superadmin"):
        raise HTTPException(status_code=403, detail="No school scope on token")
    return school_id
