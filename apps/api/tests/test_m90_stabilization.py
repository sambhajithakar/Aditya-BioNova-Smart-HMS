"""M9.0b stabilization: retry-safe creates, patient edit conflicts, and the
dispense branch choice.

Each test reproduces a finding of the M9.0 audit (PROJECT_STATUS_REPORT.md §4)
and proves the fix: a retried request with the same Idempotency-Key returns
the first answer instead of creating a duplicate (or paying a refund twice),
a stale patient edit gets 412, and a dispense without a branch never picks a
branch whose only stock has expired.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from tests.conftest import _auth, register_org
from tests.test_m3_clinical_billing import _app_conn, _patient, _set_org
from tests.test_m5_pharmacy_lab import _dispense, _drug_id_exact, _receive


def _key() -> str:
    return f"m90-{uuid.uuid4()}"


def test_appointment_retry_does_not_duplicate(client, org_a):
    h = _auth(org_a["auth"])
    p = _patient(client, h, name="Retry Appointment")
    start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=3)
    body = {"patient_id": p["id"], "branch_id": org_a["branch"]["id"],
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(minutes=15)).isoformat(),
            "reason": "Retry check"}
    headers = {**h, "Idempotency-Key": _key()}
    first = client.post("/api/v1/appointments", json=body, headers=headers)
    assert first.status_code == 201, first.text
    retry = client.post("/api/v1/appointments", json=body, headers=headers)
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]
    listed = client.get("/api/v1/appointments", params={"patient_id": p["id"]},
                        headers=h).json()
    assert sum(1 for a in listed["items"] if a["reason"] == "Retry check") == 1


def test_encounter_retry_returns_the_same_encounter_not_a_conflict(client, org_a):
    h = _auth(org_a["auth"])
    p = _patient(client, h, name="Retry Encounter")
    body = {"patient_id": p["id"], "branch_id": org_a["branch"]["id"],
            "chief_complaint": "Cough"}
    headers = {**h, "Idempotency-Key": _key()}
    first = client.post("/api/v1/encounters", json=body, headers=headers)
    assert first.status_code == 201, first.text
    # before M9.0b: 409 "open encounter exists", parked on Android as a false conflict
    retry = client.post("/api/v1/encounters", json=body, headers=headers)
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]


def test_follow_up_retry_does_not_duplicate(client, org_a):
    h = _auth(org_a["auth"])
    p = _patient(client, h, name="Retry Follow-up")
    body = {"patient_id": p["id"], "due_date": (date.today() + timedelta(days=7)).isoformat(),
            "reason": "Review BP"}
    headers = {**h, "Idempotency-Key": _key()}
    first = client.post("/api/v1/follow-ups", json=body, headers=headers)
    assert first.status_code == 201, first.text
    retry = client.post("/api/v1/follow-ups", json=body, headers=headers)
    assert retry.json()["id"] == first.json()["id"]


def test_refund_retry_never_pays_out_twice(client, org_a):
    h = _auth(org_a["auth"])
    p = _patient(client, h, name="Retry Refund")
    inv = client.post("/api/v1/billing/invoices", json={
        "patient_id": p["id"], "branch_id": org_a["branch"]["id"],
        "items": [{"item_type": "consultation", "description": "OPD consultation",
                   "quantity": 1, "unit_price": 500, "tax_rate": 0}],
    }, headers=h).json()
    assert client.post(f"/api/v1/billing/invoices/{inv['id']}/issue",
                       headers=h).status_code == 200
    pay = client.post(f"/api/v1/billing/invoices/{inv['id']}/payments",
                      json={"amount": 500, "method": "cash"}, headers=h).json()
    headers = {**h, "Idempotency-Key": _key()}
    body = {"amount": 200, "reason": "Patient overcharged"}
    first = client.post(f"/api/v1/billing/payments/{pay['id']}/refund", json=body,
                        headers=headers)
    assert first.status_code == 201, first.text
    retry = client.post(f"/api/v1/billing/payments/{pay['id']}/refund", json=body,
                        headers=headers)
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]
    detail = client.get(f"/api/v1/billing/invoices/{inv['id']}", headers=h).json()
    assert float(detail["amount_paid"]) == 300.0  # refunded once, not twice
    # the same key on ANOTHER payment is a different request: refused
    other = client.post(f"/api/v1/billing/payments/{uuid.uuid4()}/refund", json=body,
                        headers=headers)
    assert other.status_code == 409


def test_patient_edit_with_a_stale_version_gets_412(client, org_a):
    h = _auth(org_a["auth"])
    p = _patient(client, h, name="Concurrent Edit")
    assert p["version"] == 1
    # device A edits with the version it read
    a = client.patch(f"/api/v1/patients/{p['id']}", json={"address": "Ward 1"},
                     headers={**h, "If-Match": '"1"'})
    assert a.status_code == 200, a.text
    assert a.json()["version"] == 2
    # device B still holds version 1: refused, with the current record to reconcile
    b = client.patch(f"/api/v1/patients/{p['id']}", json={"address": "Ward 9"},
                     headers={**h, "X-Base-Version": "1"})
    assert b.status_code == 412
    assert b.json()["detail"]["current_version"] == 2
    assert b.json()["detail"]["current"]["address"] == "Ward 1"
    # an older client that sends no version keeps working (no check)
    c = client.patch(f"/api/v1/patients/{p['id']}", json={"phone": "9812345678"},
                     headers=h)
    assert c.status_code == 200 and c.json()["version"] == 3
    # a no-op edit does not bump the version
    d = client.patch(f"/api/v1/patients/{p['id']}", json={}, headers=h)
    assert d.json()["version"] == 3
    bad = client.patch(f"/api/v1/patients/{p['id']}", json={"address": "x y"},
                       headers={**h, "If-Match": "abc"})
    assert bad.status_code == 400


def test_dispense_without_branch_skips_a_branch_holding_only_expired_stock(client):
    org = register_org(client, slug=f"m90-disp-{uuid.uuid4().hex[:8]}")
    h = _auth(org)
    org_id = org["organization"]["id"]
    expired_br = client.post("/api/v1/branches", json={"name": "Old Store", "code": "OLD"},
                             headers=h).json()
    good_br = client.post("/api/v1/branches", json={"name": "Main", "code": "MAIN"},
                          headers=h).json()
    drug = _drug_id_exact(client, h, "Amoxicillin")
    conn = _app_conn()
    try:
        cur = conn.cursor()
        _set_org(cur, org_id)
        cur.execute(  # expires sooner than anything else: used to win the ORDER BY
            "INSERT INTO stock_batches (organization_id, branch_id, drug_id,"
            " batch_number, expiry_date, quantity_received, unit_cost, supplier)"
            " VALUES (%s, %s, %s, 'M90-EXPIRED', CURRENT_DATE - 1, 5, 4, 'X') RETURNING id",
            (org_id, expired_br["id"], drug))
        bid = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO stock_movements (organization_id, batch_id, movement_type,"
            " direction, quantity, reason) VALUES (%s, %s, 'receive', 'in', 5, 'count')",
            (org_id, bid))
        conn.commit()
    finally:
        conn.close()
    _receive(client, h, good_br["id"], drug, "M90-GOOD", 20, days=90)
    p = _patient(client, h, name="Walk Branch")
    r = _dispense(client, h, [(drug, 3)], patient_id=p["id"])
    assert r.status_code == 201, r.text
    assert r.json()["branch_id"] == good_br["id"]
