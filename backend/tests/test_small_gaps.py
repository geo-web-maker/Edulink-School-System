from datetime import date

from backend.auth import make_token
from backend.tests.conftest import bearer


def test_admin_dashboard_hides_module_cards_when_page_is_not_enabled(client, db_session, world):
    from backend.models import StaffPageAccess, SchoolFeature, Teacher

    staff = Teacher(
        school_id=world["school_a"].id,
        name="Limited Admin",
        subject="Administration",
        phone="+256700000088",
        can_teach=False,
        is_admin=True,
        is_staff=True,
        password_hash="unused",
    )
    db_session.add(staff)
    db_session.commit()
    db_session.refresh(staff)
    db_session.add_all([
        StaffPageAccess(school_id=world["school_a"].id, teacher_id=staff.id, page="dashboard", level="view"),
        StaffPageAccess(school_id=world["school_a"].id, teacher_id=staff.id, page="attendance", level="off"),
        StaffPageAccess(school_id=world["school_a"].id, teacher_id=staff.id, page="submissions", level="off"),
        SchoolFeature(school_id=world["school_a"].id, feature="attendance", enabled=True),
        SchoolFeature(school_id=world["school_a"].id, feature="uneb", enabled=True),
    ])
    db_session.commit()

    token = make_token(str(staff.id), "admin", world["school_a"].id)
    response = client.get("/api/admin/dashboard", headers=bearer(token))
    assert response.status_code == 200
    cards = response.json()["cards"]
    assert "missing_registers" not in cards
    assert "open_attendance_corrections" not in cards
    assert "pending_submissions" not in cards
    assert response.json()["pending_review"] == []
    assert response.json()["pending_review_count"] == 0


def test_admin_dashboard_renewal_prompt_is_owner_only(client, db_session, world):
    from backend.models import StaffPageAccess, Teacher

    owner = world["admin_a"]
    owner.is_owner = True
    owner.is_admin = True
    db_session.add(owner)
    school = world["school_a"]
    from backend.services.clock import school_today
    school.access_end = school_today().isoformat()
    db_session.add(school)
    db_session.commit()

    owner_token = make_token(str(owner.id), "admin", school.id)
    owner_response = client.get("/api/admin/dashboard", headers=bearer(owner_token))
    assert owner_response.status_code == 200
    assert "subscription_renewal" in owner_response.json()["cards"]

    staff = Teacher(school_id=school.id, name="Other admin", subject="Admin", phone="+256700000089",
                    can_teach=False, is_admin=True, is_staff=True, password_hash="unused")
    db_session.add(staff)
    db_session.commit()
    db_session.refresh(staff)
    db_session.add(StaffPageAccess(school_id=school.id, teacher_id=staff.id, page="dashboard", level="view"))
    db_session.commit()
    staff_token = make_token(str(staff.id), "admin", school.id)
    staff_response = client.get("/api/admin/dashboard", headers=bearer(staff_token))
    assert staff_response.status_code == 200
    assert "subscription_renewal" not in staff_response.json()["cards"]


def test_subscription_notice_worker_day_calculation():
    from backend.workers.subscription_notices_worker import _days_left

    assert _days_left("2026-12-21", date(2026, 12, 7)) == 14
    assert _days_left("2026-12-21", date(2026, 12, 18)) == 3
    assert _days_left("bad-date", date(2026, 12, 7)) is None


def test_subscription_notice_worker_catches_up_and_prioritizes_three_day_window():
    from backend.workers.subscription_notices_worker import _warning_for_days_left

    assert _warning_for_days_left(14) == 14
    assert _warning_for_days_left(13) == 14  # missed exact 14-day run is recovered
    assert _warning_for_days_left(4) == 14
    assert _warning_for_days_left(3) == 3
    assert _warning_for_days_left(2) == 3  # 3-day window has priority
    assert _warning_for_days_left(0) == 3
    assert _warning_for_days_left(-1) is None
    assert _warning_for_days_left(15) is None


def test_access_map_can_be_loaded_when_dashboard_page_is_off(client, db_session, world):
    from backend.models import StaffPageAccess, Teacher

    staff = Teacher(school_id=world["school_a"].id, name="Restricted Dashboard",
                    subject="Administration", phone="+256700000087", can_teach=False,
                    is_admin=True, is_staff=True, password_hash="unused")
    db_session.add(staff)
    db_session.commit()
    db_session.refresh(staff)
    db_session.add_all([
        StaffPageAccess(school_id=world["school_a"].id, teacher_id=staff.id, page="dashboard", level="off"),
        StaffPageAccess(school_id=world["school_a"].id, teacher_id=staff.id, page="analytics", level="view"),
    ])
    db_session.commit()
    token = make_token(str(staff.id), "admin", world["school_a"].id)

    response = client.get("/api/admin/me/access", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["access"]["dashboard"] == "off"
    assert response.json()["access"]["analytics"] == "view"
