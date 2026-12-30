from datetime import datetime, timedelta

from backend import config
from backend.auth import decode_token_raw, make_token
from backend.models import OTPStore, SchoolDomain
from backend.services.tenant_domains import is_allowed_origin, resolve_api_domain


def _domain(db_session, school_id, domain, kind):
    row = SchoolDomain(
        school_id=school_id, domain=domain, kind=kind, root_domain="alpha.test",
        verification_token="test-token", verified_at=datetime.utcnow().isoformat(),
    )
    db_session.add(row)
    db_session.commit()
    return row


def test_verified_api_host_rejects_cross_tenant_parent_token(client, world, db_session, monkeypatch):
    monkeypatch.setattr(config, "DOMAIN_TENANCY_ENFORCED", True)
    _domain(db_session, world["school_a"].id, "api.alpha.test", "api")
    token = make_token(str(world["student_b"].parent_phone), "parent", world["school_b"].id)
    response = client.get("/api/parent/children", headers={
        "Host": "api.alpha.test", "Authorization": f"Bearer {token}",
    })
    assert response.status_code == 404


def test_login_school_id_body_is_ignored_when_api_host_is_verified(client, world, db_session, monkeypatch):
    monkeypatch.setattr(config, "DOMAIN_TENANCY_ENFORCED", True)
    _domain(db_session, world["school_a"].id, "api.alpha.test", "api")
    expires = (datetime.utcnow() + timedelta(minutes=5)).isoformat()
    db_session.add(OTPStore(phone=world["student_a_other"].parent_phone, otp="123456", purpose="parent_login", expires_at=expires))
    db_session.commit()
    response = client.post("/api/parent/verify-otp", headers={"Host": "api.alpha.test"}, json={
        "phone": world["student_a_other"].parent_phone,
        "school_id": world["school_b"].id,
        "otp": "123456",
    })
    assert response.status_code == 200
    claims = decode_token_raw(response.json()["token"])
    assert claims["school_id"] == world["school_a"].id
    assert claims["aud"] == "parent"

def test_unknown_api_host_is_404_in_enforced_mode(client, monkeypatch):
    monkeypatch.setattr(config, "DOMAIN_TENANCY_ENFORCED", True)
    response = client.get("/api/parent/children", headers={"Host": "unknown.test"})
    assert response.status_code == 404

def test_verified_app_domain_is_allowed_for_dynamic_cors(db_session, world):
    _domain(db_session, world["school_a"].id, "parent.alpha.test", "parent")
    assert is_allowed_origin(db_session, "https://parent.alpha.test")
    assert not is_allowed_origin(db_session, "http://parent.alpha.test")

def test_edulink_fallback_api_host_resolves_school(db_session, world):
    domain = resolve_api_domain(db_session, f"api.{world['school_a'].slug}.{config.OWNER_DOMAIN}")
    assert domain is not None
    assert domain.school_id == world["school_a"].id
    assert domain.verified_at == "system-managed"


def test_owner_control_plane_paths_do_not_require_school_host(monkeypatch):
    from types import SimpleNamespace
    from backend.services.tenant_domains import enforce_host_tenancy

    monkeypatch.setattr(config, "DOMAIN_TENANCY_ENFORCED", True)
    monkeypatch.setattr(config, "OWNER_DOMAIN", "edulink.example")
    for path in (
        "/api/superadmin/schools",
        "/api/mobile-builds/17/build-context",
        "/api/mobile-builds/17/complete",
        "/api/app-bundles/parent/latest",
    ):
        request = SimpleNamespace(url=SimpleNamespace(path=path), state=SimpleNamespace())
        enforce_host_tenancy(request, db=None)
        assert not hasattr(request.state, "resolved_school_id")
