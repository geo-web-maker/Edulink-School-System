from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select

from ..auth import require_role, scoped_school_id
from ..database import get_session
from ..models import ResultsRelease, School, Student, StudentMark, SubjectSubmission
from ..services.grading_engine import band_for_percent, resolve_scheme_for_class
from ..services.pdf import render_report_card_pdf

router = APIRouter(prefix="/api/parent", tags=["parent"])


@router.get("/children")
def get_children(payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    students = db.exec(
        select(Student).where(Student.parent_phone == payload["sub"], Student.school_id == school_id)
    ).all()
    school = db.get(School, school_id)
    return {"children": [s.model_dump() for s in students], "school": school.model_dump()}


def _compute_results(db: Session, school_id: int, student_id: int, term: str, year: int) -> dict:
    """Shared by the JSON endpoint and the PDF endpoint below -- same
    query/grading logic, rendered differently. Guide-driven fix: grade is
    now looked up from the student's school+class's real GradingScheme/
    GradeBand rows (services/grading_engine.resolve_scheme_for_class),
    not hardcoded A>=80/B>=65/C>=50/D thresholds -- those were wrong the
    moment a school customized its scheme, or wasn't O-level at all."""
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=403)
    release = db.exec(
        select(ResultsRelease).where(
            ResultsRelease.school_id == school_id,
            ResultsRelease.class_name == student.class_name,
            ResultsRelease.term == term,
            ResultsRelease.year == year,
            ResultsRelease.published == True,  # noqa: E712
        )
    ).first()
    if not release:
        return {"published": False, "results": [], "student": student}

    scheme = resolve_scheme_for_class(db, school_id, student.class_name)

    submissions = db.exec(
        select(SubjectSubmission).where(
            SubjectSubmission.school_id == school_id,
            SubjectSubmission.class_name == student.class_name,
            SubjectSubmission.term == term,
            SubjectSubmission.year == year,
            SubjectSubmission.status == "approved",
        )
    ).all()
    results = []
    for sub in submissions:
        mark = db.exec(
            select(StudentMark).where(
                StudentMark.submission_id == sub.id, StudentMark.student_id == student_id
            )
        ).first()
        if mark:
            pct = round((mark.mark / mark.out_of) * 100)
            grade = None
            if scheme:
                band = band_for_percent(db, scheme.id, pct)
                grade = band.label if band else None
            results.append(
                {
                    "subject": sub.subject,
                    "mark": mark.mark,
                    "out_of": mark.out_of,
                    "grade": grade or "-",
                    "percent": pct,
                    "comment": sub.teacher_comment,
                }
            )
    all_marks = [r["mark"] for r in results]
    avg = round(sum(all_marks) / len(all_marks)) if all_marks else 0
    return {
        "published": True,
        "student": student,
        "results": results,
        "average": avg,
        "term": term,
        "year": year,
    }


@router.get("/results/{student_id}")
def get_results(
    student_id: int,
    term: str = "Term 1",
    year: int = None,
    payload=Depends(require_role("parent")),
    db: Session = Depends(get_session),
):
    school_id = scoped_school_id(payload)
    year = year or datetime.now().year
    data = _compute_results(db, school_id, student_id, term, year)
    data["student"] = data["student"].model_dump()
    return data


@router.get("/results/{student_id}/pdf")
def get_results_pdf(
    student_id: int,
    term: str = "Term 1",
    year: int = None,
    payload=Depends(require_role("parent")),
    db: Session = Depends(get_session),
):
    """Server-rendered report card (guide-driven addition). Reuses the
    same (now-fixed) grading logic as the JSON endpoint -- just rendered
    to PDF via services/pdf.py instead of JSON."""
    school_id = scoped_school_id(payload)
    year = year or datetime.now().year
    data = _compute_results(db, school_id, student_id, term, year)
    if not data["published"]:
        raise HTTPException(status_code=404, detail="Results not yet released")
    school = db.get(School, school_id)
    pdf_bytes = render_report_card_pdf({
        "school": school,
        "student": data["student"],
        "results": data["results"],
        "average": data["average"],
        "term": data["term"],
        "year": data["year"],
    })
    filename = f"{data['student'].name.replace(' ', '_')}_{term}_{year}_report_card.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/fees/{student_id}")
def get_fees(student_id: int, payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=403)
    # TODO: fee data is still hardcoded, same as the pre-overhaul build --
    # not in scope for this pass (the guide doesn't specify a fees data
    # model). Wire to a real FeeInvoice table when that's prioritized.
    return {
        "student": student.model_dump(),
        "breakdown": [
            {"item": "Tuition - Term 2", "amount": 650000},
            {"item": "Transport", "amount": 100000},
            {"item": "Lunch", "amount": 80000},
        ],
        "paid": 380000,
        "total": 830000,
        "balance": 450000,
        "due_date": "3 May 2026",
    }
