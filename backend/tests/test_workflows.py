
from backend.models import SuperadminAccount, Teacher
from backend.services.passwords import hash_password
from backend.tests.conftest import bearer, latest_otp


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}



def test_teacher_lists_only_students_in_their_school(client, world, tokens):
    response = client.get("/api/teacher/students/S4 Blue", headers=bearer(tokens["teacher_a"]))
    assert response.status_code == 200
    names = {row["name"] for row in response.json()["students"]}
    assert "Aisha Nakato" in names
    assert "Diana Akello" not in names


def test_admin_dashboard(client, tokens):
    response = client.get("/api/admin/dashboard", headers=bearer(tokens["admin_a"]))
    assert response.status_code == 200
    assert response.json()["student_count"] >= 1


def test_admin_lists_submission_queue(client, db_session, world, tokens):
    submission = world["submission_a"]
    submission.status = "submitted"
    db_session.add(submission)
    db_session.commit()
    response = client.get("/api/admin/submissions", headers=bearer(tokens["admin_a"]))
    assert response.status_code == 200
    assert any(row["id"] == submission.id for row in response.json()["submissions"])


def test_admin_creates_student(client, world, tokens):
    response = client.post(
        "/api/admin/students",
        headers=bearer(tokens["admin_a"]),
        json={"name": "New Student", "class_name": "S4 Blue", "parent_phone": "+256700000066"},
    )
    assert response.status_code == 200
    assert response.json()["student"]["name"] == "New Student"


def test_admin_creates_teacher(client, tokens):
    response = client.post(
        "/api/admin/teachers",
        headers=bearer(tokens["admin_a"]),
        json={"name": "New Teacher", "subject": "Chemistry", "phone": "+256700000067"},
    )
    assert response.status_code == 200
    assert response.json()["teacher"]["name"] == "New Teacher"


def test_grading_endpoint_uses_school_scheme(client, world, tokens):
    response = client.post(
        "/api/admin/grading-schemes/grade",
        headers=bearer(tokens["admin_a"]),
        json={"scheme_id": world["scheme"].id, "component_scores": {"CA": 70, "exam": 80}},
    )
    assert response.status_code == 200
    assert response.json()["percent"] == 78.0
    assert response.json()["label"] == "B"


def test_uneb_completeness_endpoint(client, tokens):
    response = client.get(
        "/api/admin/uneb/completeness",
        headers=bearer(tokens["admin_a"]),
        params={"class_name": "S4 Blue", "subject": "Mathematics", "term": "Term 1", "year": 2026},
    )
    assert response.status_code == 200
    assert response.json()["incomplete_count"] >= 1


def test_uneb_template_fingerprint_endpoint(client, tokens):
    response = client.post(
        "/api/admin/uneb/template/identify",
        headers=bearer(tokens["admin_a"]),
        json={"sheet_name": "S", "headers": ["Candidate No", "Name", "Maths"]},
    )
    assert response.status_code == 200
    assert response.json().get("fingerprint")


def test_parent_downloads_own_published_results_pdf(client, world, tokens):
    response = client.get(
        f"/api/parent/results/{world['student_a'].id}/pdf",
        headers=bearer(tokens["parent_a"]),
        params={"term": "Term 1", "year": 2026},
    )
    # PDF rendering depends on the system's WeasyPrint libraries. A missing
    # library is surfaced as a server error and recorded as an environment
    # blocker rather than being mistaken for an authorization failure.
    assert response.status_code == 200
    assert response.headers.get("content-type", "").startswith("application/pdf")


def test_superadmin_lists_schools(client, tokens):
    response = client.get("/api/superadmin/schools", headers=bearer(tokens["superadmin"]))
    assert response.status_code == 200
    assert len(response.json()["schools"]) >= 2

def test_teacher_password_and_otp_login_flow(client, db_session, world):
    teacher = world["teacher_a"]
    first = client.post(
        "/api/teacher/login",
        json={"phone": teacher.phone, "password": "teacher-pass-123", "school_id": world["school_a"].id},
    )
    assert first.status_code == 200
    assert "pending_token" in first.json()
    verified = client.post(
        "/api/teacher/verify-2fa",
        json={"pending_token": first.json()["pending_token"], "otp": latest_otp(db_session, teacher.phone)},
    )
    assert verified.status_code == 200
    assert "token" in verified.json()


def test_wrong_teacher_password_is_rejected(client, world):
    response = client.post(
        "/api/teacher/login",
        json={"phone": world["teacher_a"].phone, "password": "wrong-password", "school_id": world["school_a"].id},
    )
    assert response.status_code == 401


def test_teacher_marks_submission_and_optimistic_lock_409(client, world, tokens):
    body = {
        "class_name": "S4 Blue",
        "term": "Term 2",
        "year": 2026,
        "marks": [{"student_id": world["student_a"].id, "mark": 70}],
    }
    first = client.post("/api/teacher/submit-marks", headers=bearer(tokens["teacher_a"]), json=body)
    assert first.status_code == 200
    stale = client.post(
        "/api/teacher/submit-marks",
        headers=bearer(tokens["teacher_a"]),
        json={**body, "base_version": 99},
    )
    assert stale.status_code == 409


def test_admin_approves_submission_and_releases_results(client, world, tokens):
    approved = client.post(
        f"/api/admin/submissions/{world['submission_a'].id}/approve",
        headers=bearer(tokens["admin_a"]),
    )
    assert approved.status_code == 200
    released = client.post(
        "/api/admin/results/release",
        headers=bearer(tokens["admin_a"]),
        json={"class_name": "S4 Blue", "term": "Term 1", "year": 2026},
    )
    assert released.status_code == 200


def test_parent_otp_login_and_children(client, db_session, world):
    phone = world["parent_a"]
    requested = client.post(
        "/api/parent/request-otp",
        json={"phone": phone, "school_id": world["school_a"].id},
    )
    assert requested.status_code == 200
    verified = client.post(
        "/api/parent/verify-otp",
        json={"phone": phone, "school_id": world["school_a"].id, "otp": latest_otp(db_session, phone, "parent_login")},
    )
    assert verified.status_code == 200
    children = client.get("/api/parent/children", headers=bearer(verified.json()["token"]))
    assert children.status_code == 200
    assert [child["id"] for child in children.json()["children"]] == [world["student_a"].id]


def test_superadmin_login_and_school_enrollment(client, db_session, world):
    account = SuperadminAccount(
        username="root",
        phone="+256700000099",
        password_hash=hash_password("superadmin-pass-123"),
        name="Root Admin",
    )
    db_session.add(account)
    db_session.commit()
    first = client.post("/api/superadmin/login", json={"username": "root", "password": "superadmin-pass-123"})
    assert first.status_code == 200
    second = client.post(
        "/api/superadmin/verify-2fa",
        json={"pending_token": first.json()["pending_token"], "otp": latest_otp(db_session, account.phone)},
    )
    assert second.status_code == 200
    enrolled = client.post(
        "/api/superadmin/schools",
        headers=bearer(second.json()["token"]),
        json={
            "name": "Gamma School",
            "location": "Mbarara",
            "level": "secondary",
            "offers_o_level": True,
            "offers_a_level": False,
            "admin_name": "Gamma Admin",
            "admin_phone": "+256700000088",
            "district": "Mbarara",
        },
    )
    assert enrolled.status_code == 200
    assert enrolled.json()["school"]["slug"] == "gamma-school"


def test_forgot_password_unknown_and_known_phone_responses_match(client, world):
    known = client.post(
        "/api/teacher/forgot-password",
        json={"phone": world["teacher_a"].phone, "school_id": world["school_a"].id},
    )
    unknown = client.post(
        "/api/teacher/forgot-password",
        json={"phone": "+256799999999", "school_id": world["school_a"].id},
    )
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()


def test_first_login_requires_password_change_then_regular_login(client, db_session, world):
    teacher = Teacher(
        school_id=world["school_a"].id,
        name="New Teacher",
        subject="Physics",
        phone="+256700000055",
        can_teach=True, is_admin=False,
        password_hash=hash_password("temporary-password"),
        must_change_password=True,
    )
    db_session.add(teacher)
    db_session.commit()

    login = client.post(
        "/api/teacher/login",
        json={"phone": teacher.phone, "password": "temporary-password", "school_id": world["school_a"].id},
    )
    step2 = client.post(
        "/api/teacher/verify-2fa",
        json={"pending_token": login.json()["pending_token"], "otp": latest_otp(db_session, teacher.phone)},
    )
    assert step2.status_code == 200
    assert step2.json()["requires_password_change"] is True

    changed = client.post(
        "/api/teacher/set-new-password",
        json={"change_token": step2.json()["change_token"], "new_password": "new-password-456"},
    )
    assert changed.status_code == 200

    relogin = client.post(
        "/api/teacher/login",
        json={"phone": teacher.phone, "password": "new-password-456", "school_id": world["school_a"].id},
    )
    verified = client.post(
        "/api/teacher/verify-2fa",
        json={"pending_token": relogin.json()["pending_token"], "otp": latest_otp(db_session, teacher.phone)},
    )
    assert verified.status_code == 200
    assert "token" in verified.json()


def test_forgot_password_reset_then_login(client, db_session, world):
    phone = world["teacher_a"].phone
    requested = client.post(
        "/api/teacher/forgot-password",
        json={"phone": phone, "school_id": world["school_a"].id},
    )
    assert requested.status_code == 200
    reset = client.post(
        "/api/teacher/reset-password",
        json={
            "phone": phone,
            "school_id": world["school_a"].id,
            "otp": latest_otp(db_session, phone, "reset"),
            "new_password": "reset-password-789",
        },
    )
    assert reset.status_code == 200
    login = client.post(
        "/api/teacher/login",
        json={"phone": phone, "password": "reset-password-789", "school_id": world["school_a"].id},
    )
    assert login.status_code == 200


def test_production_create_teacher_response_does_not_expose_temp_password(client, world, tokens):
    response = client.post(
        "/api/admin/teachers",
        headers=bearer(tokens["admin_a"]),
        json={"name": "Prod Teacher", "subject": "Chemistry", "phone": "+256700000077"},
    )
    assert response.status_code == 200
    assert "dev_temp_password" not in response.json()


def test_development_create_teacher_response_exposes_temp_password_only_in_dev(client, world, tokens, monkeypatch):
    import backend.config as config

    monkeypatch.setattr(config, "ENVIRONMENT", "development")
    response = client.post(
        "/api/admin/teachers",
        headers=bearer(tokens["admin_a"]),
        json={"name": "Dev Teacher", "subject": "Chemistry", "phone": "+256700000078"},
    )
    assert response.status_code == 200
    assert response.json().get("dev_temp_password")


def test_short_reset_password_is_rejected(client, world):
    response = client.post(
        "/api/teacher/reset-password",
        json={
            "phone": world["teacher_a"].phone,
            "school_id": world["school_a"].id,
            "otp": "000000",
            "new_password": "short",
        },
    )
    assert response.status_code == 400
