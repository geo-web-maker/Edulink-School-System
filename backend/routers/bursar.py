"""M08 bursar and parent fee views. All amounts are integer UGX and balances are derived."""
from datetime import date, datetime, timedelta
import json
import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id
from ..database import get_session
from ..models import (FeeItem, FeeReminderLog, FeeTerm, Payment, School,
    Student, StudentFeeAdjustment, StudentFeeOptIn)
from ..services.audit import audit
from ..services.clock import school_today
from ..services.notifications import create_notice, dispatch_notice, SmsCreditsLow
from ..services.receipt_pdf import render_receipt_pdf

admin_router = APIRouter(prefix="/api/admin/bursar", tags=["bursar"])
parent_router = APIRouter(prefix="/api/parent/fees", tags=["parent fees"])


class FeeItemIn(BaseModel):
    id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    amount_ugx: int = Field(ge=0)
    applies_to: list[str] | dict = Field(default_factory=list)
    optional: bool = False
    sort_order: int = 0


class FeeStructureIn(BaseModel):
    due_date: str | None = None
    items: list[FeeItemIn]
    brought_forward: dict[str, int] = Field(default_factory=dict)


class PaymentIn(BaseModel):
    student_id: int
    term: str
    year: int
    amount_ugx: int
    method: str
    reference: str = ""
    client_id: str = Field(min_length=8, max_length=120)


class VoidIn(BaseModel):
    reason: str = Field(min_length=4, max_length=500)


class AdjustmentIn(BaseModel):
    student_id: int
    term: str
    year: int
    label: str
    amount_ugx: int
    reason: str = Field(min_length=3, max_length=500)


class ReminderIn(BaseModel):
    student_ids: list[int]
    term: str
    year: int


class OptInIn(BaseModel):
    fee_item_ids: list[int]
    term: str
    year: int


def _parse_applies(value) -> list[str]:
    try:
        raw = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        raw = []
    if isinstance(raw, dict):
        raw = raw.get("classes", [])
    return [str(x).strip() for x in raw] if isinstance(raw, list) else []


def _matches_class(rule: str, class_name: str) -> bool:
    if not rule or rule in {"*", "all", "Whole school"}:
        return True
    if rule == class_name:
        return True
    # Accept explicit level ranges such as S1-S4 / P1-P7.
    match = re.fullmatch(r"([A-Za-z]+)(\d+)-([A-Za-z]+)(\d+)", rule)
    current = re.fullmatch(r"([A-Za-z]+)(\d+)", class_name.strip())
    if match and current and match.group(1).upper() == match.group(3).upper() == current.group(1).upper():
        low, high, number = int(match.group(2)), int(match.group(4)), int(current.group(2))
        return min(low, high) <= number <= max(low, high)
    return False


def _term(db: Session, school_id: int, term: str, year: int, create: bool = False) -> FeeTerm | None:
    row = db.exec(select(FeeTerm).where(FeeTerm.school_id == school_id,
        FeeTerm.term == term, FeeTerm.year == year)).first()
    if not row and create:
        row = FeeTerm(school_id=school_id, term=term, year=year)
        db.add(row); db.flush()
    return row


def _student(db: Session, school_id: int, student_id: int) -> Student:
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


def _balance(db: Session, school_id: int, student: Student, term: str, year: int, at_payment_id: int | None = None) -> dict:
    fee_items = db.exec(select(FeeItem).where(FeeItem.school_id == school_id,
        FeeItem.term == term, FeeItem.year == year)).all()
    opted = {o.fee_item_id for o in db.exec(select(StudentFeeOptIn).where(
        StudentFeeOptIn.school_id == school_id, StudentFeeOptIn.student_id == student.id)).all()}
    items = []
    optional_items = []
    expected = 0
    for item in fee_items:
        rules = _parse_applies(item.applies_to_json)
        applies = (not rules) or any(_matches_class(rule, student.class_name) for rule in rules)
        opted_in = item.id in opted
        if applies and item.optional:
            optional_items.append({"id": item.id, "item": item.name, "amount_ugx": int(item.amount_ugx), "opted_in": opted_in})
        if applies and (not item.optional or opted_in):
            items.append({"id": item.id, "item": item.name, "amount_ugx": int(item.amount_ugx),
                          "optional": bool(item.optional), "opted_in": opted_in})
            expected += int(item.amount_ugx)
    adjustments = db.exec(select(StudentFeeAdjustment).where(
        StudentFeeAdjustment.school_id == school_id, StudentFeeAdjustment.student_id == student.id,
        StudentFeeAdjustment.term == term, StudentFeeAdjustment.year == year)).all()
    adjustment_total = sum(int(a.amount_ugx) for a in adjustments)
    expected += adjustment_total
    term_row = _term(db, school_id, term, year)
    try:
        brought_forward = int(json.loads(term_row.brought_forward_json or "{}").get(str(student.id), 0)) if term_row else 0
    except (ValueError, TypeError):
        brought_forward = 0
    expected += brought_forward
    payments = db.exec(select(Payment).where(Payment.school_id == school_id,
        Payment.student_id == student.id, Payment.term == term, Payment.year == year,
        Payment.voided == False).order_by(Payment.received_at, Payment.id)).all()  # noqa: E712
    paid = sum(int(p.amount_ugx) for p in payments)
    balance = expected - paid
    if at_payment_id is not None:
        running = 0
        for payment in payments:
            running += int(payment.amount_ugx)
            if payment.id == at_payment_id:
                paid = running; balance = expected - running; break
    return {"student_id": student.id, "term": term, "year": year, "items": items, "optional_items": optional_items,
            "adjustments": [a.model_dump() for a in adjustments], "adjustment_total_ugx": adjustment_total,
            "brought_forward_ugx": brought_forward, "expected_ugx": expected,
            "paid_ugx": paid, "balance_ugx": balance, "payments": payments,
            "due_date": term_row.due_date if term_row else None}


def _receipt(db: Session, school_id: int, student: Student, payment: Payment) -> dict:
    school = db.get(School, school_id)
    balance = _balance(db, school_id, student, payment.term, payment.year, at_payment_id=payment.id)
    return {"payment": payment.model_dump(), "receipt": {"receipt_no": payment.receipt_no,
        "school_name": school.name if school else "EduLink School", "student_name": student.name,
        "class_name": student.class_name, "term": payment.term, "year": payment.year,
        "amount_ugx": payment.amount_ugx, "balance_after_ugx": balance["balance_ugx"],
        "method": payment.method, "reference": payment.reference, "received_at": payment.received_at}}


def _pdf_response(receipt: dict) -> Response:
    data = receipt["receipt"]
    pdf = render_receipt_pdf(school_name=data["school_name"], receipt_no=data["receipt_no"],
        student_name=data["student_name"], class_name=data["class_name"], amount_ugx=data["amount_ugx"],
        method=data["method"], reference=data["reference"], received_at=data["received_at"],
        term=data["term"], year=data["year"], balance_ugx=data["balance_after_ugx"])
    return Response(content=pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{data["receipt_no"]}.pdf"', "Cache-Control": "private, no-store"})


@admin_router.get("/overview")
def overview(term: str, year: int, payload=Depends(require_page("bursar", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    students = db.exec(select(Student).where(Student.school_id == school_id)).all()
    rows = [_balance(db, school_id, s, term, year) for s in students]
    expected = sum(r["expected_ugx"] for r in rows); paid = sum(r["paid_ugx"] for r in rows)
    by_class = {}
    for student, balance in zip(students, rows):
        group = by_class.setdefault(student.class_name, {"expected_ugx": 0, "paid_ugx": 0, "students": 0})
        group["expected_ugx"] += balance["expected_ugx"]; group["paid_ugx"] += balance["paid_ugx"]; group["students"] += 1
    previous = None
    term_match = re.search(r"(\d+)", term)
    if term_match and int(term_match.group(1)) > 1:
        prev_term = re.sub(r"\d+", str(int(term_match.group(1)) - 1), term, count=1)
        prev_rows = [_balance(db, school_id, s, prev_term, year) for s in students]
        prev_collected = sum(r["paid_ugx"] for r in prev_rows)
        previous = paid - prev_collected
    overdue = sum(1 for r in rows if r["balance_ugx"] > 0 and r["due_date"] and r["due_date"] < school_today().isoformat())
    return {"term": term, "year": year, "expected_ugx": expected, "collected_ugx": paid,
        "outstanding_ugx": expected - paid, "collection_rate": round(100 * paid / expected, 1) if expected > 0 else 0,
        "change_vs_previous_term_ugx": previous, "students_in_default": overdue,
        "by_class": [{"class_name": k, **v, "outstanding_ugx": v["expected_ugx"] - v["paid_ugx"]} for k, v in sorted(by_class.items())]}


@admin_router.get("/fee-structure")
def get_fee_structure(term: str, year: int, payload=Depends(require_page("bursar", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    term_row = _term(db, school_id, term, year)
    items = db.exec(select(FeeItem).where(FeeItem.school_id == school_id,
        FeeItem.term == term, FeeItem.year == year).order_by(FeeItem.sort_order, FeeItem.id)).all()
    return {"term": term, "year": year, "due_date": term_row.due_date if term_row else None,
        "items": [{**i.model_dump(), "applies_to": _parse_applies(i.applies_to_json)} for i in items]}


@admin_router.put("/fee-structure")
def put_fee_structure(data: FeeStructureIn, term: str, year: int, request: Request,
                      payload=Depends(require_page("bursar", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    term_row = _term(db, school_id, term, year, create=True)
    if data.due_date:
        try: date.fromisoformat(data.due_date)
        except ValueError: raise HTTPException(status_code=400, detail="due_date must be YYYY-MM-DD")
    term_row.due_date = data.due_date
    try: old_forward = json.loads(term_row.brought_forward_json or "{}")
    except ValueError: old_forward = {}
    old_forward.update({str(int(k)): int(v) for k, v in data.brought_forward.items()})
    term_row.brought_forward_json = json.dumps(old_forward)
    existing = db.exec(select(FeeItem).where(FeeItem.school_id == school_id,
        FeeItem.term == term, FeeItem.year == year)).all()
    existing_by_id = {r.id: r for r in existing}
    incoming_ids = set()
    for item in data.items:
        if item.id is not None and item.id not in existing_by_id:
            raise HTTPException(status_code=404, detail="Fee item not found in this term")
        row = existing_by_id.get(item.id) if item.id else FeeItem(school_id=school_id, term=term, year=year)
        row.name = item.name.strip(); row.amount_ugx = int(item.amount_ugx)
        row.applies_to_json = json.dumps(item.applies_to if isinstance(item.applies_to, (list, dict)) else [])
        row.optional = item.optional; row.sort_order = item.sort_order
        db.add(row); db.flush(); incoming_ids.add(row.id)
    for row in existing:
        if row.id not in incoming_ids:
            # Do not delete an optional fee item once parents have opted into it.
            opted = db.exec(select(StudentFeeOptIn).where(StudentFeeOptIn.school_id == school_id,
                StudentFeeOptIn.fee_item_id == row.id)).first()
            if opted:
                raise HTTPException(status_code=409, detail=f"Fee item {row.name} has student opt-ins; rename or set its amount to zero")
            db.delete(row)
    audit(db, school_id, payload, "bursar.fee_structure.updated", f"{term}/{year}",
          {"item_count": len(data.items), "due_date": data.due_date, "brought_forward_updated": len(data.brought_forward)},
          "bursar", request.client.host if request.client else None)
    db.commit()
    return get_fee_structure(term, year, payload, db)


@admin_router.post("/fee-structure/copy")
def copy_fee_structure(source_term: str, source_year: int, target_term: str, target_year: int,
                       request: Request, payload=Depends(require_page("bursar", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    source = db.exec(select(FeeItem).where(FeeItem.school_id == school_id,
        FeeItem.term == source_term, FeeItem.year == source_year)).all()
    if not source: raise HTTPException(status_code=404, detail="Source fee structure is empty")
    target = db.exec(select(FeeItem).where(FeeItem.school_id == school_id,
        FeeItem.term == target_term, FeeItem.year == target_year)).all()
    for row in target: db.delete(row)
    for item in source:
        db.add(FeeItem(school_id=school_id, term=target_term, year=target_year, name=item.name,
            amount_ugx=item.amount_ugx, applies_to_json=item.applies_to_json, optional=item.optional, sort_order=item.sort_order))
    source_term_row = _term(db, school_id, source_term, source_year)
    target_term_row = _term(db, school_id, target_term, target_year, create=True)
    target_term_row.due_date = source_term_row.due_date if source_term_row else None
    target_term_row.brought_forward_json = "{}"
    audit(db, school_id, payload, "bursar.fee_structure.copied", f"{target_term}/{target_year}",
        {"source": f"{source_term}/{source_year}"}, "bursar", request.client.host if request.client else None)
    db.commit(); return {"copied": len(source)}


@admin_router.get("/students")
def bursar_students(q: str = "", term: str = "", year: int = 0,
                    payload=Depends(require_page("bursar", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    query = select(Student).where(Student.school_id == school_id)
    if q: query = query.where((Student.name.ilike(f"%{q}%")) | (Student.uneb_index_number.ilike(f"%{q}%")))
    rows = db.exec(query.order_by(Student.class_name, Student.name).limit(50)).all()
    return {"students": [{"id": s.id, "name": s.name, "class_name": s.class_name,
        "index_number": s.uneb_index_number,
        "balance_ugx": _balance(db, school_id, s, term, year)["balance_ugx"] if term and year else None} for s in rows]}


@admin_router.post("/adjustments")
def add_adjustment(data: AdjustmentIn, request: Request, payload=Depends(require_page("bursar", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); student = _student(db, school_id, data.student_id)
    row = StudentFeeAdjustment(school_id=school_id, student_id=student.id, term=data.term, year=data.year,
        label=data.label.strip(), amount_ugx=int(data.amount_ugx), reason=data.reason, created_by=str(payload["sub"]))
    db.add(row); audit(db, school_id, payload, "bursar.adjustment.created", str(student.id), row.model_dump(), "bursar",
        request.client.host if request.client else None)
    db.commit(); db.refresh(row); return {"adjustment": row.model_dump()}


@admin_router.post("/payments")
def record_payment(data: PaymentIn, request: Request, payload=Depends(require_page("bursar", "edit")),
                   db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if data.amount_ugx <= 0: raise HTTPException(status_code=400, detail="Payment must be greater than zero")
    if data.method not in {"mobile_money", "bank_deposit", "cash"}: raise HTTPException(status_code=400, detail="Invalid payment method")
    student = _student(db, school_id, data.student_id)
    duplicate = db.exec(select(Payment).where(Payment.school_id == school_id, Payment.client_id == data.client_id)).first()
    if duplicate:
        if (duplicate.student_id != student.id or duplicate.term != data.term or
            duplicate.year != data.year or duplicate.amount_ugx != data.amount_ugx):
            raise HTTPException(status_code=409, detail="client_id was already used for a different payment")
        return _receipt(db, school_id, student, duplicate)
    prefix = "R" + datetime.utcnow().strftime("%y%m%d") + "-"
    todays = db.exec(select(Payment).where(Payment.school_id == school_id, Payment.receipt_no.startswith(prefix))).all()
    sequence = max([int(p.receipt_no.split("-")[-1]) for p in todays if p.receipt_no.split("-")[-1].isdigit()] or [0]) + 1
    receipt_no = f"{prefix}{sequence:04d}"
    while db.exec(select(Payment.id).where(Payment.school_id == school_id, Payment.receipt_no == receipt_no)).first():
        sequence += 1; receipt_no = f"{prefix}{sequence:04d}"
    payment = Payment(school_id=school_id, student_id=student.id, term=data.term, year=data.year,
        amount_ugx=int(data.amount_ugx), method=data.method, reference=data.reference.strip(), receipt_no=receipt_no,
        recorded_by=str(payload["sub"]), client_id=data.client_id)
    db.add(payment); db.flush()
    audit(db, school_id, payload, "bursar.payment.recorded", str(payment.id), payment.model_dump(), "bursar",
        request.client.host if request.client else None)
    db.commit(); db.refresh(payment)
    result = _receipt(db, school_id, student, payment)
    result["overpayment_warning"] = result["receipt"]["balance_after_ugx"] < 0
    return result


@admin_router.post("/payments/{payment_id}/void")
def void_payment(payment_id: int, data: VoidIn, request: Request,
                 payload=Depends(require_page("bursar", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    payment = db.exec(select(Payment).where(Payment.id == payment_id, Payment.school_id == school_id)).first()
    if not payment: raise HTTPException(status_code=404)
    if payment.voided: raise HTTPException(status_code=409, detail="Payment is already voided")
    before = payment.model_dump(); payment.voided = True; payment.void_reason = data.reason
    payment.voided_by = str(payload["sub"]); db.add(payment)
    audit(db, school_id, payload, "bursar.payment.voided", str(payment_id), {"before": before, "reason": data.reason},
        "bursar", request.client.host if request.client else None)
    db.commit(); db.refresh(payment); return {"voided": True, "payment": payment.model_dump()}


@admin_router.get("/payments")
def recent_payments(student_id: int | None = None, term: str = "", year: int = 0, limit: int = 50,
                    payload=Depends(require_page("bursar", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); limit = max(1, min(limit, 200))
    query = select(Payment).where(Payment.school_id == school_id)
    if student_id is not None: query = query.where(Payment.student_id == student_id)
    if term: query = query.where(Payment.term == term)
    if year: query = query.where(Payment.year == year)
    rows = db.exec(query.order_by(Payment.received_at.desc()).limit(limit)).all()
    output = []
    for row in rows:
        student = _student(db, school_id, row.student_id)
        bal = _balance(db, school_id, student, row.term, row.year, at_payment_id=row.id)
        output.append({**row.model_dump(), "student_name": student.name, "balance_after_ugx": bal["balance_ugx"]})
    return {"payments": output}


@admin_router.get("/receipts/{payment_id}/pdf")
def admin_receipt_pdf(payment_id: int, payload=Depends(require_page("bursar", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); payment = db.exec(select(Payment).where(Payment.id == payment_id, Payment.school_id == school_id)).first()
    if not payment: raise HTTPException(status_code=404)
    student = _student(db, school_id, payment.student_id)
    return _pdf_response(_receipt(db, school_id, student, payment))


@admin_router.post("/receipts/{payment_id}/sms")
async def receipt_sms(payment_id: int, background_tasks: BackgroundTasks, payload=Depends(require_page("bursar", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); payment = db.exec(select(Payment).where(Payment.id == payment_id, Payment.school_id == school_id)).first()
    if not payment: raise HTTPException(status_code=404)
    student = _student(db, school_id, payment.student_id)
    details = _receipt(db, school_id, student, payment)["receipt"]
    try:
        notice, _, sms_count = create_notice(db, school_id, {"type": "parent", "value": student.parent_phone},
            "School payment receipt", f"Receipt {payment.receipt_no}: UGX {payment.amount_ugx:,} received. Balance: UGX {details['balance_after_ugx']:,}.",
            ["sms"], "general", "system", str(payload["sub"]))
    except SmsCreditsLow as exc:
        raise HTTPException(status_code=402, detail={"detail": "sms_credit_low", "estimate": exc.estimate, "available": exc.available})
    db.commit()
    if sms_count: background_tasks.add_task(dispatch_notice, notice.id, school_id)
    return {"queued": sms_count > 0, "receipt_no": payment.receipt_no}


@admin_router.get("/defaulters")
def defaulters(class_name: str = "", term: str = "", year: int = 0,
               payload=Depends(require_page("bursar", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); students_query = select(Student).where(Student.school_id == school_id)
    if class_name: students_query = students_query.where(Student.class_name == class_name)
    students = db.exec(students_query.order_by(Student.class_name, Student.name)).all()
    output = []
    for student in students:
        bal = _balance(db, school_id, student, term, year)
        if bal["balance_ugx"] <= 0: continue
        due = bal["due_date"]
        overdue = bool(due and due < school_today().isoformat())
        paid = bal["paid_ugx"]
        status = "Overdue part-paid" if overdue and paid else "Overdue" if overdue and not paid else "Part-paid" if paid else "Outstanding"
        output.append({"student_id": student.id, "name": student.name, "class_name": student.class_name,
            "parent_phone": student.parent_phone, "balance_ugx": bal["balance_ugx"], "paid_ugx": paid, "status": status})
    return {"defaulters": output}


@admin_router.post("/defaulters/reminders")
def send_reminders(data: ReminderIn, request: Request, background_tasks: BackgroundTasks,
                   payload=Depends(require_page("bursar", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); now = datetime.utcnow(); sent = []; throttled = []
    for student_id in list(dict.fromkeys(data.student_ids)):
        student = _student(db, school_id, student_id)
        recent = db.exec(select(FeeReminderLog).where(FeeReminderLog.school_id == school_id,
            FeeReminderLog.student_id == student_id, FeeReminderLog.sent_at >= (now - timedelta(hours=24)).isoformat())).first()
        if recent:
            throttled.append({"student_id": student_id, "last_sent_at": recent.sent_at}); continue
        balance = _balance(db, school_id, student, data.term, data.year)
        if balance["balance_ugx"] <= 0: continue
        try:
            notice, _, sms_count = create_notice(db, school_id, {"type": "parent", "value": student.parent_phone},
                "School fees reminder", f"Fees reminder for {student.name}: outstanding balance UGX {balance['balance_ugx']:,}. Please contact the school.",
                ["sms"], "general", "fees_reminder", str(payload["sub"]))
        except SmsCreditsLow as exc:
            raise HTTPException(status_code=402, detail={"detail": "sms_credit_low", "estimate": exc.estimate, "available": exc.available})
        db.add(FeeReminderLog(school_id=school_id, student_id=student_id, notice_id=notice.id, sent_by=str(payload["sub"])))
        if sms_count: background_tasks.add_task(dispatch_notice, notice.id, school_id)
        sent.append(student_id)
    audit(db, school_id, payload, "bursar.reminders.sent", "batch", {"student_ids": sent, "throttled": throttled}, "bursar",
        request.client.host if request.client else None)
    db.commit()
    if throttled:
        # The accepted records were still queued; return throttle details without
        # claiming a batch-wide failure.
        return {"queued_student_ids": sent, "throttled": throttled}
    return {"queued_student_ids": sent, "throttled": []}


@parent_router.get("/{student_id}")
def parent_fees(student_id: int, term: str = "", year: int = 0,
                payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); student = _student(db, school_id, student_id)
    if student.parent_phone != payload["sub"]: raise HTTPException(status_code=403, detail="Not your child")
    if not term or not year:
        current = school_today(); term = term or f"Term {min(3, max(1, (current.month - 1) // 4 + 1))}"; year = year or current.year
    balance = _balance(db, school_id, student, term, year)
    payments = balance.pop("payments")
    school = db.get(School, school_id)
    return {"student": {"id": student.id, "name": student.name, "class_name": student.class_name},
        "school": school.name if school else "", "term": term, "year": year,
        "breakdown": balance["items"], "optional_items": balance["optional_items"], "adjustments": balance["adjustments"],
        "brought_forward_ugx": balance["brought_forward_ugx"],
        "total_ugx": balance["expected_ugx"], "paid_ugx": balance["paid_ugx"],
        "balance_ugx": balance["balance_ugx"], "due_date": balance["due_date"],
        "payment_history": [p.model_dump() for p in payments],
        "receipts": [{"id": p.id, "receipt_no": p.receipt_no, "amount_ugx": p.amount_ugx, "received_at": p.received_at} for p in payments]}


@parent_router.get("/{student_id}/receipts/{payment_id}/pdf")
def parent_receipt_pdf(student_id: int, payment_id: int, payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); student = _student(db, school_id, student_id)
    if student.parent_phone != payload["sub"]: raise HTTPException(status_code=403)
    payment = db.exec(select(Payment).where(Payment.id == payment_id, Payment.school_id == school_id,
        Payment.student_id == student_id)).first()
    if not payment: raise HTTPException(status_code=404)
    return _pdf_response(_receipt(db, school_id, student, payment))


@parent_router.put("/{student_id}/optional-items")
def parent_fee_opt_in(student_id: int, data: OptInIn, payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); student = _student(db, school_id, student_id)
    if student.parent_phone != payload["sub"]: raise HTTPException(status_code=403)
    items = db.exec(select(FeeItem).where(FeeItem.school_id == school_id,
        FeeItem.term == data.term, FeeItem.year == data.year, FeeItem.optional == True)).all()  # noqa: E712
    allowed = {}
    for item in items:
        rules = _parse_applies(item.applies_to_json)
        applies = (not rules) or any(_matches_class(rule, student.class_name) for rule in rules)
        if applies: allowed[item.id] = item
    if any(item_id not in allowed for item_id in data.fee_item_ids): raise HTTPException(status_code=400, detail="Invalid optional fee item for this class and term")
    existing = db.exec(select(StudentFeeOptIn).where(StudentFeeOptIn.school_id == school_id,
        StudentFeeOptIn.student_id == student_id, StudentFeeOptIn.fee_item_id.in_(list(allowed)))).all() if allowed else []
    for row in existing: db.delete(row)
    for item_id in data.fee_item_ids: db.add(StudentFeeOptIn(school_id=school_id, student_id=student_id, fee_item_id=item_id))
    db.commit(); return {"opted_in": data.fee_item_ids}


__all__ = ["admin_router", "parent_router"]
