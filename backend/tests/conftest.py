"""Isolated FastAPI/SQLite fixtures for backend tests."""
import os

# The test app must behave like production for startup and route-registration
# checks. Schema creation is handled explicitly by the temporary test engine.
os.environ["ENVIRONMENT"] = "production"
os.environ["AUTO_MIGRATE"] = "false"
os.environ["SECRET_KEY"] = "edulink-test-secret-not-for-production"
os.environ["DATABASE_URL"] = "sqlite:///./edulink-tests-unused.db"
os.environ.pop("EGOSMS_USERNAME", None)
os.environ.pop("EGOSMS_PASSWORD", None)

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from backend.auth import make_token
from backend.database import get_session
from backend import config
from backend.main import app
from backend.models import (
    GradeBand,
    GradingComponent,
    GradingScheme,
    ResultsRelease,
    School,
    Student,
    StudentMark,
    SubjectSubmission,
    Teacher,
    TeacherSubjectAssignment,
    OTPStore,
)
from backend.services.passwords import hash_password


@pytest.fixture(autouse=True)
def legacy_test_host_mode(monkeypatch):
    monkeypatch.setattr(config, "DOMAIN_TENANCY_ENFORCED", False)


SMS_OUTBOX: list = []


@pytest.fixture(autouse=True)
def fake_sms_provider(monkeypatch):
    """Replace the EgoSMS provider call with an in-memory outbox.

    The real service deliberately refuses to fake delivery outside development,
    so tests that exercise OTP / temp-password flows need a provider double.
    Tests that want the unconfigured-provider behaviour can undo this patch.
    """
    SMS_OUTBOX.clear()

    async def _fake(phone: str, message: str) -> bool:
        SMS_OUTBOX.append((phone, message))
        return True

    import importlib
    for mod in (
        "backend.services.notifications",
        "backend.services.otp",
        "backend.routers.superadmin",
        "backend.routers.admin",
        "backend.routers.teacher_management",
        "backend.routers.staff_access",
        "backend.workers.subscription_notices_worker",
    ):
        monkeypatch.setattr(importlib.import_module(mod), "send_sms", _fake, raising=False)
    yield SMS_OUTBOX


@pytest.fixture(autouse=True)
def fresh_cache_and_metrics():
    """Each test has its own database, so nothing cached may carry over."""
    from backend.services import metrics
    from backend.services.cache import cache
    cache.clear()
    metrics.reset()
    yield
    cache.clear()


@pytest.fixture
def test_engine(tmp_path):
    """Create an isolated, temporary SQLite database for this test."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'edulink-test.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(test_engine):
    with Session(test_engine) as session:
        yield session


@pytest.fixture
def client(test_engine):
    def override_session():
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.state.tenant_engine = test_engine
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    if hasattr(app.state, "tenant_engine"):
        del app.state.tenant_engine


@pytest.fixture
def world(db_session):
    school_a = School(name="Alpha School", location="Kampala", slug="alpha")
    school_b = School(name="Beta School", location="Gulu", slug="beta")
    db_session.add_all([school_a, school_b])
    db_session.commit()
    db_session.refresh(school_a)
    db_session.refresh(school_b)

    parent_a = "+256700000001"
    parent_b = "+256700000002"
    student_a = Student(
        school_id=school_a.id,
        name="Aisha Nakato",
        class_name="S4 Blue",
        parent_phone=parent_a,
        uneb_index_number="U001/001",
    )
    student_a_other = Student(
        school_id=school_a.id,
        name="Brian Opolot",
        class_name="S4 Blue",
        parent_phone=parent_b,
        uneb_index_number="U001/002",
    )
    student_b = Student(
        school_id=school_b.id,
        name="Diana Akello",
        class_name="S4 Blue",
        parent_phone="+256700000003",
        uneb_index_number="U002/001",
    )
    teacher_a = Teacher(
        school_id=school_a.id,
        name="Teacher Alpha",
        subject="Mathematics",
        phone="+256700000010",
        can_teach=True, is_admin=False,
        password_hash=hash_password("teacher-pass-123"),
    )
    admin_a = Teacher(
        school_id=school_a.id,
        name="Admin Alpha",
        subject="Administration",
        phone="+256700000020",
        can_teach=False, is_admin=True, is_staff=True, is_owner=True,
        password_hash=hash_password("admin-pass-123"),
    )
    teacher_b = Teacher(
        school_id=school_b.id,
        name="Teacher Beta",
        subject="Physics",
        phone="+256700000030",
        can_teach=True, is_admin=False,
        password_hash=hash_password("teacher-pass-123"),
    )
    admin_b = Teacher(
        school_id=school_b.id,
        name="Admin Beta",
        subject="Administration",
        phone="+256700000040",
        can_teach=False, is_admin=True, is_staff=True, is_owner=True,
        password_hash=hash_password("admin-pass-123"),
    )
    db_session.add_all([
        student_a, student_a_other, student_b,
        teacher_a, admin_a, teacher_b, admin_b,
    ])
    db_session.commit()
    for obj in (student_a, student_a_other, student_b, teacher_a, admin_a, teacher_b, admin_b):
        db_session.refresh(obj)

    scheme = GradingScheme(
        school_id=school_a.id,
        name="O-level",
        level="o_level",
        outcome_type="letter",
    )
    db_session.add(scheme)
    db_session.commit()
    db_session.refresh(scheme)
    db_session.add_all([
        GradingComponent(scheme_id=scheme.id, name="CA", weight_percent=20, sort_order=0),
        GradingComponent(scheme_id=scheme.id, name="exam", weight_percent=80, sort_order=1),
        GradingComponent(scheme_id=scheme.id, name="project_work", weight_percent=0, standalone=True, sort_order=2),
        GradeBand(scheme_id=scheme.id, label="A", min_percent=80, max_percent=100),
        GradeBand(scheme_id=scheme.id, label="B", min_percent=65, max_percent=79.99),
        GradeBand(scheme_id=scheme.id, label="C", min_percent=50, max_percent=64.99),
        GradeBand(scheme_id=scheme.id, label="D", min_percent=35, max_percent=49.99),
        GradeBand(scheme_id=scheme.id, label="E", min_percent=0, max_percent=34.99),
    ])
    db_session.commit()

    # M04: marks/class access is scoped by explicit assignment rows.
    db_session.add_all([
        TeacherSubjectAssignment(
            school_id=school_a.id, teacher_id=teacher_a.id,
            subject="Mathematics", class_name="S4 Blue",
        ),
        TeacherSubjectAssignment(
            school_id=school_b.id, teacher_id=teacher_b.id,
            subject="Physics", class_name="S4 Blue",
        ),
    ])
    db_session.commit()

    submission_a = SubjectSubmission(
        school_id=school_a.id,
        teacher_id=teacher_a.id,
        subject="Mathematics",
        class_name="S4 Blue",
        term="Term 1",
        year=2026,
        status="approved",
        version=1,
    )
    submission_b = SubjectSubmission(
        school_id=school_b.id,
        teacher_id=teacher_b.id,
        subject="Physics",
        class_name="S4 Blue",
        term="Term 1",
        year=2026,
        status="submitted",
        version=1,
    )
    db_session.add_all([submission_a, submission_b])
    db_session.commit()
    db_session.refresh(submission_a)
    db_session.refresh(submission_b)
    db_session.add_all([
        StudentMark(
            submission_id=submission_a.id,
            student_id=student_a.id,
            school_id=school_a.id,
            mark=78,
            out_of=100,
        ),
        StudentMark(
            submission_id=submission_b.id,
            student_id=student_b.id,
            school_id=school_b.id,
            mark=65,
            out_of=100,
        ),
        ResultsRelease(
            school_id=school_a.id,
            class_name="S4 Blue",
            term="Term 1",
            year=2026,
            published=True,
        ),
    ])
    db_session.commit()

    return {
        "school_a": school_a,
        "school_b": school_b,
        "student_a": student_a,
        "student_a_other": student_a_other,
        "student_b": student_b,
        "teacher_a": teacher_a,
        "admin_a": admin_a,
        "teacher_b": teacher_b,
        "admin_b": admin_b,
        "scheme": scheme,
        "submission_a": submission_a,
        "submission_b": submission_b,
        "parent_a": parent_a,
        "parent_b": parent_b,
    }


@pytest.fixture
def tokens(world):
    a = world["school_a"].id
    return {
        "parent_a": make_token(world["parent_a"], "parent", a),
        "parent_b": make_token(world["parent_b"], "parent", a),
        "teacher_a": make_token(str(world["teacher_a"].id), "teacher", a),
        "admin_a": make_token(str(world["admin_a"].id), "admin", a),
        "teacher_b": make_token(str(world["teacher_b"].id), "teacher", world["school_b"].id),
        "superadmin": make_token("test-superadmin", "superadmin", None, {"is_superadmin": True}),
    }


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def latest_otp(db_session, phone: str, purpose: str = "2fa") -> str:
    from sqlmodel import select

    item = db_session.exec(
        select(OTPStore)
        .where(OTPStore.phone == phone, OTPStore.purpose == purpose, OTPStore.used == False)  # noqa: E712
        .order_by(OTPStore.id.desc())
    ).first()
    assert item is not None, f"No unused {purpose} OTP found for {phone}"
    return item.otp
