"""School details, diagnostics, measurements and caching."""
import asyncio

from sqlmodel import select

from backend.models import (Heartbeat, NoticeDelivery, Notice, SchoolProfile, StudentMark, SystemEvent)
from backend.services import monitoring
from backend.services.cache import Cache, MemoryBackend, cache
from backend.tests.conftest import bearer


def enroll_body(**extra):
    return {"name": "Gamma School", "level": "primary", "admin_name": "Gamma Admin",
            "admin_phone": "+256700000088", **extra}


def test_enrollment_requires_district_and_records_the_profile(client, tokens, db_session):
    headers = bearer(tokens["superadmin"])
    assert client.post("/api/superadmin/schools", headers=headers, json=enroll_body()).status_code == 422
    assert client.post("/api/superadmin/schools", headers=headers, json=enroll_body(district="  ")).status_code == 400
    response = client.post("/api/superadmin/schools", headers=headers, json=enroll_body(district="Wakiso"))
    assert response.status_code == 200
    profile = db_session.exec(select(SchoolProfile).where(
        SchoolProfile.school_id == response.json()["school"]["id"])).one()
    assert profile.district == "Wakiso"
    assert profile.database_id is not None


def test_school_details_are_operator_only_and_round_trip(client, tokens, world):
    path = f"/api/superadmin/schools/{world['school_a'].id}/details"
    assert client.get(path, headers=bearer(tokens["admin_a"])).status_code == 403
    assert client.get(path, headers=bearer(tokens["superadmin"])).json() == {"details": None}
    body = {"district": "Kampala", "ownership": "private", "head_teacher": "M. Okello"}
    saved = client.put(path, headers=bearer(tokens["superadmin"]), json=body)
    assert saved.status_code == 200
    assert saved.json()["details"]["head_teacher"] == "M. Okello"


def test_database_registry_refuses_connection_strings(client, tokens):
    headers = bearer(tokens["superadmin"])
    bad = client.post("/api/superadmin/databases", headers=headers,
                      json={"name": "Replica", "secret_name": "postgresql://user:pw@host/db"})
    assert bad.status_code == 422
    good = client.post("/api/superadmin/databases", headers=headers,
                       json={"name": "Replica", "purpose": "parent_reads", "secret_name": "REPLICA_URL"})
    assert good.status_code == 200
    names = [row["name"] for row in client.get("/api/superadmin/databases", headers=headers).json()["databases"]]
    assert "Replica" in names and "Main database" in names


def test_diagnostics_report_health_performance_and_school_issues(client, tokens, world, db_session):
    headers = bearer(tokens["superadmin"])
    client.get("/api/teacher/timetable/snapshot", headers=bearer(tokens["teacher_a"]))
    client.post("/api/teacher/sync-status", headers=bearer(tokens["teacher_a"]), json={"pending": 3})
    system = client.get("/api/superadmin/diagnostics/system", headers=headers).json()
    assert {"api", "database", "sms", "storage", "builds", "cache"} <= {c["key"] for c in system["checks"]}
    routes = [row["route"] for row in system["performance"]["routes"]]
    assert "GET /api/teacher/timetable/snapshot" in routes
    schools = client.get("/api/superadmin/diagnostics/schools", headers=headers).json()["schools"]
    alpha = next(s for s in schools if s["id"] == world["school_a"].id)
    assert alpha["unsynced"] == 3
    assert alpha["last_staff_seen_at"]


def test_a_crash_returns_a_reference_without_leaking_values(client, tokens, db_session, monkeypatch):
    def explode(*_args, **_kwargs):
        raise ValueError("Aisha Nakato +256700000001")

    monkeypatch.setattr(monitoring, "school_health", explode)
    response = client.get("/api/superadmin/diagnostics/schools", headers=bearer(tokens["superadmin"]))
    assert response.status_code == 500
    event = db_session.exec(select(SystemEvent).where(SystemEvent.reference == response.json()["reference"])).one()
    assert event.message.startswith("ValueError")
    assert "Aisha" not in event.message and "2567" not in event.message


def test_deep_health_and_alerts(client, db_session, world):
    assert client.get("/api/health/deep").json() == {"status": "ok"}
    db_session.add(Heartbeat(name="communications", last_run_at="2000-01-01T00:00:00Z"))
    from backend.models import SuperadminAccount
    db_session.add(SuperadminAccount(username="op", phone="+256700000099", name="Op", password_hash="x"))
    db_session.commit()
    sent = []

    async def fake_send(phone, message):
        sent.append(message)
        return True

    assert asyncio.run(monitoring.send_alerts(db_session, fake_send)) == 1
    assert asyncio.run(monitoring.send_alerts(db_session, fake_send)) == 0  # not repeated straight away


def test_published_results_are_cached_and_refreshed_on_change(client, tokens, world, db_session):
    path = f"/api/parent/results/{world['student_a'].id}?term=Term%201&year=2026"
    headers = bearer(tokens["parent_a"])
    first = client.get(path, headers=headers).json()
    hits = cache.hits
    assert client.get(path, headers=headers).json() == first
    assert cache.hits > hits
    mark = db_session.exec(select(StudentMark).where(StudentMark.student_id == world["student_a"].id)).one()
    mark.mark = 91
    db_session.add(mark)
    db_session.commit()
    assert client.get(path, headers=headers).json()["results"][0]["mark"] == 91
    # Another parent is refused even though the answer is now cached.
    assert client.get(path, headers=bearer(tokens["parent_b"])).status_code == 403


def test_branding_cache_is_cleared_when_the_school_changes(client, world, db_session):
    assert client.get("/api/schools/branding?slug=alpha").json()["name"] == "Alpha School"
    school = world["school_a"]
    school.name = "Alpha High"
    db_session.add(school)
    db_session.commit()
    assert client.get("/api/schools/branding?slug=alpha").json()["name"] == "Alpha High"


def test_new_notice_appears_despite_the_cache(client, tokens, world, db_session):
    from backend.models import SchoolFeature
    db_session.add(SchoolFeature(school_id=world["school_a"].id, feature="communications", enabled=True))
    db_session.commit()
    headers = bearer(tokens["parent_a"])
    assert client.get("/api/parent/messages", headers=headers).json()["messages"] == []
    notice = Notice(school_id=world["school_a"].id, audience_type="parent", subject="Hi", body="Body", created_by="1")
    db_session.add(notice)
    db_session.commit()
    db_session.refresh(notice)
    db_session.add(NoticeDelivery(school_id=world["school_a"].id, notice_id=notice.id, recipient_type="parent",
                                  recipient_phone=world["parent_a"], channel="in_app", status="delivered"))
    db_session.commit()
    assert len(client.get("/api/parent/messages", headers=headers).json()["messages"]) == 1


def test_a_broken_cache_falls_back_to_the_loader():
    class Broken(MemoryBackend):
        def get(self, key):
            raise ConnectionError("down")

    broken = Cache(Broken())
    assert broken.fetch("results", 1, "k", 60, lambda: {"v": 1}) == {"v": 1}
    assert broken.failures == 1


def test_large_entries_are_compressed_and_read_back():
    local = Cache(MemoryBackend())
    value = {"rows": ["x" * 40] * 100}
    assert local.fetch("analytics", 1, "big", 60, lambda: value) == value
    assert local.fetch("analytics", 1, "big", 60, lambda: {}) == value


def test_class_list_and_dashboard_totals_refresh_when_students_change(client, tokens, world, db_session):
    from backend.models import Student
    teacher, admin = bearer(tokens["teacher_a"]), bearer(tokens["admin_a"])
    assert len(client.get("/api/teacher/students/S4%20Blue", headers=teacher).json()["students"]) == 2
    assert client.get("/api/admin/dashboard", headers=admin).json()["student_count"] == 2
    db_session.add(Student(school_id=world["school_a"].id, name="New Pupil", class_name="S4 Blue",
                           parent_phone="+256700000050"))
    db_session.commit()
    assert len(client.get("/api/teacher/students/S4%20Blue", headers=teacher).json()["students"]) == 3
    assert client.get("/api/admin/dashboard", headers=admin).json()["student_count"] == 3


def test_queue_check_warns_about_old_jobs(db_session, world):
    from backend.models import ReportJob
    assert monitoring.queue_check(db_session)["status"] == "ok"
    db_session.add(ReportJob(school_id=world["school_a"].id, kind="school", created_at="2000-01-01T00:00:00Z"))
    db_session.commit()
    assert monitoring.queue_check(db_session)["status"] == "warning"


def test_view_as_admin_uses_the_schools_verified_admin_domain(client, tokens, world, db_session):
    from backend.models import SchoolDomain
    path = f"/api/superadmin/schools/{world['school_a'].id}/impersonate"
    headers = bearer(tokens["superadmin"])
    assert client.post(path, headers=headers).json()["admin_app_url"] is None
    domain = SchoolDomain(school_id=world["school_a"].id, domain="admin.alpha.sc.ug", kind="admin",
                          root_domain="alpha.sc.ug", verification_token="t")
    db_session.add(domain)
    db_session.commit()
    assert client.post(path, headers=headers).json()["admin_app_url"] is None  # not verified yet
    domain.verified_at = "2027-01-01T00:00:00"
    db_session.add(domain)
    db_session.commit()
    assert client.post(path, headers=headers).json()["admin_app_url"] == "https://admin.alpha.sc.ug"


def test_operator_manages_school_domains(client, tokens, world):
    path = f"/api/superadmin/schools/{world['school_a'].id}/domains"
    headers = bearer(tokens["superadmin"])
    assert client.get(path, headers=bearer(tokens["admin_a"])).status_code == 403
    assert client.get(path, headers=headers).json()["items"] == []
    saved = client.post(path, headers=headers, json={"root_domain": "alpha.sc.ug"})
    assert saved.status_code == 201
    assert len(saved.json()["dns_records"]["cnames"]) == 4
    other = f"/api/superadmin/schools/{world['school_b'].id}/domains"
    assert client.post(other, headers=headers, json={"root_domain": "alpha.sc.ug"}).status_code == 409
