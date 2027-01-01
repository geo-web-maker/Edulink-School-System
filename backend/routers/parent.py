from datetime import datetime
import json

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select

from ..auth import require_role, scoped_school_id
from ..database import get_session
from ..services.clock import school_today
from ..services.cache import cache
from ..models import (ResultsRelease, School, Student, StudentMark, SubjectSubmission, NoticeDelivery, DisciplineEntry)
from ..auth import school_module_enabled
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
    phone = payload["sub"]
    unread = 0
    if school_module_enabled(db, school_id, "communications"):
        unread = len(db.exec(select(NoticeDelivery).where(NoticeDelivery.school_id == school_id,
            NoticeDelivery.recipient_type == "parent", NoticeDelivery.recipient_phone == phone,
            NoticeDelivery.channel == "in_app", NoticeDelivery.read_at == None)).all())  # noqa: E711
    children = []
    current = school_today(); current_term = f"Term {min(3, max(1, (current.month - 1) // 4 + 1))}"
    for student in students:
        item = {"id": student.id, "name": student.name, "class_name": student.class_name, "status": student.status}
        if school_module_enabled(db, school_id, "communications"):
            item["unread_messages"] = unread
        if school_module_enabled(db, school_id, "bursar"):
            # Use the same computed ledger as the parent fees endpoint.
            from .bursar import _balance
            balance = _balance(db, school_id, student, current_term, current.year)
            item["fee_balance_ugx"] = balance["balance_ugx"]
        if school_module_enabled(db, school_id, "discipline"):
            latest = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
                DisciplineEntry.student_id == student.id, DisciplineEntry.parent_visible == True).order_by(DisciplineEntry.date.desc())).first()  # noqa: E712
            if latest:
                item["latest_discipline"] = {"date": latest.date, "category": latest.category, "severity": latest.severity}
        children.append(item)
    return {"children": children, "school": school.model_dump(exclude={"sms_credit_balance"}),
            "unread_message_count": unread}


def _compute_results(db: Session, school_id: int, student_id: int, term: str, year: int, parent_phone: str) -> dict:
    """Shared by the JSON endpoint and the PDF endpoint below -- same
    query/grading logic, rendered differently. Guide-driven fix: grade is
    now looked up from the student's school+class's real GradingScheme/
    GradeBand rows (services/grading_engine.resolve_scheme_for_class),
    not hardcoded A>=80/B>=65/C>=50/D thresholds -- those were wrong the
    moment a school customized its scheme, or wasn't O-level at all."""
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id or student.parent_phone != parent_phone:
        raise HTTPException(status_code=403)
    releases = db.exec(
        select(ResultsRelease).where(
            ResultsRelease.school_id == school_id,
            ResultsRelease.term == term,
            ResultsRelease.year == year,
            ResultsRelease.published == True,  # noqa: E712
        ).order_by(ResultsRelease.published_at.desc())
    ).all()
    release = None
    frozen = None
    snapshot = {}
    # New releases carry explicit student IDs, so promotions and class changes
    # cannot hide a previously published report card.
    for candidate in releases:
        try:
            candidate_snapshot = json.loads(candidate.snapshot_json or "{}")
            candidate_frozen = (candidate_snapshot.get("students") or {}).get(str(student_id))
        except (ValueError, AttributeError, TypeError):
            candidate_snapshot, candidate_frozen = {}, None
        if candidate_frozen is not None:
            release, snapshot, frozen = candidate, candidate_snapshot, candidate_frozen
            break
    if release is None:
        # Compatibility for legacy releases created before snapshots existed.
        release = next((row for row in releases if row.class_name == student.class_name and
                        row.snapshot_json in ("", "{}", None)), None)
    if not release:
        return {"published": False, "results": [], "student": student}

    # Released results are immutable snapshots; no later profile or class
    # changes can recalculate a report card already issued to a parent.
    if frozen is not None:
        return {"published": True, "student": student, "results": frozen.get("results", []),
            "average": frozen.get("average", 0), "term": term, "year": year,
            "grading_version": snapshot.get("grading_version", release.grading_version),
            "released_at": release.published_at, "frozen": True,
            "class_name_at_release": frozen.get("class_name_at_release", release.class_name),
            "student_name_at_release": frozen.get("student_name_at_release", student.name)}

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
    percentages = [r["percent"] for r in results]
    avg = round(sum(percentages) / len(percentages)) if percentages else 0
    return {
        "published": True,
        "student": student,
        "results": results,
        "average": avg,
        "term": term,
        "year": year,
        "class_name_at_release": student.class_name,
        "student_name_at_release": student.name,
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
    # Ownership is checked on every request, never served from the cache.
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id or student.parent_phone != payload["sub"]:
        raise HTTPException(status_code=403)

    def load():
        data = _compute_results(db, school_id, student_id, term, year, payload["sub"])
        data["student"] = data["student"].model_dump(exclude={"parent_phone"})
        return data

    data = cache.fetch("results", school_id, f"{student_id}:{term}:{year}", 4 * 3600, load)
    data["student"] = {**data["student"], "parent_phone": payload["sub"]}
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
    data = _compute_results(db, school_id, student_id, term, year, payload["sub"])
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
        "class_name_at_release": data.get("class_name_at_release", data["student"].class_name),
        "student_name_at_release": data.get("student_name_at_release", data["student"].name),
    })
    filename = f"{data['student'].name.replace(' ', '_')}_{term}_{year}_report_card.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



@router.get("/results/{student_id}/history")
def result_history(student_id: int, payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id or student.parent_phone != payload["sub"]:
        raise HTTPException(status_code=403, detail="Not your child")
    releases = db.exec(select(ResultsRelease).where(ResultsRelease.school_id == school_id,
        ResultsRelease.published == True).order_by(ResultsRelease.year.desc(), ResultsRelease.published_at.desc())).all()  # noqa: E712
    history = []
    for release in releases:
        try:
            snapshot = json.loads(release.snapshot_json or "{}")
            frozen = snapshot.get("students", {}).get(str(student_id))
        except (ValueError, AttributeError):
            frozen = None
        # Legacy releases without snapshots are associated with the student's
        # current class as a compatibility fallback. New releases always have
        # explicit student IDs and survive subsequent promotions/status changes.
        if not frozen and (release.snapshot_json in ("", "{}", None)) and release.class_name == student.class_name:
            data = _compute_results(db, school_id, student_id, release.term, release.year, payload["sub"])
            frozen = {"average": data.get("average", 0), "results": data.get("results", [])}
        if frozen is None: continue
        results = frozen.get("results", [])
        summary = frozen.get("division") or frozen.get("grade") or (f"Average {frozen.get('average', 0)}%" if results else "Released")
        history.append({"term": release.term, "year": release.year, "summary": summary,
            "average": frozen.get("average"), "released_at": release.published_at,
            "pdf_url": f"/api/parent/results/{student_id}/pdf?term={release.term}&year={release.year}"})
    return {"student": {"id": student.id, "name": student.name}, "history": history}
