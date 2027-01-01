"""Background PDF report generation with school-scoped persisted job state."""
from __future__ import annotations

import base64
import json
from datetime import datetime
from html import escape

from sqlmodel import Session, select

from ..config import ENVIRONMENT
from ..database import engine
from .school_db import open_school_session
from ..models import (ReportJob, ResultsRelease, School, Student, StudentMark,
    SubjectSubmission)
from .delivery_storage import storage_ready, upload_private
from .grading_engine import band_for_percent, resolve_scheme_for_class


def _student_results(db: Session, school_id: int, student: Student, term: str, year: int) -> dict | None:
    releases = db.exec(select(ResultsRelease).where(ResultsRelease.school_id == school_id,
        ResultsRelease.term == term, ResultsRelease.year == year,
        ResultsRelease.published == True).order_by(ResultsRelease.published_at.desc())).all()  # noqa: E712
    for release in releases:
        try:
            snapshot = json.loads(release.snapshot_json or "{}")
            frozen = (snapshot.get("students") or {}).get(str(student.id))
        except (ValueError, TypeError):
            snapshot, frozen = {}, None
        if frozen is not None:
            return {"student": student, "results": frozen.get("results", []),
                "average": frozen.get("average", 0), "term": term, "year": year,
                "class_name_at_release": frozen.get("class_name_at_release", release.class_name),
                "student_name_at_release": frozen.get("student_name_at_release", student.name)}
    # Legacy releases without snapshots retain their historical class-based fallback.
    release = next((row for row in releases if row.class_name == student.class_name and
                    row.snapshot_json in ("", "{}", None)), None)
    if not release:
        return None
    scheme = resolve_scheme_for_class(db, school_id, student.class_name)
    submissions = db.exec(select(SubjectSubmission).where(SubjectSubmission.school_id == school_id,
        SubjectSubmission.class_name == student.class_name, SubjectSubmission.term == term,
        SubjectSubmission.year == year, SubjectSubmission.status == "approved")).all()
    results = []
    for sub in submissions:
        mark = db.exec(select(StudentMark).where(StudentMark.school_id == school_id,
            StudentMark.submission_id == sub.id, StudentMark.student_id == student.id)).first()
        if not mark: continue
        pct = round(mark.mark / mark.out_of * 100) if mark.out_of else 0
        band = band_for_percent(db, scheme.id, pct) if scheme else None
        results.append({"subject": sub.subject, "mark": mark.mark, "out_of": mark.out_of,
            "percent": pct, "grade": band.label if band else "-", "comment": sub.teacher_comment})
    avg = round(sum(r["percent"] for r in results) / len(results)) if results else 0
    return {"student": student, "results": results, "average": avg, "term": term, "year": year,
            "class_name_at_release": student.class_name, "student_name_at_release": student.name}


def _build_pdf(db: Session, school_id: int, kind: str, params: dict) -> bytes:
    from weasyprint import HTML
    school = db.get(School, school_id)
    term, year = params.get("term", "Term 1"), int(params.get("year", datetime.now().year))
    query = select(Student).where(Student.school_id == school_id)
    if kind == "student":
        query = query.where(Student.id == int(params["student_id"]))
        students = db.exec(query.order_by(Student.class_name, Student.name)).all()
    elif kind in {"class", "school"}:
        releases_query = select(ResultsRelease).where(ResultsRelease.school_id == school_id,
            ResultsRelease.term == term, ResultsRelease.year == year, ResultsRelease.published == True)  # noqa: E712
        if kind == "class":
            releases_query = releases_query.where(ResultsRelease.class_name == params["class_name"])
        cohort_ids = set()
        legacy_release = False
        for release_row in db.exec(releases_query).all():
            try:
                release_snapshot = json.loads(release_row.snapshot_json or "{}")
                cohort_ids.update(int(sid) for sid in (release_snapshot.get("students") or {}).keys())
            except (ValueError, TypeError):
                pass
            if release_row.snapshot_json in ("", "{}", None):
                legacy_release = True
        if cohort_ids:
            query = query.where(Student.id.in_(sorted(cohort_ids)))
        elif kind == "class" or legacy_release:
            query = query.where(Student.class_name == params["class_name"]) if kind == "class" else query
        students = db.exec(query.order_by(Student.class_name, Student.name)).all()
    else:
        students = db.exec(query.order_by(Student.class_name, Student.name)).all()
    if kind == "student" and not students: raise ValueError("Student not found")
    cards = []
    for student in students:
        record = _student_results(db, school_id, student, term, year)
        if record:
            cards.append(record)
    if kind == "student" and not cards: raise ValueError("Results are not released for this student and term")
    if kind == "class" and not cards: raise ValueError("No released results for this class and term")
    if kind == "school":
        if not cards:
            # Empty school result is still a valid summary report with a useful notice.
            school_avg = 0
        else:
            school_avg = round(sum(c["average"] for c in cards) / len(cards))
    else:
        school_avg = None
    rows = []
    for item in cards:
        student = item["student"]
        rows.append(f'''<section class="card"><header><h1>{escape(school.name if school else 'EduLink')}</h1>
        <p>{escape(school.location if school else '')}</p></header><h2>{escape(item.get('student_name_at_release', student.name))}</h2>
        <p>Class: {escape(item.get('class_name_at_release', student.class_name))} · {escape(term)} {year} · Average: {item['average']}%</p>
        <table><thead><tr><th>Subject</th><th>Mark</th><th>Percent</th><th>Grade</th><th>Comment</th></tr></thead><tbody>
        {''.join(f"<tr><td>{escape(str(r['subject']))}</td><td>{r['mark']}/{r['out_of']}</td><td>{r['percent']}%</td><td>{escape(str(r['grade']))}</td><td>{escape(str(r['comment'] or '—'))}</td></tr>" for r in item['results'])}
        </tbody></table><p class="foot">Generated by EduLink</p></section>''')
    if kind == "school":
        content = f"<section class='card'><h1>{escape(school.name if school else 'EduLink')} - School Summary</h1><p>{escape(term)} {year}</p><p>Students with released results: {len(cards)}</p><p>Average of student averages: {school_avg}%</p></section>" + "".join(rows)
    else:
        content = "".join(rows)
    html = f'''<!doctype html><html><head><meta charset="utf-8"><style>
    @page {{ size:A4; margin:18mm }} body {{ font:12px Arial,sans-serif; color:#1e293b }}
    .card {{ page-break-after:always }} .card:last-child {{page-break-after:auto}} header {{border-bottom:3px solid {getattr(school,'primary_color','#1d4ed8') if school else '#1d4ed8'};padding-bottom:12px;margin-bottom:20px}}
    h1 {{font-size:18px;margin:0}} h2 {{font-size:16px}} p {{color:#475569}} table {{border-collapse:collapse;width:100%;margin-top:18px}}
    th,td {{border-bottom:1px solid #cbd5e1;padding:8px;text-align:left}} th {{background:#eff6ff}} .foot {{margin-top:28px;font-size:10px}}
    </style></head><body>{content}</body></html>'''
    return HTML(string=html, base_url=None).write_pdf()


async def execute_report_job(job_id: int, school_id: int) -> None:
    with open_school_session(engine, school_id) as db:
        job = db.exec(select(ReportJob).where(ReportJob.id == job_id, ReportJob.school_id == school_id)).first()
        if not job or job.status in {"ready", "failed"}: return
        job.status = "generating"; db.add(job); db.commit()
        try:
            params = json.loads(job.params_json or "{}")
            pdf = _build_pdf(db, school_id, job.kind, params)
            if storage_ready():
                key = f"schools/{school_id}/reports/{job.id}.pdf"
                upload_private(key, pdf, "application/pdf")
                job.object_key = key
            elif ENVIRONMENT == "development":
                job.content_b64 = base64.b64encode(pdf).decode("ascii")
            else:
                raise RuntimeError("Private object storage is not configured for report delivery")
            job.status = "ready"; job.error = ""
        except Exception as exc:
            job.status = "failed"; job.error = str(exc)[:500]
        job.completed_at = datetime.utcnow().isoformat() + "Z"
        db.add(job); db.commit()
