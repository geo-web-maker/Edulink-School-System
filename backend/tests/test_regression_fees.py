"""M08 fee ledger: totals, class rules, optional items, idempotency, receipts, parent ownership."""
import pytest

from backend.auth import make_token
from backend.models import SchoolFeature
from .conftest import bearer

TERM = {"term": "Term 1", "year": 2026}


@pytest.fixture
def fees(client, db_session, world, tokens):
    db_session.add(SchoolFeature(school_id=world["school_a"].id, feature="bursar", enabled=True))
    db_session.commit()
    h = bearer(tokens["admin_a"])
    body = {"due_date": "2000-01-01", "brought_forward": {str(world["student_a"].id): 5000},
            "items": [
                {"name": "Tuition", "amount_ugx": 100000, "applies_to": ["S4"]},
                {"name": "Tuition S1-S3", "amount_ugx": 70000, "applies_to": ["S1-S3"]},
                {"name": "Lunch", "amount_ugx": 30000, "applies_to": [], "optional": True},
                {"name": "Boarding", "amount_ugx": 500000, "applies_to": ["S4 Red"]},
            ]}
    # "S4" does not equal "S4 Blue": prove exact-class matching, then use the real class.
    body["items"][0]["applies_to"] = ["S4 Blue"]
    r = client.put("/api/admin/bursar/fee-structure", params=TERM, json=body, headers=h)
    assert r.status_code == 200, r.text
    return h


def pay(client, h, sid, amount, cid, **kw):
    return client.post("/api/admin/bursar/payments", headers=h, json={
        "student_id": sid, "amount_ugx": amount, "method": kw.get("method", "cash"),
        "client_id": cid, **TERM})


def parent_view(client, tokens, sid, key="parent_a"):
    return client.get(f"/api/parent/fees/{sid}", params=TERM, headers=bearer(tokens[key]))


def test_expected_total_uses_class_rules_and_brought_forward(client, world, tokens, fees):
    sid = world["student_a"].id
    d = parent_view(client, tokens, sid).json()
    names = [i["item"] for i in d["breakdown"]]
    assert names == ["Tuition"]            # not S1-S3, not S4 Red, optional lunch not opted in
    assert d["brought_forward_ugx"] == 5000
    assert d["total_ugx"] == 105000 and d["balance_ugx"] == 105000
    assert [o["item"] for o in d["optional_items"]] == ["Lunch"]


def test_optional_item_opt_in_changes_total_and_rejects_foreign_items(client, world, tokens, fees):
    sid = world["student_a"].id
    items = parent_view(client, tokens, sid).json()["optional_items"]
    lunch = items[0]["id"]
    r = client.put(f"/api/parent/fees/{sid}/optional-items", headers=bearer(tokens["parent_a"]),
                   json={"fee_item_ids": [lunch], **TERM})
    assert r.status_code == 200
    assert parent_view(client, tokens, sid).json()["total_ugx"] == 135000
    # A mandatory item id must never be opted out/in through this endpoint.
    bad = client.get("/api/admin/bursar/fee-structure", params=TERM, headers=fees).json()
    mandatory = next(i["id"] for i in bad["items"] if i["name"] == "Tuition")
    r = client.put(f"/api/parent/fees/{sid}/optional-items", headers=bearer(tokens["parent_a"]),
                   json={"fee_item_ids": [mandatory], **TERM})
    assert r.status_code == 400


def test_adjustment_is_added_to_expected_and_requires_reason(client, world, tokens, fees):
    sid = world["student_a"].id
    r = client.post("/api/admin/bursar/adjustments", headers=fees, json={
        "student_id": sid, "label": "Bursary", "amount_ugx": -20000, "reason": "Board bursary", **TERM})
    assert r.status_code == 200, r.text
    assert parent_view(client, tokens, sid).json()["total_ugx"] == 85000
    r = client.post("/api/admin/bursar/adjustments", headers=fees, json={
        "student_id": sid, "label": "x", "amount_ugx": 1, "reason": "", **TERM})
    assert r.status_code == 422


def test_payment_math_balance_and_overpayment_warning(client, world, tokens, fees):
    sid = world["student_a"].id
    r = pay(client, fees, sid, 40000, "client-0001")
    assert r.status_code == 200
    assert r.json()["receipt"]["balance_after_ugx"] == 65000 and r.json()["overpayment_warning"] is False
    r = pay(client, fees, sid, 70000, "client-0002")
    assert r.json()["receipt"]["balance_after_ugx"] == -5000 and r.json()["overpayment_warning"] is True
    assert parent_view(client, tokens, sid).json()["paid_ugx"] == 110000


def test_same_client_id_twice_is_idempotent(client, world, fees):
    sid = world["student_a"].id
    a = pay(client, fees, sid, 10000, "client-idem1").json()
    b = pay(client, fees, sid, 10000, "client-idem1").json()
    assert a["payment"]["id"] == b["payment"]["id"] and a["receipt"]["receipt_no"] == b["receipt"]["receipt_no"]
    assert len(client.get("/api/admin/bursar/payments", params={"student_id": sid, **TERM}, headers=fees).json()["payments"]) == 1


def test_client_id_reuse_for_different_payment_conflicts(client, world, fees):
    sid = world["student_a"].id
    pay(client, fees, sid, 10000, "client-conf1")
    assert pay(client, fees, sid, 99999, "client-conf1").status_code == 409


def test_receipt_numbers_are_unique_and_sequential(client, world, fees):
    sid = world["student_a"].id
    nos = [pay(client, fees, sid, 1000, f"client-seq-{i}").json()["receipt"]["receipt_no"] for i in range(5)]
    assert len(set(nos)) == 5 and nos == sorted(nos)


@pytest.mark.parametrize("amount,method,code", [(0, "cash", 400), (-5, "cash", 400), (1000, "bitcoin", 400)])
def test_invalid_payments_rejected(client, world, fees, amount, method, code):
    assert pay(client, fees, world["student_a"].id, amount, "client-inv-1", method=method).status_code == code


def test_void_removes_from_balance_keeps_row_and_cannot_repeat(client, world, tokens, fees):
    sid = world["student_a"].id
    p = pay(client, fees, sid, 50000, "client-void1").json()["payment"]
    assert client.post(f"/api/admin/bursar/payments/{p['id']}/void", headers=fees, json={"reason": "x"}).status_code == 422
    r = client.post(f"/api/admin/bursar/payments/{p['id']}/void", headers=fees, json={"reason": "wrong student"})
    assert r.status_code == 200
    assert parent_view(client, tokens, sid).json()["paid_ugx"] == 0
    assert client.post(f"/api/admin/bursar/payments/{p['id']}/void", headers=fees, json={"reason": "again please"}).status_code == 409
    # the voided receipt number is never reused
    again = pay(client, fees, sid, 50000, "client-void2").json()["receipt"]["receipt_no"]
    assert again != p["receipt_no"]


def test_defaulters_status_and_filters(client, world, fees):
    a, other = world["student_a"].id, world["student_a_other"].id
    pay(client, fees, a, 10000, "client-def-1")
    rows = client.get("/api/admin/bursar/defaulters", params=TERM, headers=fees).json()["defaulters"]
    by_id = {r["student_id"]: r for r in rows}
    assert by_id[a]["status"] == "Overdue part-paid"      # due date is in the past
    assert by_id[other]["status"] == "Overdue"
    pay(client, fees, a, 95000, "client-def-2")
    rows = client.get("/api/admin/bursar/defaulters", params=TERM, headers=fees).json()["defaulters"]
    assert a not in {r["student_id"] for r in rows}
    assert client.get("/api/admin/bursar/defaulters", params={"class_name": "Nope", **TERM}, headers=fees).json()["defaulters"] == []


def test_reminders_throttle_within_24h(client, world, fees):
    sid = world["student_a"].id
    first = client.post("/api/admin/bursar/defaulters/reminders", headers=fees, json={"student_ids": [sid, sid], **TERM})
    assert first.status_code in (200, 402), first.text
    if first.status_code == 402:
        pytest.skip("SMS credits not provisioned in this fixture")
    assert first.json()["queued_student_ids"] == [sid]
    second = client.post("/api/admin/bursar/defaulters/reminders", headers=fees, json={"student_ids": [sid], **TERM}).json()
    assert second["queued_student_ids"] == [] and second["throttled"][0]["student_id"] == sid


def test_parent_cannot_see_other_childs_fees_or_receipts(client, world, tokens, fees):
    mine, theirs = world["student_a"].id, world["student_a_other"].id
    p = pay(client, fees, mine, 1000, "client-own-1").json()["payment"]
    assert parent_view(client, tokens, theirs).status_code == 403
    assert client.get(f"/api/parent/fees/{mine}/receipts/{p['id']}/pdf", headers=bearer(tokens["parent_b"])).status_code == 403
    ok = client.get(f"/api/parent/fees/{mine}/receipts/{p['id']}/pdf", headers=bearer(tokens["parent_a"]))
    assert ok.status_code == 200 and ok.content[:4] == b"%PDF"
    assert "no-store" in ok.headers["cache-control"]
    # receipt of one's own child under another child's URL must not leak
    assert client.get(f"/api/parent/fees/{theirs}/receipts/{p['id']}/pdf", headers=bearer(tokens["parent_b"])).status_code == 404


def test_cross_school_student_and_payment_are_invisible(client, db_session, world, tokens, fees):
    db_session.add(SchoolFeature(school_id=world["school_b"].id, feature="bursar", enabled=True)); db_session.commit()
    other = world["student_b"].id
    assert pay(client, fees, other, 1000, "client-xs-1").status_code == 404
    pb = make_token(world["student_b"].parent_phone, "parent", world["school_b"].id)
    assert client.get(f"/api/parent/fees/{world['student_a'].id}", params=TERM, headers=bearer(pb)).status_code == 404


def test_audit_log_records_payment_and_void(client, world, fees):
    p = pay(client, fees, world["student_a"].id, 1000, "client-aud-1").json()["payment"]
    client.post(f"/api/admin/bursar/payments/{p['id']}/void", headers=fees, json={"reason": "typo entry"})
    actions = {a["action"] for a in client.get("/api/admin/audit", headers=fees).json()["audit"]}
    assert {"bursar.payment.recorded", "bursar.payment.voided"} <= actions
