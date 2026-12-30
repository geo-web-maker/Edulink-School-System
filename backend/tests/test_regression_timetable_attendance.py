"""M06 timetable/cover and M07 attendance: collisions, authority, modes, offline replay, locks."""
import json
from datetime import timedelta

import pytest
from sqlmodel import select

from backend.auth import make_token
from backend.models import GradingProfile, Teacher
from backend.models.modules import AttendanceRegister, ClassTeacher, Period, TimetableSlot
from backend.services.clock import school_today
from backend.services.passwords import hash_password
from .conftest import bearer

CLS = "S4 Blue"


def today():
    return school_today()


@pytest.fixture
def tt(client, db_session, world, tokens):
    """A second teacher plus a Mon-Sat period-1/2 grid owned by teacher_a for S4 Blue."""
    t2 = Teacher(school_id=world["school_a"].id, name="Teacher Gamma", subject="English", phone="+256700000011",
                 can_teach=True, password_hash=hash_password("teacher-pass-123"))
    db_session.add(t2); db_session.commit(); db_session.refresh(t2)
    for n, (s, e) in enumerate([("08:00", "08:40"), ("08:40", "09:20")], 1):
        db_session.add(Period(school_id=world["school_a"].id, number=n, start=s, end=e))
    for day in range(1, 7):
        db_session.add(TimetableSlot(school_id=world["school_a"].id, class_name=CLS, day=day, period=1,
                                     subject="Mathematics", teacher_id=world["teacher_a"].id))
    db_session.commit()
    return {"t2": t2, "t2_tok": make_token(str(t2.id), "teacher", world["school_a"].id),
            "admin": bearer(tokens["admin_a"]), "teacher_a": bearer(tokens["teacher_a"])}


def set_mode(db, school_id, mode):
    db.add(GradingProfile(school_id=school_id, scope_type="school", data_json=json.dumps({"attendance_mode": mode})))
    db.commit()


def roster_entries(world, status="present", absent=()):
    ids = [world["student_a"].id, world["student_a_other"].id]
    return [{"student_id": i, "status": "absent" if i in absent else status} for i in ids]


def save(client, headers, world, cid, **kw):
    body = {"class_name": CLS, "date": today().isoformat(), "period": 1, "client_id": cid,
            "entries": roster_entries(world), **kw}
    return client.post("/api/teacher/attendance/register", headers=headers, json=body)


# ---------- M06 timetable ----------

def test_teacher_double_booking_is_refused(client, world, tt):
    r = client.put("/api/admin/timetable/slot", headers=tt["admin"], json={
        "class_name": "S3 Red", "day": 2, "period": 1, "subject": "Maths", "teacher_id": world["teacher_a"].id})
    assert r.status_code == 409 and "already booked" in r.json()["detail"]


def test_slot_validation_and_cross_school_teacher(client, world, tt):
    base = {"class_name": CLS, "subject": "X"}
    assert client.put("/api/admin/timetable/slot", headers=tt["admin"], json={**base, "day": 7, "period": 1, "teacher_id": tt["t2"].id}).status_code == 400
    assert client.put("/api/admin/timetable/slot", headers=tt["admin"], json={**base, "day": 1, "period": 0, "teacher_id": tt["t2"].id}).status_code == 400
    assert client.put("/api/admin/timetable/slot", headers=tt["admin"], json={**base, "day": 1, "period": 2, "teacher_id": world["teacher_b"].id}).status_code == 404


def test_slot_edit_takes_effect_tomorrow_and_is_audited(client, world, tt):
    r = client.put("/api/admin/timetable/slot", headers=tt["admin"], json={
        "class_name": CLS, "day": 1, "period": 1, "subject": "English", "teacher_id": tt["t2"].id})
    assert r.status_code == 200
    assert r.json()["effective_from"] == (today() + timedelta(days=1)).isoformat()
    actions = [a["action"] for a in client.get("/api/admin/audit", headers=tt["admin"]).json()["audit"]]
    assert "timetable.slot.updated" in actions


def test_timetable_frozen_once_todays_register_exists(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    wd = today().isoweekday()
    if wd == 7: pytest.skip("Sunday has no timetable day")
    assert save(client, tt["teacher_a"], world, "client-freeze-1").status_code == 200
    r = client.put("/api/admin/timetable/slot", headers=tt["admin"], json={
        "class_name": CLS, "day": wd, "period": 1, "subject": "English", "teacher_id": tt["t2"].id})
    assert r.status_code == 409 and "frozen" in r.json()["detail"]
    slot = db_session.exec(select(TimetableSlot).where(TimetableSlot.day == wd, TimetableSlot.class_name == CLS)).first()
    assert client.delete(f"/api/admin/timetable/slot/{slot.id}", headers=tt["admin"]).status_code == 409


def test_period_validation_replaces_set(client, tt):
    bad = client.put("/api/admin/periods", headers=tt["admin"], json=[{"number": 1, "start": "09:00", "end": "08:00"}])
    assert bad.status_code == 400
    ok = client.put("/api/admin/periods", headers=tt["admin"], json=[{"number": 1, "start": "08:00", "end": "08:30"}])
    assert ok.status_code == 200
    assert len(client.get("/api/admin/periods", headers=tt["admin"]).json()["periods"]) == 1


def test_snapshot_etag_and_304(client, tt):
    first = client.get("/api/teacher/timetable/snapshot", headers=tt["teacher_a"])
    assert first.status_code == 200 and first.headers["etag"]
    again = client.get("/api/teacher/timetable/snapshot", headers={**tt["teacher_a"], "If-None-Match": first.headers["etag"]})
    assert again.status_code == 304


def test_cover_request_idempotent_and_original_teacher_must_respond(client, world, tt):
    body = {"date": today().isoformat(), "period": 1, "class_name": CLS,
            "original_teacher_id": world["teacher_a"].id, "client_id": "cover-0001"}
    h2 = bearer(tt["t2_tok"])
    a = client.post("/api/teacher/cover-requests", headers=h2, json=body).json()["request"]
    b = client.post("/api/teacher/cover-requests", headers=h2, json=body).json()["request"]
    assert a["id"] == b["id"] and a["status"] == "requested"
    # only the original teacher can accept; the requester cannot approve themselves
    assert client.post(f"/api/teacher/cover-requests/{a['id']}/respond", headers=h2, json={"accept": True}).status_code == 404
    r = client.post(f"/api/teacher/cover-requests/{a['id']}/respond", headers=tt["teacher_a"], json={"accept": True})
    assert r.json()["request"]["status"] == "accepted"


def test_admin_cover_resolve_rules(client, world, tt):
    body = {"date": today().isoformat(), "period": 1, "class_name": CLS, "original_teacher_id": world["teacher_a"].id,
            "covering_teacher_id": tt["t2"].id}
    rid = client.post("/api/admin/cover-requests", headers=tt["admin"], json=body).json()["request"]["id"]
    assert client.post(f"/api/admin/cover-requests/{rid}/resolve", headers=tt["admin"], json={"action": "nuke"}).status_code == 400
    assert client.post(f"/api/admin/cover-requests/{rid}/resolve", headers=tt["admin"], json={"action": "confirm", "winner_id": 9999}).status_code == 400
    ok = client.post(f"/api/admin/cover-requests/{rid}/resolve", headers=tt["admin"], json={"action": "cancel"})
    assert ok.json()["request"]["status"] == "cancelled"
    bad_date = {**body, "date": "31-12-2026"}
    assert client.post("/api/admin/cover-requests", headers=tt["admin"], json=bad_date).status_code == 400


def test_cover_cannot_reference_teacher_of_another_school(client, world, tt):
    body = {"date": today().isoformat(), "period": 1, "class_name": CLS, "original_teacher_id": world["teacher_b"].id,
            "covering_teacher_id": tt["t2"].id}
    assert client.post("/api/admin/cover-requests", headers=tt["admin"], json=body).status_code == 404


# ---------- M07 attendance ----------

def test_only_timetabled_teacher_may_record_period(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    if today().isoweekday() == 7: pytest.skip("Sunday")
    r = save(client, bearer(tt["t2_tok"]), world, "client-auth-1")
    assert r.status_code == 403
    assert save(client, tt["teacher_a"], world, "client-auth-2").json()["status"] == "accepted"


def test_declared_cover_is_accepted_but_flagged_unconfirmed(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    if today().isoweekday() == 7: pytest.skip("Sunday")
    h2 = bearer(tt["t2_tok"])
    d = client.post("/api/teacher/cover-requests/declare", headers=h2, json={
        "date": today().isoformat(), "period": 1, "class_name": CLS,
        "original_teacher_id": world["teacher_a"].id}).json()
    assert d["authority_state"] == "unconfirmed"
    assert save(client, h2, world, "client-cover-1").json()["status"] == "accepted_unconfirmed"


def test_future_stale_and_invalid_inputs(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    ta = tt["teacher_a"]
    assert save(client, ta, world, "c-fut-0001", date=(today() + timedelta(days=1)).isoformat()).status_code == 400
    assert save(client, ta, world, "c-old-0001", date=(today() - timedelta(days=30)).isoformat()).status_code == 403
    assert save(client, ta, world, "c-bad-0001", date="not-a-date").status_code == 400
    if today().isoweekday() == 7: return
    bad_status = [{"student_id": world["student_a"].id, "status": "dancing"}]
    assert save(client, ta, world, "c-st-00001", entries=bad_status).status_code == 400
    foreign = [{"student_id": world["student_b"].id, "status": "present"}]
    assert save(client, ta, world, "c-fo-00001", entries=foreign).status_code == 400


def test_offline_replay_same_client_id_returns_same_result_without_duplicates(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    if today().isoweekday() == 7: pytest.skip("Sunday")
    a = save(client, tt["teacher_a"], world, "client-replay-1").json()
    b = save(client, tt["teacher_a"], world, "client-replay-1").json()
    assert a == b
    assert len(db_session.exec(select(AttendanceRegister)).all()) == 1


def test_offline_version_conflict_preserves_both_versions_for_admin(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    wd = today().isoweekday()
    if wd == 7: pytest.skip("Sunday")
    assert save(client, tt["teacher_a"], world, "client-ver-001").json()["version"] == 1
    # online edit bumps the version to 2
    assert save(client, tt["teacher_a"], world, "client-ver-002", base_version=1).json()["version"] == 2
    stale = save(client, tt["teacher_a"], world, "client-ver-003", base_version=1,
                 entries=roster_entries(world, absent=(world["student_a"].id,))).json()
    assert stale["status"] == "correction_created"
    items = client.get("/api/admin/attendance/corrections", headers=tt["admin"]).json()["corrections"]
    assert items and items[0]["kind"] == "conflict" and "server" in items[0]["versions"] and "client" in items[0]["versions"]
    cid = items[0]["id"]
    assert client.post(f"/api/admin/attendance/corrections/{cid}/resolve", headers=tt["admin"], json={"action": "approve"}).status_code == 400
    ok = client.post(f"/api/admin/attendance/corrections/{cid}/resolve", headers=tt["admin"], json={"action": "approve", "choose": "b"})
    assert ok.json()["status"] == "approved"


def test_midday_flag_when_absent_after_being_present_earlier(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    wd = today().isoweekday()
    if wd == 7: pytest.skip("Sunday")
    db_session.add(TimetableSlot(school_id=world["school_a"].id, class_name=CLS, day=wd, period=2,
                                 subject="Maths", teacher_id=world["teacher_a"].id)); db_session.commit()
    save(client, tt["teacher_a"], world, "client-mid-001")
    r = save(client, tt["teacher_a"], world, "client-mid-002", period=2,
             entries=roster_entries(world, absent=(world["student_a"].id,)))
    assert r.status_code == 200
    ov = client.get("/api/admin/attendance/overview", headers=tt["admin"]).json()
    assert ov["flagged_midday"] == 1 and ov["register_count"] == 2


def test_first_teacher_mode_locks_register_and_requires_admin_correction(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "first_teacher")
    if today().isoweekday() == 7: pytest.skip("Sunday")
    r = save(client, tt["teacher_a"], world, "client-first-1", period=None).json()
    assert r["locked"] is True
    again = save(client, tt["teacher_a"], world, "client-first-2", period=None)
    assert again.status_code == 409
    corr = client.post("/api/teacher/attendance/corrections", headers=tt["teacher_a"], json={
        "register_id": r["register_id"], "reason": "marked wrong child", "proposed": {}})
    assert corr.status_code == 200
    # another teacher cannot read the locked register context
    ctx = client.get("/api/teacher/attendance/context", headers=bearer(tt["t2_tok"]),
                     params={"class_name": CLS, "date": today().isoformat()}).json()
    assert ctx["roster"] == []


def test_class_teacher_mode_only_assigned_teacher(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "class_teacher")
    db_session.add(ClassTeacher(school_id=world["school_a"].id, class_name=CLS, teacher_id=tt["t2"].id)); db_session.commit()
    assert save(client, tt["teacher_a"], world, "client-ct-0001", period=None).status_code == 403
    assert save(client, bearer(tt["t2_tok"]), world, "client-ct-0002", period=None).status_code == 200


def test_correction_requires_locked_register_and_same_school(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    if today().isoweekday() == 7: pytest.skip("Sunday")
    rid = save(client, tt["teacher_a"], world, "client-corr-01").json()["register_id"]
    assert client.post("/api/teacher/attendance/corrections", headers=tt["teacher_a"],
                       json={"register_id": rid, "reason": "x", "proposed": {}}).status_code == 400
    assert client.post("/api/teacher/attendance/corrections", headers=bearer(make_token(str(world["teacher_b"].id), "teacher", world["school_b"].id)),
                       json={"register_id": rid, "reason": "x", "proposed": {}}).status_code in (404, 402, 403)


def test_chronic_absentees_threshold(client, db_session, world, tt):
    set_mode(db_session, world["school_a"].id, "per_period")
    wd = today().isoweekday()
    if wd == 7: pytest.skip("Sunday")
    save(client, tt["teacher_a"], world, "client-chr-001", entries=roster_entries(world, absent=(world["student_a"].id,)))
    rows = client.get("/api/admin/attendance/chronic", headers=tt["admin"]).json()["students"]
    assert [r["student_id"] for r in rows] == [world["student_a"].id] and rows[0]["rate_percent"] == 0
