"""M11 analytics and asynchronous school-scoped report jobs."""
from datetime import date, timedelta
import base64
import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id
from ..database import get_session
from ..services.cache import cache
from ..services.clock import school_today
from ..models import (AttendanceEntry, AttendanceRegister, ReportJob, ResultsRelease,
    Student, StudentMark, SubjectSubmission, Teacher, TeacherSubjectAssignment)
from ..services.grading_engine import band_for_percent, resolve_scheme_for_class
from ..services.report_jobs import execute_report_job
from ..services.delivery_storage import download_private
from ..routers.grading_profiles import resolve_profile

admin_router = APIRouter(prefix="/api/admin", tags=["analytics and reports"])
teacher_router = APIRouter(prefix="/api/teacher", tags=["teacher analytics"])


def _term_data(db: Session, school_id: int, term: str, year: int, class_name: str = "", subject: str = ""):
    submissions = db.exec(select(SubjectSubmission).where(SubjectSubmission.school_id == school_id,
        SubjectSubmission.term == term, SubjectSubmission.year == year,
        SubjectSubmission.status == "approved")).all()
    releases = db.exec(select(ResultsRelease).where(ResultsRelease.school_id == school_id,
        ResultsRelease.term == term, ResultsRelease.year == year, ResultsRelease.published == True)).all()  # noqa: E712
    released_classes = {r.class_name for r in releases}
    records = []
    for sub in submissions:
        if class_name and sub.class_name != class_name: continue
        if subject and sub.subject != subject: continue
        # Approved submissions remain visible to the admin for moderation
        # analytics; parents still only receive published releases.
        students = db.exec(select(Student).where(Student.school_id == school_id,
            Student.class_name == sub.class_name, Student.status == "active")).all()
        student_map = {s.id: s for s in students}
        marks = db.exec(select(StudentMark).where(StudentMark.school_id == school_id,
            StudentMark.submission_id == sub.id)).all()
        profile = resolve_profile(db, school_id, sub.class_name, term, year)["data"]
        pass_mark = float(profile.get("pass_mark", 50) or 50)
        scheme = resolve_scheme_for_class(db, school_id, sub.class_name)
        for mark in marks:
            student = student_map.get(mark.student_id)
            if not student or not mark.out_of: continue
            pct = round(mark.mark / mark.out_of * 100, 2)
            band = band_for_percent(db, scheme.id, round(pct)) if scheme else None
            records.append({"student_id": student.id, "student": student.name,
                "class_name": sub.class_name, "subject": sub.subject, "teacher_id": sub.teacher_id,
                "mark": mark.mark, "out_of": mark.out_of, "percent": pct,
                "grade": band.label if band else "-", "pass_mark": pass_mark,
                "passed": pct >= pass_mark, "release_published": sub.class_name in released_classes})
    return records


def _stats(records: list[dict]) -> dict:
    values = [r["percent"] for r in records]
    passed = sum(1 for r in records if r["passed"])
    return {"count": len(values), "average": round(sum(values) / len(values), 2) if values else 0,
        "pass_count": passed, "pass_rate": round(100 * passed / len(values), 2) if values else 0,
        "highest": max(values) if values else None, "lowest": min(values) if values else None}


def _groups(records: list[dict], key: str) -> list[dict]:
    group = {}
    for row in records: group.setdefault(row[key], []).append(row)
    return [{key: k, **_stats(v)} for k, v in sorted(group.items(), key=lambda x: str(x[0]))]


def _subjects_below_pass_mark(records: list[dict]) -> list[dict]:
    grouped: dict[tuple[str, str], list[dict]] = {}
    for row in records:
        grouped.setdefault((row["class_name"], row["subject"]), []).append(row)
    result = []
    for (class_name, subject), rows in sorted(grouped.items()):
        stats = _stats(rows)
        pass_mark = float(rows[0].get("pass_mark", 50))
        if stats["average"] < pass_mark:
            result.append({"class_name": class_name, "subject": subject,
                           "pass_mark": pass_mark, **stats})
    return result


def _previous_term(term: str) -> str | None:
    import re
    m = re.search(r"(\d+)", term)
    if not m or int(m.group(1)) <= 1: return None
    return term[:m.start()] + str(int(m.group(1)) - 1) + term[m.end():]


def _assert_teacher_scope(db: Session, school_id: int, teacher_id: int, class_name: str, subject: str):
    assignments = db.exec(select(TeacherSubjectAssignment).where(TeacherSubjectAssignment.school_id == school_id,
        TeacherSubjectAssignment.teacher_id == teacher_id)).all()
    teacher = db.get(Teacher, teacher_id)
    allowed = any(a.class_name == class_name and a.subject == subject for a in assignments)
    if not assignments:
        allowed = bool(teacher and teacher.subject == subject and db.exec(select(Student.id).where(
            Student.school_id == school_id, Student.class_name == class_name)).first())
    if not allowed: raise HTTPException(status_code=403, detail="Analytics are limited to your assigned class and subject")


@teacher_router.get("/analytics")
def teacher_analytics(class_name: str, subject: str, term: str, year: int,
                      payload=Depends(require_role("teacher")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    _assert_teacher_scope(db, school_id, teacher_id, class_name, subject)
    records = _term_data(db, school_id, term, year, class_name, subject)
    stats = _stats(records)
    prev_term = _previous_term(term)
    previous = _term_data(db, school_id, prev_term, year, class_name, subject) if prev_term else []
    old_avg = _stats(previous)["average"] if previous else None
    students = {r["student_id"]: r for r in records}
    previous_by_student = {r["student_id"]: r for r in previous}
    improved, attention = [], []
    for sid, row in students.items():
        old = previous_by_student.get(sid)
        if old:
            change = round(row["percent"] - old["percent"], 2)
            delta = {"student_id": sid, "student": row["student"], "percent": row["percent"], "change": change}
            if change > 0: improved.append(delta)
            if change <= -5 or (not row["passed"] and change < 0): attention.append(delta)
    class_students = db.exec(select(Student).where(Student.school_id == school_id,
        Student.class_name == class_name, Student.status == "active")).all()
    attendances = []
    for st in class_students:
        entry_rows = db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id,
            AttendanceEntry.student_id == st.id)).all()
        attendances.extend(e for e in entry_rows if e.status != "excused")
    attendance_rate = 100 * sum(e.status in {"present", "late"} for e in attendances) / len(attendances) if attendances else None
    distribution = {}
    for row in records: distribution[row["grade"]] = distribution.get(row["grade"], 0) + 1
    return {**stats, "change_vs_previous_term": round(stats["average"] - old_avg, 2) if old_avg is not None else None,
        "attendance_rate": round(attendance_rate, 1) if attendance_rate is not None else None,
        "grade_distribution": distribution, "term_trend": [{"term": prev_term, "average": old_avg}, {"term": term, "average": stats["average"]}] if prev_term and old_avg is not None else [{"term": term, "average": stats["average"]}],
        "needs_attention": sorted(attention, key=lambda x: x["change"])[:3],
        "most_improved": sorted(improved, key=lambda x: x["change"], reverse=True)[:3],
        "note": "No marks yet" if not records else None}


@admin_router.get("/analytics/summary")
def admin_analytics_summary(class_name: str = "", term: str = "Term 1", year: int | None = None,
                            payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); year = year or school_today().year
    return cache.fetch("analytics", school_id, f"summary:{class_name}:{term}:{year}", 300,
                       lambda: _summary(db, school_id, class_name, term, year))


def _summary(db: Session, school_id: int, class_name: str, term: str, year: int) -> dict:
    records = _term_data(db, school_id, term, year, class_name)
    stats = _stats(records)
    classes = _groups(records, "class_name"); subjects = _groups(records, "subject")
    best_class = max(classes, key=lambda r: r["average"]) if classes else None
    best_subject = max(subjects, key=lambda r: r["average"]) if subjects else None
    below = _subjects_below_pass_mark(records)
    prev = _previous_term(term); previous = _term_data(db, school_id, prev, year, class_name) if prev else []
    prev_stats = _stats(previous)
    return {"term": term, "year": year, **stats,
        "change_vs_previous_term": round(stats["average"] - prev_stats["average"], 2) if previous else None,
        "best_class": best_class, "best_subject": best_subject,
        "subjects_below_50": len(below), "subjects_below_pass_mark": below, "no_marks": not records}


@admin_router.get("/analytics/by-class")
def by_class(term: str = "Term 1", year: int | None = None,
             payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    return {"classes": _groups(_term_data(db, scoped_school_id(payload), term, year or school_today().year), "class_name")}


@admin_router.get("/analytics/by-subject")
def by_subject(term: str = "Term 1", year: int | None = None,
               payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    return {"subjects": _groups(_term_data(db, scoped_school_id(payload), term, year or school_today().year), "subject")}


@admin_router.get("/analytics/identifier-spread")
def identifier_spread(term: str = "Term 1", year: int | None = None,
                      payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    records = _term_data(db, scoped_school_id(payload), term, year or school_today().year)
    distribution = {}
    for row in records: distribution[row["grade"]] = distribution.get(row["grade"], 0) + 1
    return {"distribution": [{"grade": k, "count": v} for k, v in sorted(distribution.items())], "total": len(records)}


@admin_router.get("/analytics/term-trend")
def term_trend(year: int | None = None, class_name: str = "",
               payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); year = year or school_today().year
    data = cache.fetch("analytics", school_id, f"trend:{class_name}:{year}", 300,
        lambda: [{"term": f"Term {i}", **_stats(_term_data(db, school_id, f"Term {i}", year, class_name))} for i in (1, 2, 3)])
    return {"trend": data}


@admin_router.get("/analytics/class-ranking")
def class_ranking(term: str = "Term 1", year: int | None = None,
                  payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    rows = sorted(_groups(_term_data(db, scoped_school_id(payload), term, year or school_today().year), "class_name"),
        key=lambda r: (-r["average"], -r["pass_rate"], str(r["class_name"])))
    rank = 0; last = None
    for idx, row in enumerate(rows, 1):
        key = (row["average"], row["pass_rate"])
        if key != last: rank = idx; last = key
        row["rank"] = rank
    return {"ranking": rows}


@admin_router.get("/analytics/subjects-attention")
def subjects_attention(term: str = "Term 1", year: int | None = None,
                       payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    records = _term_data(db, scoped_school_id(payload), term, year or school_today().year)
    return {"subjects": _subjects_below_pass_mark(records)}


@admin_router.get("/analytics/attendance")
def attendance_analytics(week: str = "", payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    try: start = date.fromisoformat(week) if week else school_today() - timedelta(days=6)
    except ValueError: raise HTTPException(status_code=400, detail="week must be YYYY-MM-DD")
    end = start + timedelta(days=6)
    registers = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
        AttendanceRegister.date >= start.isoformat(), AttendanceRegister.date <= end.isoformat())).all()
    entries = []
    class_entries = {}
    for register in registers:
        rows = db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id,
            AttendanceEntry.register_id == register.id)).all()
        class_entries.setdefault(register.class_name, []).extend(rows)
        entries.extend(rows)
    denominator = [e for e in entries if e.status != "excused"]
    active_classes = {s.class_name for s in db.exec(select(Student).where(Student.school_id == school_id,
        Student.status == "active")).all()}
    class_rate = {}
    for name, rows in class_entries.items():
        values = [e for e in rows if e.status != "excused"]
        class_rate[name] = round(100 * sum(e.status in {"present", "late"} for e in values) / len(values), 1) if values else 0
    return {"rate_percent": round(100 * sum(e.status in {"present", "late"} for e in denominator) / len(denominator), 1) if denominator else 0,
        "flagged_midday": sum(e.flagged_midday for e in entries),
        "missing_register_classes": sorted(active_classes - set(class_entries)),
        "rate_by_class": class_rate,
        "chronic_absentees": []}


def _check_pdf_module(db: Session, school_id: int):
    from ..auth import school_module_enabled
    if not school_module_enabled(db, school_id, "pdf_reports"):
        raise HTTPException(status_code=402, detail={"detail": "module_not_enabled", "module": "pdf_reports"})


def _queue_report(kind: str, params: dict, payload, db: Session, background_tasks: BackgroundTasks, school_id: int):
    _check_pdf_module(db, school_id)
    job = ReportJob(school_id=school_id, requested_by=str(payload["sub"]), kind=kind, params_json=json.dumps(params))
    db.add(job); db.commit(); db.refresh(job)
    background_tasks.add_task(execute_report_job, job.id, school_id)
    return {"job_id": job.id, "status": job.status, "poll_url": f"/api/admin/reports/jobs/{job.id}"}


@admin_router.post("/reports/student/{student_id}/pdf")
def report_student(student_id: int, term: str, year: int, background_tasks: BackgroundTasks,
                   payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id: raise HTTPException(status_code=404)
    return _queue_report("student", {"student_id": student_id, "term": term, "year": year}, payload, db, background_tasks, school_id)


@admin_router.post("/reports/class/{class_name}/pdf")
def report_class(class_name: str, term: str, year: int, background_tasks: BackgroundTasks,
                 payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    return _queue_report("class", {"class_name": class_name, "term": term, "year": year}, payload, db, background_tasks, school_id)


@admin_router.post("/reports/school/pdf")
def report_school(year: int, background_tasks: BackgroundTasks, term: str = "Term 1",
                  payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    return _queue_report("school", {"term": term, "year": year}, payload, db, background_tasks, school_id)


@admin_router.get("/reports/jobs/{job_id}")
def report_job_status(job_id: int, payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    job = db.exec(select(ReportJob).where(ReportJob.school_id == school_id, ReportJob.id == job_id)).first()
    if not job: raise HTTPException(status_code=404)
    return {"job_id": job.id, "kind": job.kind, "status": job.status, "error": job.error or None,
        "created_at": job.created_at, "completed_at": job.completed_at,
        "download_url": f"/api/admin/reports/jobs/{job.id}/pdf" if job.status == "ready" else None}


@admin_router.get("/reports/jobs/{job_id}/pdf")
def report_job_pdf(job_id: int, payload=Depends(require_page("analytics", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    job = db.exec(select(ReportJob).where(ReportJob.school_id == school_id, ReportJob.id == job_id)).first()
    if not job: raise HTTPException(status_code=404)
    if job.status != "ready": raise HTTPException(status_code=409, detail=f"Report job is {job.status}")
    if job.object_key:
        try: content = download_private(job.object_key)
        except Exception: raise HTTPException(status_code=503, detail="Report storage is temporarily unavailable")
    elif job.content_b64:
        content = base64.b64decode(job.content_b64)
    else: raise HTTPException(status_code=404, detail="Report artifact not found")
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="edulink-report-{job.id}.pdf"'})


__all__ = ["admin_router", "teacher_router"]
