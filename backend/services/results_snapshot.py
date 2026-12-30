"""Freeze result values and grading version when a school publishes a term."""
import json

from sqlmodel import Session, select

from ..models import ResultsRelease, Student, StudentMark, SubjectSubmission
from ..services.grading_engine import band_for_percent, resolve_scheme_for_class
from ..services.grading_profiles import resolve_profile


def build_release_snapshot(db: Session, school_id: int, class_name: str, term: str, year: int) -> tuple[str, int]:
    profile = resolve_profile(db, school_id, class_name, term, year)
    data = profile["data"]
    bands = data.get("bands", [])
    scheme = resolve_scheme_for_class(db, school_id, class_name)
    submissions = db.exec(select(SubjectSubmission).where(SubjectSubmission.school_id == school_id,
        SubjectSubmission.class_name == class_name, SubjectSubmission.term == term,
        SubjectSubmission.year == year, SubjectSubmission.status == "approved")).all()
    students = db.exec(select(Student).where(Student.school_id == school_id,
        Student.class_name == class_name)).all()
    snapshots = {}
    for student in students:
        results = []
        for submission in submissions:
            mark = db.exec(select(StudentMark).where(StudentMark.school_id == school_id,
                StudentMark.submission_id == submission.id, StudentMark.student_id == student.id)).first()
            if not mark or not mark.out_of: continue
            percent = round(mark.mark / mark.out_of * 100, 2)
            label = None
            for band in bands:
                if float(band.get("min_percent", -1)) <= percent <= float(band.get("max_percent", -1)):
                    label = band.get("label"); break
            if label is None and scheme:
                legacy_band = band_for_percent(db, scheme.id, round(percent))
                label = legacy_band.label if legacy_band else None
            results.append({"subject": submission.subject, "mark": mark.mark, "out_of": mark.out_of,
                "percent": percent, "grade": label or "-", "comment": submission.teacher_comment})
        average = round(sum(row["percent"] for row in results) / len(results)) if results else 0
        snapshots[str(student.id)] = {"results": results, "average": average,
            "division": None, "grade": None, "student_name_at_release": student.name,
            "class_name_at_release": student.class_name}
    payload = {"grading_version": profile["version"], "students": snapshots}
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")), profile["version"]


def publish_release(db: Session, release: ResultsRelease) -> ResultsRelease:
    snapshot, version = build_release_snapshot(db, release.school_id, release.class_name, release.term, release.year)
    release.snapshot_json = snapshot
    release.grading_version = version
    release.published = True
    from datetime import datetime
    release.published_at = datetime.utcnow().isoformat() + "Z"
    db.add(release)
    return release
