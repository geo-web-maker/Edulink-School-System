import pytest

from backend.auth import decode_token_raw, make_pending_2fa_token, make_token
from backend.tests.conftest import bearer


@pytest.mark.parametrize("claim,value", [
    ("sub", "attacker"),
    ("role", "admin"),
    ("school_id", 999),
    ("exp", 9999999999),
    ("aud", "admin"),
])
def test_make_token_rejects_reserved_extra_claims(claim, value):
    with pytest.raises(ValueError, match="reserved fields"):
        make_token("subject", "teacher", 1, {claim: value})


def test_pending_2fa_token_is_not_a_session_token(client, world):
    pending = make_pending_2fa_token(
        str(world["admin_a"].id),
        "teacher",
        world["admin_a"].phone,
        school_id=world["school_a"].id,
    )
    response = client.get("/api/admin/dashboard", headers=bearer(pending))
    assert response.status_code in (401, 403)


def test_dev_seed_is_not_mounted_outside_development(client):
    response = client.post("/api/dev/seed")
    assert response.status_code == 404


def test_unauthenticated_protected_routes_are_rejected(client):
    for path in ("/api/admin/dashboard", "/api/parent/children", "/api/superadmin/schools"):
        response = client.get(path)
        assert response.status_code in (401, 403)


def test_parent_token_is_forbidden_on_admin_and_superadmin_routes(client, tokens):
    for path in ("/api/admin/dashboard", "/api/superadmin/schools"):
        response = client.get(path, headers=bearer(tokens["parent_a"]))
        assert response.status_code in (401, 403)


def test_admin_token_is_forbidden_on_superadmin_routes(client, tokens):
    response = client.get("/api/superadmin/schools", headers=bearer(tokens["admin_a"]))
    assert response.status_code in (401, 403)


def test_staff_audience_tokens_cannot_cross_role_routes(client, tokens):
    teacher_to_admin = client.get("/api/admin/dashboard", headers=bearer(tokens["teacher_a"]))
    admin_to_teacher = client.get("/api/teacher/notes", headers=bearer(tokens["admin_a"]))
    assert teacher_to_admin.status_code == 403
    assert admin_to_teacher.status_code == 403


def test_superadmin_has_own_audience(client, tokens):
    token = tokens["superadmin"]
    assert decode_token_raw(token)["aud"] == "superadmin"
    assert client.get("/api/superadmin/schools", headers=bearer(token)).status_code == 200


def test_non_superadmin_pending_token_cannot_enter_superadmin_otp_flow(client):
    pending = make_pending_2fa_token("1", "teacher", "+256700000001", school_id=1)
    response = client.post(
        "/api/superadmin/verify-2fa",
        json={"pending_token": pending, "otp": "000000"},
    )
    assert response.status_code == 401


def test_dual_role_staff_get_independent_teacher_and_admin_sessions(client, db_session, world):
    from backend.models import Teacher

    dual = Teacher(
        school_id=world["school_a"].id,
        name="Dual-role staff",
        subject="Mathematics",
        phone="+256700000077",
        can_teach=True,
        is_admin=True,
        is_staff=True,
        is_owner=True,
    )
    db_session.add(dual)
    db_session.commit()
    db_session.refresh(dual)

    teacher_token = make_token(str(dual.id), "teacher", world["school_a"].id)
    admin_token = make_token(str(dual.id), "admin", world["school_a"].id)
    assert decode_token_raw(teacher_token)["aud"] == "teacher"
    assert decode_token_raw(admin_token)["aud"] == "admin"
    assert client.get("/api/teacher/notes", headers=bearer(teacher_token)).status_code == 200
    assert client.get("/api/admin/dashboard", headers=bearer(admin_token)).status_code == 200
    assert client.get("/api/admin/dashboard", headers=bearer(teacher_token)).status_code == 403
    assert client.get("/api/teacher/notes", headers=bearer(admin_token)).status_code == 403


def test_superadmin_impersonation_handoff_code_is_single_use(client, tokens, world):

    grant = client.post(
        f"/api/superadmin/schools/{world['school_a'].id}/impersonate",
        headers=bearer(tokens["superadmin"]),
    )
    assert grant.status_code == 200
    body = grant.json()
    assert body["expires_in_seconds"] == 120
    assert "token" not in body

    exchange = client.post(
        "/api/superadmin/impersonation/exchange",
        json={"code": body["handoff_code"]},
    )
    assert exchange.status_code == 200
    issued = exchange.json()
    assert decode_token_raw(issued["token"])["aud"] == "admin"
    assert issued["user"]["role"] == "admin"
    assert client.get("/api/admin/dashboard", headers=bearer(issued["token"])).status_code == 200

    replay = client.post(
        "/api/superadmin/impersonation/exchange",
        json={"code": body["handoff_code"]},
    )
    assert replay.status_code == 401


def test_a_visit_is_view_only_unless_asked_and_changes_are_logged(client, tokens, world):
    url = f"/api/superadmin/schools/{world['school_a'].id}"
    superadmin = bearer(tokens["superadmin"])

    def visit(body):
        grant = client.post(f"{url}/impersonate", headers=superadmin, json=body).json()
        return client.post("/api/superadmin/impersonation/exchange",
                           json={"code": grant["handoff_code"]}).json()

    view = visit({})
    assert view["user"]["can_edit"] is False
    assert client.get("/api/admin/dashboard", headers=bearer(view["token"])).status_code == 200
    blocked = client.post("/api/admin/teachers", headers=bearer(view["token"]), json={})
    assert blocked.status_code == 403
    assert "view only" in blocked.json()["detail"]

    edit = visit({"can_edit": True})
    allowed = client.post("/api/admin/teachers", headers=bearer(edit["token"]), json={})
    assert allowed.status_code == 422  # past the guard, stopped by validation

    actions = client.get(f"{url}/visit-actions", headers=superadmin).json()["actions"]
    assert [a["status_code"] for a in actions] == [422, 403]
