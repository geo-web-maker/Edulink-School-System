"""M13 subscription, plan features, invoicing and owner support workflows."""
from datetime import date, datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..auth import require_role, require_superadmin, scoped_school_id
from ..database import get_session
from ..models import (Invoice, PlatformSetting, ScheduledPayment, School, SchoolFeature,
    SubscriptionPayment, SupportMessage, Teacher)
from ..services.audit import audit
from ..services.clock import school_today
from ..services.receipt_pdf import render_receipt_pdf
from fastapi.responses import Response

admin_router = APIRouter(prefix="/api/admin/subscription", tags=["subscription"])
superadmin_router = APIRouter(prefix="/api/superadmin", tags=["superadmin subscription"])

FEATURES = {
    "attendance": "Registers, attendance trends and absence alerts",
    "bursar": "Fee structures, receipts, balances and defaulter lists",
    "analytics": "School and class performance analytics",
    "pdf_reports": "Downloadable student, class and school reports",
    "communications": "Parent and staff notices by in-app and SMS",
    "discipline": "Incident logging, review and parent-visible history",
    "timetable": "Timetable, cover and period management",
    "uneb": "UNEB candidate readiness and exports when templates are loaded",
}
PLAN_DEFAULTS = {
    "basic_trial": {"attendance": True, "timetable": True, "uneb": True, "communications": False,
                    "bursar": False, "discipline": False, "analytics": False, "pdf_reports": False},
    "standard": {"attendance": True, "timetable": True, "uneb": True, "communications": True,
                 "bursar": True, "discipline": True, "analytics": False, "pdf_reports": False},
    "premium": {key: True for key in FEATURES},
}


class SubscriptionUpdate(BaseModel):
    plan: str
    access_start: str | None = None
    access_end: str | None = None
    status: str = "active"
    grace_days: int = Field(default=7, ge=0, le=30)


class FeatureUpdate(BaseModel):
    features: dict[str, bool]


class InvoiceIn(BaseModel):
    period: str
    amount_ugx: int = Field(gt=0)
    due_date: str


class SubscriptionPaymentIn(BaseModel):
    invoice_id: int | None = None
    amount_ugx: int = Field(gt=0)
    method: str
    reference: str = ""
    extends_access_to: str


class ScheduledPaymentIn(BaseModel):
    amount_ugx: int = Field(gt=0)
    expected_date: str
    method: str


class ScheduledTickIn(BaseModel):
    extends_access_to: str
    reference: str = ""


class SupportIn(BaseModel):
    subject: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=3, max_length=4000)


class SupportReplyIn(BaseModel):
    body: str = Field(min_length=3, max_length=4000)


class PlatformSettingsIn(BaseModel):
    how_to_pay: str = Field(max_length=5000)


def _owner(db: Session, payload: dict, school_id: int) -> Teacher:
    actor = db.get(Teacher, int(payload["sub"]))
    if not actor or actor.school_id != school_id or not actor.is_owner:
        raise HTTPException(status_code=403, detail="Only the school owner can access subscription and support")
    return actor


def _status(school: School) -> dict:
    today = school_today(); end = date.fromisoformat(school.access_end[:10]) if school.access_end else None
    days_left = (end - today).days if end else None
    if school.status == "suspended": label = "Suspended"
    elif end and days_left < 0: label = "Expired"
    elif end and days_left <= 14: label = f"Expires in {days_left} days"
    else: label = "Active"
    return {"status": school.status if school.status == "suspended" else ("expired" if end and days_left < 0 else "expiring" if end and days_left <= 14 else "active"),
            "status_label": label, "days_left": days_left, "warn_days": [14, 3]}


def _features(db: Session, school: School) -> dict:
    defaults = PLAN_DEFAULTS.get(school.plan, PLAN_DEFAULTS["basic_trial"])
    rows = db.exec(select(SchoolFeature).where(SchoolFeature.school_id == school.id)).all()
    values = dict(defaults)
    values.update({r.feature: bool(r.enabled) for r in rows})
    return {key: {"enabled": values.get(key, False), "description": desc} for key, desc in FEATURES.items()}


def _school_or_404(db, school_id):
    school = db.get(School, school_id)
    if not school: raise HTTPException(status_code=404, detail="School not found")
    return school


def _valid_date(value: str) -> str:
    try: return date.fromisoformat(value).isoformat()
    except ValueError: raise HTTPException(status_code=400, detail="Date must be YYYY-MM-DD")


@admin_router.get("")
def admin_subscription(payload=Depends(require_role("admin")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); _owner(db, payload, school_id)
    school = _school_or_404(db, school_id)
    scheduled = db.exec(select(ScheduledPayment).where(ScheduledPayment.school_id == school_id,
        ScheduledPayment.status == "scheduled").order_by(ScheduledPayment.expected_date)).all()
    payments = db.exec(select(SubscriptionPayment).where(SubscriptionPayment.school_id == school_id).order_by(SubscriptionPayment.received_at.desc()).limit(20)).all()
    settings = db.exec(select(PlatformSetting).where(PlatformSetting.key == "how_to_pay")).first()
    messages = db.exec(select(SupportMessage).where(SupportMessage.school_id == school_id).order_by(SupportMessage.created_at.desc()).limit(30)).all()
    return {"school": school.model_dump(), "subscription": _status(school),
        "features": _features(db, school), "how_to_pay": settings.value if settings else "",
        "scheduled_payments": [r.model_dump() for r in scheduled],
        "receipts": [r.model_dump() for r in payments], "messages": [m.model_dump() for m in messages]}


@admin_router.post("/scheduled-payments")
def schedule_payment(data: ScheduledPaymentIn, request: Request,
                     payload=Depends(require_role("admin")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); _owner(db, payload, school_id)
    due = _valid_date(data.expected_date)
    if data.method not in {"mobile_money", "bank_transfer", "cash"}: raise HTTPException(status_code=400, detail="Invalid method")
    row = ScheduledPayment(school_id=school_id, amount_ugx=data.amount_ugx, expected_date=due, method=data.method)
    db.add(row); db.flush()
    audit(db, school_id, payload, "subscription.payment_scheduled", str(row.id), row.model_dump(), "subscription",
          request.client.host if request.client else None)
    db.commit(); db.refresh(row); return {"scheduled_payment": row.model_dump()}


@admin_router.get("/receipts/{payment_id}/pdf")
def admin_subscription_receipt(payment_id: int, payload=Depends(require_role("admin")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); _owner(db, payload, school_id)
    row = db.exec(select(SubscriptionPayment).where(SubscriptionPayment.id == payment_id,
        SubscriptionPayment.school_id == school_id)).first()
    if not row: raise HTTPException(status_code=404)
    school = _school_or_404(db, school_id)
    pdf = render_receipt_pdf(school_name="EduLink", receipt_no=f"SUB-{row.id:06d}",
        student_name=school.name + " subscription", class_name="Subscription", amount_ugx=row.amount_ugx,
        method=row.method, reference=row.reference, received_at=row.received_at,
        term="Access extension", year=date.fromisoformat(row.extends_access_to).year,
        balance_ugx=0, due_date="")
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="subscription-{row.id}.pdf"'})


@admin_router.get("/messages")
def admin_support_messages(payload=Depends(require_role("admin")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); _owner(db, payload, school_id)
    rows = db.exec(select(SupportMessage).where(SupportMessage.school_id == school_id).order_by(SupportMessage.created_at)).all()
    return {"messages": [r.model_dump() for r in rows]}


@admin_router.post("/messages")
def create_support_message(data: SupportIn, request: Request,
                           payload=Depends(require_role("admin")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); _owner(db, payload, school_id)
    thread_id = str(uuid.uuid4())
    row = SupportMessage(school_id=school_id, thread_id=thread_id, from_type="school_admin",
        subject=data.subject, body=data.body, status="awaiting_reply")
    db.add(row); db.flush()
    audit(db, school_id, payload, "subscription.support.created", thread_id, {"subject": data.subject}, "subscription",
        request.client.host if request.client else None)
    db.commit(); db.refresh(row); return {"message": row.model_dump()}


@superadmin_router.put("/schools/{school_id}/subscription")
def put_school_subscription(school_id: int, data: SubscriptionUpdate, request: Request,
                            payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    school = _school_or_404(db, school_id)
    if data.plan not in PLAN_DEFAULTS: raise HTTPException(status_code=400, detail="Plan must be basic_trial, standard or premium")
    if data.status not in {"active", "suspended"}: raise HTTPException(status_code=400, detail="Status must be active or suspended")
    if data.access_start: _valid_date(data.access_start)
    if data.access_end: _valid_date(data.access_end)
    before = {"plan": school.plan, "access_start": school.access_start, "access_end": school.access_end, "status": school.status}
    school.plan = data.plan; school.access_start = data.access_start; school.access_end = data.access_end
    school.status = data.status; school.grace_days = data.grace_days; db.add(school)
    audit(db, school_id, payload, "platform.subscription.updated", str(school_id),
        {"before": before, "after": data.model_dump()}, "subscription", request.client.host if request.client else None)
    db.commit(); db.refresh(school); return {"school": school.model_dump(), "subscription": _status(school)}


@superadmin_router.get("/schools/{school_id}/subscription")
def get_school_subscription(school_id: int, payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    school = _school_or_404(db, school_id)
    return {"school_id": school_id, "plan": school.plan, "access_start": school.access_start,
        "access_end": school.access_end, "grace_days": school.grace_days,
        "subscription": _status(school), "features": _features(db, school)}


@superadmin_router.get("/schools/{school_id}/features")
def get_school_features(school_id: int, payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    school = _school_or_404(db, school_id); return {"features": _features(db, school)}


@superadmin_router.put("/schools/{school_id}/features")
def put_school_features(school_id: int, data: FeatureUpdate, request: Request,
                        payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    school = _school_or_404(db, school_id)
    invalid = set(data.features) - set(FEATURES)
    if invalid: raise HTTPException(status_code=400, detail={"invalid_features": sorted(invalid)})
    before = _features(db, school)
    for feature, enabled in data.features.items():
        row = db.exec(select(SchoolFeature).where(SchoolFeature.school_id == school_id,
            SchoolFeature.feature == feature)).first()
        if row: row.enabled = enabled
        else: row = SchoolFeature(school_id=school_id, feature=feature, enabled=enabled)
        db.add(row)
    audit(db, school_id, payload, "platform.features.updated", str(school_id),
        {"before": before, "after": data.features}, "subscription", request.client.host if request.client else None)
    db.commit(); return {"features": _features(db, school)}


@superadmin_router.get("/schools/{school_id}/billing")
def billing_overview(school_id: int, payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    _school_or_404(db, school_id)
    invoices = db.exec(select(Invoice).where(Invoice.school_id == school_id).order_by(Invoice.created_at.desc())).all()
    payments = db.exec(select(SubscriptionPayment).where(SubscriptionPayment.school_id == school_id).order_by(SubscriptionPayment.received_at.desc())).all()
    scheduled = db.exec(select(ScheduledPayment).where(ScheduledPayment.school_id == school_id).order_by(ScheduledPayment.expected_date)).all()
    due = sum(i.amount_ugx for i in invoices if i.status == "due")
    return {"outstanding_ugx": due, "last_payment": payments[0].model_dump() if payments else None,
        "next_invoice": next((i.model_dump() for i in invoices if i.status == "due"), None),
        "invoices": [i.model_dump() for i in invoices], "payments": [p.model_dump() for p in payments],
        "scheduled_payments": [s.model_dump() for s in scheduled]}


@superadmin_router.post("/schools/{school_id}/invoices")
def create_invoice(school_id: int, data: InvoiceIn, request: Request,
                   payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    _school_or_404(db, school_id); due = _valid_date(data.due_date)
    year = school_today().year
    existing = db.exec(select(Invoice).where(Invoice.school_id == school_id,
        Invoice.number.startswith(f"INV-{year}-"))).all()
    seq = max([int(r.number.rsplit("-", 1)[-1]) for r in existing if r.number.rsplit("-", 1)[-1].isdigit()] or [0]) + 1
    row = Invoice(school_id=school_id, number=f"INV-{year}-{seq:04d}", period=data.period.strip(),
        amount_ugx=data.amount_ugx, due_date=due, status="due")
    db.add(row); db.flush()
    audit(db, school_id, payload, "platform.invoice.created", str(row.id), row.model_dump(), "subscription",
        request.client.host if request.client else None)
    db.commit(); db.refresh(row); return {"invoice": row.model_dump()}


@superadmin_router.post("/schools/{school_id}/payments")
def record_subscription_payment(school_id: int, data: SubscriptionPaymentIn, request: Request,
                                payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    school = _school_or_404(db, school_id); extends = _valid_date(data.extends_access_to)
    if data.method not in {"mobile_money", "bank_transfer", "cash"}: raise HTTPException(status_code=400, detail="Invalid method")
    invoice = None
    if data.invoice_id:
        invoice = db.exec(select(Invoice).where(Invoice.id == data.invoice_id,
            Invoice.school_id == school_id)).first()
        if not invoice: raise HTTPException(status_code=404, detail="Invoice not found")
        if invoice.status == "paid": raise HTTPException(status_code=409, detail="Invoice is already paid")
        if data.amount_ugx < invoice.amount_ugx: raise HTTPException(status_code=400, detail="Payment does not cover the invoice amount")
        invoice.status = "paid"; invoice.paid_at = datetime.utcnow().isoformat() + "Z"; db.add(invoice)
    row = SubscriptionPayment(school_id=school_id, invoice_id=invoice.id if invoice else None,
        amount_ugx=data.amount_ugx, method=data.method, reference=data.reference,
        recorded_by=str(payload.get("sub")), extends_access_to=extends)
    school.access_end = extends; school.status = "active"; db.add(school); db.add(row); db.flush()
    audit(db, school_id, payload, "platform.subscription.payment_recorded", str(row.id),
        {"invoice_id": invoice.id if invoice else None, "amount_ugx": row.amount_ugx, "extends_access_to": extends},
        "subscription", request.client.host if request.client else None)
    db.commit(); db.refresh(row); return {"payment": row.model_dump(), "school_access_end": school.access_end}


@superadmin_router.post("/scheduled-payments/{scheduled_id}/tick")
def tick_scheduled_payment(scheduled_id: int, data: ScheduledTickIn, request: Request,
                           payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    row = db.get(ScheduledPayment, scheduled_id)
    if not row: raise HTTPException(status_code=404)
    if row.status != "scheduled": raise HTTPException(status_code=409, detail="Scheduled payment already processed or cancelled")
    school = _school_or_404(db, row.school_id); extends = _valid_date(data.extends_access_to)
    payment = SubscriptionPayment(school_id=row.school_id, amount_ugx=row.amount_ugx,
        method=row.method, reference=data.reference or f"scheduled:{row.id}", recorded_by=str(payload.get("sub")),
        extends_access_to=extends)
    row.status = "ticked_paid"; school.access_end = extends; school.status = "active"
    db.add(row); db.add(school); db.add(payment); db.flush()
    audit(db, row.school_id, payload, "platform.scheduled_payment.ticked", str(row.id),
        {"payment_id": payment.id, "amount_ugx": row.amount_ugx, "extends_access_to": extends}, "subscription",
        request.client.host if request.client else None)
    db.commit(); db.refresh(row); db.refresh(payment); return {"status": row.status, "payment": payment.model_dump()}


@superadmin_router.get("/schools/{school_id}/messages")
def superadmin_school_messages(school_id: int, payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    _school_or_404(db, school_id)
    rows = db.exec(select(SupportMessage).where(SupportMessage.school_id == school_id).order_by(SupportMessage.created_at)).all()
    return {"messages": [r.model_dump() for r in rows]}


@superadmin_router.post("/schools/{school_id}/messages/{thread_id}/reply")
def reply_support(school_id: int, thread_id: str, data: SupportReplyIn, request: Request,
                  payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    _school_or_404(db, school_id)
    original = db.exec(select(SupportMessage).where(SupportMessage.school_id == school_id,
        SupportMessage.thread_id == thread_id).order_by(SupportMessage.created_at)).first()
    if not original: raise HTTPException(status_code=404)
    row = SupportMessage(school_id=school_id, thread_id=thread_id, from_type="superadmin",
        subject=original.subject, body=data.body, status="replied")
    original.status = "replied"; db.add(original); db.add(row); db.flush()
    audit(db, school_id, payload, "platform.support.replied", thread_id, {"message_id": row.id}, "subscription",
        request.client.host if request.client else None)
    db.commit(); db.refresh(row); return {"message": row.model_dump()}


@superadmin_router.get("/platform-settings")
def get_platform_settings(payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    row = db.exec(select(PlatformSetting).where(PlatformSetting.key == "how_to_pay")).first()
    return {"how_to_pay": row.value if row else ""}


@superadmin_router.put("/platform-settings")
def put_platform_settings(data: PlatformSettingsIn, payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    row = db.exec(select(PlatformSetting).where(PlatformSetting.key == "how_to_pay")).first()
    if row: row.value = data.how_to_pay
    else: row = PlatformSetting(key="how_to_pay", value=data.how_to_pay)
    row.updated_at = datetime.utcnow().isoformat() + "Z"; db.add(row); db.commit()
    return {"how_to_pay": row.value}


__all__ = ["admin_router", "superadmin_router"]


class SmsCreditTopUp(BaseModel):
    credits: int = Field(gt=0, le=1_000_000)
    reference: str = Field(default="", max_length=120)


@superadmin_router.post("/schools/{school_id}/sms-credits")
def add_sms_credits(school_id: int, data: SmsCreditTopUp, request: Request,
                    payload=Depends(require_superadmin), db: Session=Depends(get_session)):
    school = _school_or_404(db, school_id)
    before = int(school.sms_credit_balance or 0)
    school.sms_credit_balance = before + data.credits
    db.add(school)
    audit(db, school_id, payload, "platform.sms_credits.topped_up", str(school_id),
          {"before": before, "added": data.credits, "after": school.sms_credit_balance, "reference": data.reference},
          "subscription", request.client.host if request.client else None)
    db.commit()
    return {"school_id": school_id, "sms_credit_balance": school.sms_credit_balance}
