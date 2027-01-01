from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..database import get_session
from ..models import GradeBand, GradingComponent, GradingScheme, School, SchoolDatabase, Student, SuperadminAccount, Teacher, TeacherSubjectAssignment
from ..models.grading import default_o_level_bands
from ..services.passwords import hash_password

router = APIRouter(prefix="/api/dev", tags=["dev"])

# Dev-only fixed credentials -- printed back in the seed response so
# there's no hunting through code to find them. Never used outside
# this seed route.
DEV_TEACHER_PASSWORD = "teacher-pass-123"
DEV_ADMIN_PASSWORD = "admin-pass-123"
DEV_SUPERADMIN_PASSWORD = "superadmin-pass-123"


@router.post("/seed")
def seed(db: Session = Depends(get_session)):
    if db.exec(select(SchoolDatabase)).first():
        raise HTTPException(status_code=400, detail="The seed only works before any school has its own database")
    school = School(name="Greenhill Secondary School", location="Kampala", plan="standard", level="secondary", offers_o_level=True)
    db.add(school)
    db.commit()
    db.refresh(school)

    students = [
        Student(school_id=school.id, name="Aisha Nakato", class_name="S4 Blue", parent_phone="+256700000001", uneb_index_number="U0123/001"),
        Student(school_id=school.id, name="Brian Opolot", class_name="S4 Blue", parent_phone="+256700000002", uneb_index_number="U0123/002"),
        Student(school_id=school.id, name="Diana Akello", class_name="S4 Blue", parent_phone="+256700000003", uneb_index_number="U0123/003"),
    ]
    for s in students:
        db.add(s)

    teacher = Teacher(
        school_id=school.id, name="Ms. Nakato", subject="Mathematics", phone="+256700000010",
        can_teach=True, is_admin=False, password_hash=hash_password(DEV_TEACHER_PASSWORD),
    )
    db.add(teacher)
    admin = Teacher(
        school_id=school.id, name="Mr. Byarugaba", subject="Administration", phone="+256700000020",
        can_teach=False, is_admin=True, is_staff=True, is_owner=True,  # M12: first admin is the owner
        password_hash=hash_password(DEV_ADMIN_PASSWORD),
    )
    db.add(admin)
    db.commit()
    db.refresh(teacher)
    # M04: marks/class access is scoped by explicit assignment rows.
    db.add(TeacherSubjectAssignment(
        school_id=school.id, teacher_id=teacher.id, subject="Mathematics", class_name="S4 Blue",
    ))
    db.commit()

    # Also seed a superadmin account directly (bypassing /bootstrap,
    # which is the real gated entry point) so this route is a complete
    # "click around and try everything" dev fixture, including the
    # superadmin 2FA flow.
    if not db.exec(select(SuperadminAccount).where(SuperadminAccount.username == "superadmin")).first():
        db.add(SuperadminAccount(
            username="superadmin", phone="+256700000099", name="Dev Superadmin",
            password_hash=hash_password(DEV_SUPERADMIN_PASSWORD),
        ))
        db.commit()

    scheme = GradingScheme(school_id=school.id, name="O-level", level="o_level", outcome_type="letter")
    db.add(scheme)
    db.commit()
    db.refresh(scheme)
    db.add(GradingComponent(scheme_id=scheme.id, name="CA", weight_percent=20, sort_order=0))
    db.add(GradingComponent(scheme_id=scheme.id, name="exam", weight_percent=80, sort_order=1))
    db.add(GradingComponent(scheme_id=scheme.id, name="project_work", weight_percent=0, standalone=True, sort_order=2))
    for band in default_o_level_bands():
        db.add(GradeBand(scheme_id=scheme.id, **band))
    db.commit()

    return {
        "school_id": school.id,
        "grading_scheme_id": scheme.id,
        "message": "Seeded",
        "dev_logins": {
            "teacher": {"phone": "+256700000010", "password": DEV_TEACHER_PASSWORD, "school_id": school.id},
            "admin": {"phone": "+256700000020", "password": DEV_ADMIN_PASSWORD, "school_id": school.id},
            "superadmin": {"username": "superadmin", "password": DEV_SUPERADMIN_PASSWORD},
        },
    }
