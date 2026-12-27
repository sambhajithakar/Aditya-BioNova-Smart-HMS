"""M9.8 patient portal, advanced reports and the queue display.

Proves:
- sign-in: same reply for unknown numbers, code via the (mock) SMS outbox, wrong
  codes counted and capped, codes single-use, request rate capped per number
- a portal token reaches only its own organization and patients; staff tokens are
  refused by the portal and portal tokens by staff endpoints; sign-out revokes
- only finished records are shown (signed prescriptions, signed documents)
- booking honours working hours, slot capacity and the open-booking cap; cancel
- the feature switch turns the portal off; tenants can't see each other
- doctor performance and profit reports need report.finance and add up
- queue display shows initials, never full names
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone

import psycopg2
import pytest

from tests.conftest import PG_HOST, PG_PORT, PG_SUPERUSER, TEST_DB, _auth, register_org
from tests.test_m3_clinical_billing import _patient
from tests.test_m91_pharmacy_billing import _member

API = "/api/v1"


def _sql(stmt: str, args=()):
    conn = psycopg2.connect(host=PG_HOST, port=PG_PORT, user=PG_SUPERUSER, dbname=TEST_DB)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(stmt, args)
    conn.close()


def _code_for(client, phone: str) -> str:
    for m in client.get(f"{API}/dev/outbox?limit=50").json():
        if m["to"] == phone and "patient portal code" in m["body"]:
            return re.match(r"(\d{6})", m["body"]).group(1)
    raise AssertionError("no code in outbox")


def _sign_in(client, slug: str, phone: str) -> dict:
    _sql("UPDATE portal_otps SET created_at = created_at - interval '1 hour' WHERE phone = %s",
         (phone,))
    assert client.post(f"{API}/portal/{slug}/otp", json={"phone": phone}).status_code == 200
    r = client.post(f"{API}/portal/{slug}/verify",
                    json={"phone": phone, "code": _code_for(client, phone)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def pc(client):
    slug = f"m98-{uuid.uuid4().hex[:8]}"
    org = register_org(client, slug=slug, clinic_name="M98 Synthetic Hospital")
    h = _auth(org)
    br = client.post(f"{API}/branches", json={"name": "Main", "code": "MAIN"}, headers=h).json()
    days = [{"weekday": d, "opens_at": "09:00", "closes_at": "13:00"} for d in range(7)]
    r = client.put(f"{API}/setup/branches/{br['id']}/working-hours", json={"sessions": days},
                   headers=h)
    assert r.status_code == 200, r.text
    p1 = _patient(client, h, name="Portal Synthetic Father")
    p2 = client.post(f"{API}/patients", json={
        "full_name": "Portal Synthetic Child", "phone": "+91 " + p1["phone"], "gender": "female",
        "date_of_birth": "2015-04-01", "allow_duplicates": True}, headers=h).json()
    other = _patient(client, h, name="Portal Other Family")
    return {"slug": slug, "org": org["organization"]["id"], "h": h, "branch": br["id"],
            "p1": p1, "p2": p2, "other": other,
            "doctor": _member(client, h, slug, "doctor"),
            "billing": _member(client, h, slug, "billing")}


def test_sign_in_flow(client, pc):
    slug, phone = pc["slug"], pc["p1"]["phone"]
    assert client.get(f"{API}/portal/{slug}").json()["name"] == "M98 Synthetic Hospital"
    assert client.get(f"{API}/portal/no-such-hospital-xyz").status_code == 404
    unknown = client.post(f"{API}/portal/{slug}/otp", json={"phone": "9000000001"})
    known = client.post(f"{API}/portal/{slug}/otp", json={"phone": phone})
    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()  # no enumeration
    code = _code_for(client, phone)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    assert client.post(f"{API}/portal/{slug}/verify",
                       json={"phone": "9000000001", "code": code}).status_code == 401
    assert client.post(f"{API}/portal/{slug}/verify",
                       json={"phone": phone, "code": wrong}).status_code == 401
    ok = client.post(f"{API}/portal/{slug}/verify", json={"phone": phone, "code": code})
    assert ok.status_code == 200
    # single use
    assert client.post(f"{API}/portal/{slug}/verify",
                       json={"phone": phone, "code": code}).status_code == 401
    ph = {"Authorization": f"Bearer {ok.json()['token']}"}
    me = client.get(f"{API}/portal/{slug}/me", headers=ph).json()
    names = sorted(p["full_name"] for p in me["patients"])
    assert names == ["Portal Synthetic Child", "Portal Synthetic Father"]  # family phone
    assert me["phone_masked"].endswith(phone[-4:]) and phone not in me["phone_masked"]
    # three codes per number per 15 minutes, then refused
    assert client.post(f"{API}/portal/{slug}/otp", json={"phone": phone}).status_code == 200
    assert client.post(f"{API}/portal/{slug}/otp", json={"phone": phone}).status_code == 200
    assert client.post(f"{API}/portal/{slug}/otp", json={"phone": phone}).status_code == 429
    # logout revokes
    assert client.post(f"{API}/portal/{slug}/logout", headers=ph).status_code == 204
    assert client.get(f"{API}/portal/{slug}/me", headers=ph).status_code == 401


def test_attempt_cap(client, pc):
    slug, phone = pc["slug"], pc["other"]["phone"]
    client.post(f"{API}/portal/{slug}/otp", json={"phone": phone})
    code = _code_for(client, phone)
    wrong = f"{(int(code) + 7) % 1_000_000:06d}"
    for _ in range(5):
        assert client.post(f"{API}/portal/{slug}/verify",
                           json={"phone": phone, "code": wrong}).status_code == 401
    # even the right code no longer works after five failures
    assert client.post(f"{API}/portal/{slug}/verify",
                       json={"phone": phone, "code": code}).status_code == 401


def test_isolation_and_token_separation(client, pc):
    slug = pc["slug"]
    ph = _sign_in(client, slug, pc["p2"]["phone"])
    # staff token refused by the portal; portal token refused by staff APIs
    assert client.get(f"{API}/portal/{slug}/me", headers=pc["h"]).status_code == 401
    assert client.get(f"{API}/patients", headers=ph).status_code == 401
    # someone else's patient
    assert client.get(f"{API}/portal/{slug}/patients/{pc['other']['id']}/prescriptions",
                      headers=ph).status_code == 404
    # another tenant: the token is bound to its organization
    slug2 = f"m98b-{uuid.uuid4().hex[:6]}"
    register_org(client, slug=slug2)
    assert client.get(f"{API}/portal/{slug2}/me", headers=ph).status_code == 401
    # tampered token
    bad = {"Authorization": ph["Authorization"][:-3] + "abc"}
    assert client.get(f"{API}/portal/{slug}/me", headers=bad).status_code == 401


def test_records_only_finished(client, pc):
    slug, doc, h = pc["slug"], pc["doctor"], pc["h"]
    pid = pc["p1"]["id"]
    drug = client.get(f"{API}/prescriptions/drugs?q=paracetamol", headers=h).json()[0]
    rx = {"patient_id": pid, "diagnosis_text": "Viral fever (synthetic)", "advice": "Fluids",
          "items": [{"drug_id": drug["id"], "dose": "500 mg", "route": "oral",
                     "frequency": "TDS", "duration_days": 3}]}
    draft = client.post(f"{API}/prescriptions", json=rx, headers=doc)
    assert draft.status_code == 201, draft.text
    signed = client.post(f"{API}/prescriptions", json=rx, headers=doc).json()
    assert client.post(f"{API}/prescriptions/{signed['id']}/sign", json={},
                       headers=doc).status_code == 200
    d = client.post(f"{API}/documents", json={"patient_id": pid, "kind": "fitness_certificate",
                    "content": {"fit_from": str(date.today()), "fit_for": "Office work"}},
                    headers=doc).json()
    client.post(f"{API}/documents/{d['id']}/sign", json={"registration_number": "MMC-98"},
                headers=doc)
    client.post(f"{API}/documents", json={"patient_id": pid, "kind": "referral_letter",
                "content": {}}, headers=doc)  # draft stays hidden
    ph = _sign_in(client, slug, pc["p1"]["phone"])
    rxs = client.get(f"{API}/portal/{slug}/patients/{pid}/prescriptions", headers=ph).json()
    assert [r["id"] for r in rxs] == [signed["id"]]
    assert rxs[0]["items"][0]["dose"] == "500 mg" and rxs[0]["prescriber_name"]
    docs = client.get(f"{API}/portal/{slug}/patients/{pid}/documents", headers=ph).json()
    assert [x["kind"] for x in docs] == ["fitness_certificate"]
    assert client.get(f"{API}/portal/{slug}/patients/{pid}/lab-results",
                      headers=ph).json() == []
    assert client.get(f"{API}/portal/{slug}/patients/{pid}/invoices",
                      headers=ph).status_code == 200


def test_booking(client, pc):
    slug, branch = pc["slug"], pc["branch"]
    ph = _sign_in(client, slug, pc["p2"]["phone"])
    day = date.today() + timedelta(days=2)
    slots = client.get(f"{API}/portal/{slug}/slots?branch_id={branch}&date={day}",
                       headers=ph).json()
    free = [s for s in slots if s["available"]]
    assert free, slots
    body = {"patient_id": pc["p2"]["id"], "branch_id": branch, "reason": "Check-up"}
    # not a slot boundary
    odd = datetime.fromisoformat(free[0]["starts_at"]) + timedelta(minutes=3)
    assert client.post(f"{API}/portal/{slug}/appointments",
                       json={**body, "starts_at": odd.isoformat()}, headers=ph).status_code == 422
    made = []
    for s in free[:3]:
        r = client.post(f"{API}/portal/{slug}/appointments",
                        json={**body, "starts_at": s["starts_at"]}, headers=ph)
        assert r.status_code == 201, r.text
        made.append(r.json())
    assert made[0]["booked_online"] and made[0]["status"] == "scheduled"
    # cap of three open online bookings
    assert client.post(f"{API}/portal/{slug}/appointments",
                       json={**body, "starts_at": free[3]["starts_at"]},
                       headers=ph).status_code == 409
    # staff see it on the normal appointment list
    staff = client.get(f"{API}/appointments?patient_id={pc['p2']['id']}", headers=pc["h"])
    assert staff.status_code == 200 and len(staff.json()["items"]) >= 3
    c = client.post(f"{API}/portal/{slug}/appointments/{made[0]['id']}/cancel", headers=ph)
    assert c.status_code == 200 and c.json()["status"] == "cancelled"
    assert client.post(f"{API}/portal/{slug}/appointments/{made[0]['id']}/cancel",
                       headers=ph).status_code == 409
    mine = client.get(f"{API}/portal/{slug}/appointments", headers=ph).json()
    assert {a["id"] for a in made} <= {a["id"] for a in mine}
    # another family's patient can't be booked
    assert client.post(f"{API}/portal/{slug}/appointments", json={
        **body, "patient_id": pc["other"]["id"], "starts_at": free[3]["starts_at"]},
        headers=ph).status_code == 404


def test_feature_switch(client, pc):
    slug = pc["slug"]
    ph = _sign_in(client, slug, pc["p1"]["phone"])
    _sql("UPDATE subscriptions SET feature_overrides = coalesce(feature_overrides, '{}'::jsonb)"
         " || '{\"patient_portal\": false}'::jsonb WHERE organization_id = %s", (pc["org"],))
    try:
        assert client.get(f"{API}/portal/{slug}").status_code == 404
        assert client.get(f"{API}/portal/{slug}/me", headers=ph).status_code == 404
    finally:
        _sql("UPDATE subscriptions SET feature_overrides = feature_overrides - 'patient_portal'"
             " WHERE organization_id = %s", (pc["org"],))
    assert client.get(f"{API}/portal/{slug}/me", headers=ph).status_code == 200


def test_reports_and_queue_display(client, pc):
    h, doc, billing = pc["h"], pc["doctor"], pc["billing"]
    # doctors have report.read but not report.finance
    assert client.get(f"{API}/reports/profit", headers=doc).status_code == 403
    assert client.get(f"{API}/reports/doctor-performance", headers=doc).status_code == 403
    exp = client.post(f"{API}/expenses", json={"category": "utilities", "amount": 1500,
                      "expense_date": str(date.today()), "description": "Power (synthetic)"},
                      headers=h)
    assert exp.status_code == 201, exp.text
    p = client.get(f"{API}/reports/profit", headers=billing)
    assert p.status_code == 200, p.text
    body = p.json()
    assert body["expenses"] >= 1500
    assert body["net_profit"] == pytest.approx(
        body["revenue_net"] - body["pharmacy_cost_of_goods"] - body["expenses"], abs=0.01)
    assert {s["stream"] for s in body["streams"]} == {"opd", "pharmacy", "lab", "ipd"}
    d = client.get(f"{API}/reports/doctor-performance", headers=h)
    assert d.status_code == 200, d.text
    assert any(r["prescriptions_signed"] >= 1 for r in d.json()["rows"])
    assert client.get(f"{API}/reports/profit?from=2020-01-01&to=2026-12-31",
                      headers=h).status_code == 422  # over a year
    # queue display: initials only
    q = client.post(f"{API}/opd/queue", json={"patient_id": pc["p1"]["id"],
                    "branch_id": pc["branch"]}, headers=h)
    assert q.status_code == 201, q.text
    disp = client.get(f"{API}/opd/queue-display?branch_id={pc['branch']}", headers=h).json()
    assert disp["waiting_count"] >= 1
    row = disp["waiting"][0]
    assert row["patient_initials"] == "PS" and "Portal" not in str(disp)
    assert datetime.fromisoformat(disp["generated_at"]) <= datetime.now(timezone.utc)
