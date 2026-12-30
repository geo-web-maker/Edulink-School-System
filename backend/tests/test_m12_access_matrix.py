"""M12 staff-access matrix, generated from the live route table.

Every /api/admin route that maps to a page must refuse a non-owner staff member
whose access is `off`, allow GET at `view`, and refuse writes below `edit`.
A route that is not mapped to a page must be on an explicit allow-list, so a new
unguarded admin route fails this suite instead of slipping through.
"""
import re

import pytest
from sqlmodel import select

from backend.auth import ADMIN_PAGE_PREFIXES, make_token
from backend.main import app
from backend.models import StaffPageAccess, Teacher
from backend.services.passwords import hash_password
from .conftest import bearer

# Pre-auth endpoints and endpoints that are identity-scoped rather than page-scoped.
PUBLIC_OR_SELF = {
    "/api/admin/auth/login", "/api/admin/auth/verify-2fa", "/api/admin/auth/forgot-password",
    "/api/admin/auth/reset-password", "/api/admin/auth/set-new-password", "/api/admin/me/access",
}
# Role-only routes that are not page-mapped. Reviewed: each must be owner-gated (see
# test_owner_only_routes_refuse_non_owner_staff).
# Page-guarded inside the router with require_page("staff", ...) rather than by prefix.
PAGE_GUARDED_IN_ROUTER = {"/api/admin/audit": "staff"}
OWNER_ONLY_UNMAPPED = {
    "/api/admin/subscription", "/api/admin/subscription/messages",
    "/api/admin/subscription/scheduled-payments", "/api/admin/subscription/receipts/{payment_id}/pdf",
    "/api/admin/domains", "/api/admin/domains/verify",
    "/api/admin/mobile-builds", "/api/admin/mobile-builds/{build_id}",
}
# Reads that are deliberately view-level even though the verb is POST (reports/previews).
VIEW_LEVEL_POSTS = {
    ("POST", "/api/admin/reports/class/{class_name}/pdf"),
    ("POST", "/api/admin/reports/school/pdf"),
    ("POST", "/api/admin/reports/student/{student_id}/pdf"),
    ("POST", "/api/admin/students/promote/preview"),
}


BODIES = {
    "/api/admin/subscription/messages": {"subject": "Help", "body": "Please call"},
    "/api/admin/subscription/scheduled-payments": {"amount_ugx": 100000, "expected_date": "2027-01-15", "method": "cash"},
    "/api/admin/domains": {"domain": "school.example.org"},
    "/api/admin/mobile-builds": {"app": "parent"},
}


def _page_for(path):
    return next((v for k, v in ADMIN_PAGE_PREFIXES.items() if path == k or path.startswith(k + "/")), None)


def _admin_routes():
    out = []
    for path, methods in app.openapi()["paths"].items():
        if path.startswith("/api/admin"):
            for m in methods:
                if m.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    out.append((m.upper(), path))
    return sorted(out)


def _concrete(path):
    return re.sub(r"\{[^}]+\}", "1", path)


@pytest.fixture
def staff(db_session, world):
    s = Teacher(school_id=world["school_a"].id, name="Staff Limited", subject="Admin", phone="+256700000099",
                can_teach=False, is_admin=True, is_staff=True, is_owner=False,
                password_hash=hash_password("staff-pass-123"))
    db_session.add(s); db_session.commit(); db_session.refresh(s)
    return s


def _tok(staff, world):
    return make_token(str(staff.id), "admin", world["school_a"].id)


def _set_all(db, staff, level):
    for row in db.exec(select(StaffPageAccess).where(StaffPageAccess.teacher_id == staff.id)).all():
        db.delete(row)
    for page in set(ADMIN_PAGE_PREFIXES.values()):
        db.add(StaffPageAccess(school_id=staff.school_id, teacher_id=staff.id, page=page, level=level))
    db.commit()


def _enable_all_modules(db, school):
    school.plan = "premium"; db.add(school); db.commit()


def test_every_unmapped_admin_route_is_reviewed():
    unmapped = {p for _, p in _admin_routes() if _page_for(p) is None}
    unreviewed = unmapped - PUBLIC_OR_SELF - OWNER_ONLY_UNMAPPED - set(PAGE_GUARDED_IN_ROUTER)
    assert not unreviewed, f"New admin routes with no page mapping and no review: {sorted(unreviewed)}"


def test_page_mapped_routes_refuse_staff_with_access_off(client, db_session, world, staff):
    _enable_all_modules(db_session, world["school_a"])
    h = bearer(_tok(staff, world))
    checked = 0
    for method, path in _admin_routes():
        if _page_for(path) is None:
            continue
        r = client.request(method, _concrete(path), headers=h, json={})
        assert r.status_code == 403, f"{method} {path} gave {r.status_code} for access=off"
        checked += 1
    assert checked > 60


def test_audit_log_requires_staff_page(client, db_session, world, staff):
    h = bearer(_tok(staff, world))
    assert client.get("/api/admin/audit", headers=h).status_code == 403
    db_session.add(StaffPageAccess(school_id=staff.school_id, teacher_id=staff.id, page="staff", level="view"))
    db_session.commit()
    assert client.get("/api/admin/audit", headers=h).status_code == 200


def test_view_level_allows_reads_but_refuses_writes(client, db_session, world, staff):
    _enable_all_modules(db_session, world["school_a"])
    _set_all(db_session, staff, "view")
    h = bearer(_tok(staff, world))
    reads = writes = 0
    for method, path in _admin_routes():
        if _page_for(path) is None:
            continue
        r = client.request(method, _concrete(path), headers=h, json={})
        if method == "GET":
            assert r.status_code != 403, f"GET {path} refused at view level"
            reads += 1
        elif (method, path) in VIEW_LEVEL_POSTS:
            assert r.status_code != 403, f"{method} {path} is a read-only generator, must allow view"
        else:
            assert r.status_code == 403, f"{method} {path} gave {r.status_code} at view level"
            writes += 1
    assert reads > 20 and writes > 20


def test_edit_level_passes_the_access_gate(client, db_session, world, staff):
    _enable_all_modules(db_session, world["school_a"])
    _set_all(db_session, staff, "edit")
    h = bearer(_tok(staff, world))
    for method, path in _admin_routes():
        if _page_for(path) is None:
            continue
        r = client.request(method, _concrete(path), headers=h, json={})
        assert r.status_code != 403 or "access" not in str(r.json().get("detail", "")), f"{method} {path}: {r.text}"


def test_owner_bypasses_page_levels(client, world, tokens):
    for path in ("/api/admin/staff", "/api/admin/bursar/terms", "/api/admin/discipline/entries"):
        assert client.get(path, headers=bearer(tokens["admin_a"])).status_code != 403, path


def test_page_access_cannot_cross_pages(client, db_session, world, staff):
    _enable_all_modules(db_session, world["school_a"])
    db_session.add(StaffPageAccess(school_id=staff.school_id, teacher_id=staff.id, page="students", level="edit"))
    db_session.commit()
    h = bearer(_tok(staff, world))
    assert client.get("/api/admin/students", headers=h).status_code == 200
    assert client.get("/api/admin/teachers", headers=h).status_code == 403
    assert client.get("/api/admin/staff", headers=h).status_code == 403


def test_revoked_staff_token_stops_working_immediately(client, db_session, world, staff):
    _set_all(db_session, staff, "edit")
    h = bearer(_tok(staff, world))
    assert client.get("/api/admin/students", headers=h).status_code == 200
    staff.active = False; db_session.add(staff); db_session.commit()
    assert client.get("/api/admin/students", headers=h).status_code == 401


def test_staff_cannot_use_another_schools_scope(client, db_session, world, staff):
    _set_all(db_session, staff, "edit")
    forged = make_token(str(staff.id), "admin", world["school_b"].id)
    r = client.get("/api/admin/students", headers=bearer(forged))
    body = r.json() if r.status_code == 200 else {}
    assert all(s.get("school_id", world["school_b"].id) == world["school_b"].id for s in body.get("students", [])) \
        and "Aisha Nakato" not in r.text


@pytest.mark.parametrize("method,path", sorted({(m, p) for m, p in _admin_routes()
                                              if p in OWNER_ONLY_UNMAPPED}))
def test_owner_only_routes_refuse_non_owner_staff(client, db_session, world, staff, method, path):
    """Spec M13: subscription/billing, domains and builds are owner-level. A staff
    member with every page `off` must not reach them."""
    _enable_all_modules(db_session, world["school_a"])
    r = client.request(method, _concrete(path), headers=bearer(_tok(staff, world)), json=BODIES.get(path, {}))
    assert r.status_code == 403, f"{method} {path} reachable by non-owner staff ({r.status_code})"
