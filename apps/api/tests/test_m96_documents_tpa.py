"""M9.6 clinical documents, insurance / TPA claims, ambulance trips, ICU flowsheet.

Proves:
- documents: drafts are edited, unknown fields and bad dates are refused, only a
  doctor signs (with registration number), required fields gate signing, a discharge
  summary is signed only after discharge and only one per admission, signed documents
  are frozen (API and DB trigger) and can only be voided with a reason
- claims: the status flow is enforced, amounts are required where the payer decides
  one, settlement cannot exceed the claim, the deduction is derived, events are
  append-only (DB)
- ambulance: a dispatched vehicle is busy until the trip ends; cancelling needs a reason
- ICU flowsheet: observations validated, immutable, voided with a reason
- RBAC and tenant isolation
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from tests.conftest import _auth, register_org
from tests.test_m3_clinical_billing import _app_conn, _expect_blocked, _patient, _set_org
from tests.test_m91_pharmacy_billing import _member


@pytest.fixture(scope="module")
def dc(client):
    slug = f"m96-{uuid.uuid4().hex[:8]}"
    org = register_org(client, slug=slug)
    h = _auth(org)
    br = client.post("/api/v1/branches", json={"name": "Main", "code": "MAIN"},
                     headers=h).json()
    ward = client.post("/api/v1/ipd/wards", json={"branch_id": br["id"], "name": "ICU",
                                                  "code": "ICU", "ward_type": "icu"},
                       headers=h).json()
    bed = client.post("/api/v1/ipd/beds", json={"ward_id": ward["id"], "label": "ICU-1"},
                      headers=h).json()
    p = _patient(client, h, name="M96 Synthetic Patient")
    adm = client.post("/api/v1/ipd/admissions", json={
        "patient_id": p["id"], "ward_id": ward["id"], "bed_id": bed["id"],
        "reason": "Severe pneumonia (synthetic)"}, headers=h)
    assert adm.status_code == 201, adm.text
    return {"slug": slug, "org": org["organization"]["id"], "h": h, "branch": br["id"],
            "patient": p, "adm": adm.json(),
            "doctor": _member(client, h, slug, "doctor"),
            "nurse": _member(client, h, slug, "nurse"),
            "recep": _member(client, h, slug, "receptionist"),
            "billing": _member(client, h, slug, "billing")}


def test_certificates_and_referral(client, dc):
    nurse, doc, recep = dc["nurse"], dc["doctor"], dc["recep"]
    pid = dc["patient"]["id"]
    assert client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "sick_leave_certificate", "content": {}},
        headers=recep).status_code == 403
    assert client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "sick_leave_certificate",
        "content": {"made_up": "x"}}, headers=nurse).status_code == 422
    assert client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "sick_leave_certificate",
        "content": {"rest_from": "tomorrow"}}, headers=nurse).status_code == 422
    assert client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "sick_leave_certificate",
        "content": {"rest_from": "2026-03-10", "rest_to": "2026-03-01"}},
        headers=nurse).status_code == 422
    d = client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "sick_leave_certificate",
        "content": {"diagnosis": "Acute gastroenteritis"}}, headers=nurse)
    assert d.status_code == 201, d.text
    d = d.json()
    assert d["doc_number"] == "DOC-000001" and set(d["missing"]) == {"rest_from", "rest_to"}
    sign = f"/api/v1/documents/{d['id']}/sign"
    assert client.post(sign, json={"registration_number": "MMC-12345"},
                       headers=nurse).status_code == 403
    r = client.post(sign, json={"registration_number": "MMC-12345"}, headers=doc)
    assert r.status_code == 422 and r.json()["detail"]["missing"] == ["rest_from", "rest_to"]
    today = date.today()
    e = client.patch(f"/api/v1/documents/{d['id']}", json={"content": {
        "rest_from": today.isoformat(), "rest_to": (today + timedelta(days=2)).isoformat()}},
        headers=nurse)
    assert e.status_code == 200 and e.json()["missing"] == []
    s = client.post(sign, json={"registration_number": "MMC-12345"}, headers=doc)
    assert s.status_code == 200, s.text
    assert s.json()["status"] == "signed" and s.json()["signer_registration"] == "MMC-12345"
    assert s.json()["signer_name"]
    assert client.patch(f"/api/v1/documents/{d['id']}", json={"content": {
        "remarks": "edited"}}, headers=doc).status_code == 409
    assert client.post(sign, json={"registration_number": "MMC-12345"},
                       headers=doc).status_code == 409

    ref = client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "referral_letter",
        "content": {"referred_to": "District Hospital, Medicine", "urgency": "soon",
                    "reason": "x", "clinical_summary": "y"}}, headers=doc)
    assert ref.status_code == 422  # urgency must be routine/urgent/emergency
    ref = client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "referral_letter",
        "content": {"referred_to": "District Hospital, Medicine", "urgency": "urgent",
                    "reason": "Needs dialysis assessment",
                    "clinical_summary": "Rising creatinine (synthetic)"}}, headers=doc).json()
    assert client.post(f"/api/v1/documents/{ref['id']}/sign",
                       json={"registration_number": "MMC-12345"}, headers=doc).status_code == 200
    v = client.post(f"/api/v1/documents/{ref['id']}/void", json={"reason": "x"}, headers=doc)
    assert v.status_code == 422
    v = client.post(f"/api/v1/documents/{ref['id']}/void",
                    json={"reason": "Issued to the wrong department"}, headers=doc)
    assert v.status_code == 200 and v.json()["status"] == "void"
    lst = client.get(f"/api/v1/documents?patient_id={pid}", headers=nurse).json()
    assert {x["kind"] for x in lst} == {"sick_leave_certificate", "referral_letter"}
    fields = client.get("/api/v1/documents/templates/fields", headers=nurse).json()
    assert fields["discharge_summary"]["course_in_hospital"] is True

    conn = _app_conn()
    with conn.cursor() as cur:
        _set_org(cur, dc["org"])
        _expect_blocked(cur, "UPDATE clinical_documents SET content = '{}' WHERE id = %s",
                        (d["id"],), "can only be voided")
        _expect_blocked(cur, "UPDATE clinical_documents SET status = 'draft' WHERE id = %s",
                        (ref["id"],), "is void")
        _expect_blocked(cur, "DELETE FROM clinical_documents WHERE id = %s", (d["id"],),
                        "permission denied")
    conn.rollback()
    conn.close()


def test_icu_flowsheet(client, dc):
    nurse, recep = dc["nurse"], dc["recep"]
    url = f"/api/v1/ipd/admissions/{dc['adm']['id']}/icu-observations"
    assert client.post(url, json={}, headers=nurse).status_code == 422  # nothing recorded
    assert client.post(url, json={"vitals": {"spo2": 88}}, headers=recep).status_code == 403
    assert client.post(url, json={"ventilator": {"fio2_pct": 10}},
                       headers=nurse).status_code == 422
    o = client.post(url, json={
        "vitals": {"bp_systolic": 96, "bp_diastolic": 58, "map_mmhg": 70, "pulse": 118,
                   "spo2": 92, "urine_ml_h": 25},
        "ventilator": {"mode": "SIMV", "fio2_pct": 60, "peep_cm_h2o": 8, "rate": 16},
        "infusions": [{"drug": "Noradrenaline", "rate": 0.1, "unit": "mcg/kg/min"}],
        "note": "synthetic"}, headers=nurse)
    assert o.status_code == 201, o.text
    assert o.json()["ventilator"]["fio2_pct"] == 60 and o.json()["vitals"]["map_mmhg"] == 70
    sheet = client.get(url, headers=dc["doctor"]).json()
    assert len(sheet) == 1 and sheet[0]["infusions"][0]["drug"] == "Noradrenaline"
    v = f"/api/v1/ipd/icu-observations/{o.json()['id']}/void"
    assert client.post(v, json={"reason": "Wrong bed"}, headers=nurse).status_code == 200
    assert client.post(v, json={"reason": "Wrong bed"}, headers=nurse).status_code == 409
    conn = _app_conn()
    with conn.cursor() as cur:
        _set_org(cur, dc["org"])
        _expect_blocked(cur, "UPDATE icu_observations SET note = 'x' WHERE id = %s",
                        (o.json()["id"],), "may only be voided")
    conn.rollback()
    conn.close()


def test_claims(client, dc):
    recep, billing, doc = dc["recep"], dc["billing"], dc["doctor"]
    pid = dc["patient"]["id"]
    assert client.post("/api/v1/tpa/payers", json={"name": "Synthetic TPA", "kind": "tpa"},
                       headers=doc).status_code == 403
    payer = client.post("/api/v1/tpa/payers", json={"name": "Synthetic TPA", "kind": "tpa",
                                                    "contact": "desk@tpa.example.com"},
                        headers=billing)
    assert payer.status_code == 201
    assert client.post("/api/v1/tpa/payers", json={"name": "Synthetic TPA", "kind": "tpa"},
                       headers=billing).status_code == 409
    pol = client.post("/api/v1/tpa/policies", json={
        "patient_id": pid, "payer_id": payer.json()["id"], "policy_number": "POL-123",
        "member_id": "M-1", "valid_from": "2026-01-01", "valid_to": "2026-12-31",
        "sum_insured": 300000}, headers=recep)
    assert pol.status_code == 201, pol.text
    assert client.get(f"/api/v1/tpa/policies?patient_id={pid}",
                      headers=billing).json()[0]["payer_name"] == "Synthetic TPA"
    c = client.post("/api/v1/tpa/claims", json={
        "admission_id": dc["adm"]["id"], "policy_id": pol.json()["id"],
        "diagnosis": "Severe pneumonia", "estimated_amount": 85000}, headers=billing)
    assert c.status_code == 201, c.text
    c = c.json()
    assert c["claim_number"] == "CLM-000001" and "preauth_requested" in c["next_statuses"]
    assert client.post("/api/v1/tpa/claims", json={
        "admission_id": dc["adm"]["id"], "policy_id": pol.json()["id"]},
        headers=billing).status_code == 409  # one open claim per admission
    t = f"/api/v1/tpa/claims/{c['id']}/transition"

    def go(to, want=200, **kw):
        r = client.post(t, json={"to_status": to, **kw}, headers=billing)
        assert r.status_code == want, r.text
        return r.json()

    go("settled", 409)
    go("preauth_requested", payer_reference="TPA-REF-9")
    go("query", 422)  # needs the payer's note
    go("query", note="Payer asked for the chest X-ray report")
    go("preauth_requested", note="X-ray report sent")
    go("preauth_approved", 422)  # amount required
    go("preauth_approved", amount=70000, note="Approved for 70,000")
    go("claim_submitted", amount=78000)
    go("settled", 422, amount=90000)  # more than claimed
    done = go("settled", amount=72000, note="UTR synthetic")
    assert done["status"] == "settled" and done["deduction_amount"] == 6000
    assert done["next_statuses"] == [] and done["payer_reference"] == "TPA-REF-9"
    assert [e["to_status"] for e in done["events"]] == [
        "preauth_requested", "query", "preauth_requested", "preauth_approved",
        "claim_submitted", "settled"]
    go("cancelled", 409, note="too late")
    assert client.get("/api/v1/tpa/claims?status=settled",
                      headers=dc["h"]).json()[0]["id"] == c["id"]
    conn = _app_conn()
    with conn.cursor() as cur:
        _set_org(cur, dc["org"])
        _expect_blocked(cur, "UPDATE claim_events SET note = 'x' WHERE claim_id = %s",
                        (c["id"],), "permission denied")
    conn.rollback()
    conn.close()


def test_ambulance(client, dc):
    recep, doc = dc["recep"], dc["doctor"]
    assert client.post("/api/v1/ambulance/vehicles", json={
        "branch_id": dc["branch"], "vehicle_number": "MH 12 AB 1234"},
        headers=doc).status_code == 403
    a = client.post("/api/v1/ambulance/vehicles", json={
        "branch_id": dc["branch"], "vehicle_number": "MH 12 AB 1234", "vehicle_type": "als",
        "driver_name": "Synthetic Driver"}, headers=recep)
    assert a.status_code == 201 and a.json()["vehicle_number"] == "MH12AB1234"
    trip = client.post("/api/v1/ambulance/trips", json={
        "branch_id": dc["branch"], "caller_name": "Synthetic caller",
        "pickup_location": "Village square (synthetic)", "destination": "Hospital"},
        headers=recep).json()
    assert trip["trip_number"] == "AMB-000001" and trip["status"] == "requested"
    act = f"/api/v1/ambulance/trips/{trip['id']}/action"
    assert client.post(act, json={"action": "dispatch"}, headers=recep).status_code == 422
    d = client.post(act, json={"action": "dispatch", "ambulance_id": a.json()["id"],
                               "odometer": 1000}, headers=recep)
    assert d.status_code == 200 and d.json()["vehicle_number"] == "MH12AB1234"
    second = client.post("/api/v1/ambulance/trips", json={
        "branch_id": dc["branch"], "pickup_location": "Highway km 12"}, headers=recep).json()
    busy = client.post(f"/api/v1/ambulance/trips/{second['id']}/action", json={
        "action": "dispatch", "ambulance_id": a.json()["id"]}, headers=recep)
    assert busy.status_code == 409 and "on_trip" in busy.json()["detail"]
    assert client.post(f"/api/v1/ambulance/vehicles/{a.json()['id']}/status",
                       json={"status": "maintenance"}, headers=recep).status_code == 409
    assert client.post(act, json={"action": "arrive"}, headers=recep).status_code == 200
    assert client.post(act, json={"action": "complete", "odometer": 900},
                       headers=recep).status_code == 422
    c = client.post(act, json={"action": "complete", "odometer": 1018,
                               "notes": "Patient handed to ER"}, headers=recep)
    assert c.status_code == 200 and c.json()["odometer_end"] == 1018
    vehicles = client.get("/api/v1/ambulance/vehicles", headers=doc).json()
    assert vehicles[0]["status"] == "available"
    cx = f"/api/v1/ambulance/trips/{second['id']}/action"
    assert client.post(cx, json={"action": "cancel"}, headers=recep).status_code == 422
    assert client.post(cx, json={"action": "cancel", "reason": "Caller went by car"},
                       headers=recep).status_code == 200
    assert client.get("/api/v1/ambulance/trips?open_only=true", headers=doc).json() == []


def test_discharge_summary_and_isolation(client, dc, auth_headers_b):
    doc, nurse = dc["doctor"], dc["nurse"]
    adm, pid = dc["adm"]["id"], dc["patient"]["id"]
    assert client.post("/api/v1/documents", json={
        "patient_id": pid, "kind": "discharge_summary", "content": {}},
        headers=doc).status_code == 422  # needs the admission
    other = _patient(client, dc["h"], name="M96 Other")
    assert client.post("/api/v1/documents", json={
        "patient_id": other["id"], "admission_id": adm, "kind": "discharge_summary",
        "content": {}}, headers=doc).status_code == 422
    ds = client.post("/api/v1/documents", json={
        "patient_id": pid, "admission_id": adm, "kind": "discharge_summary", "content": {
            "diagnosis": "Severe community-acquired pneumonia",
            "course_in_hospital": "IV antibiotics, oxygen; improved (synthetic)",
            "condition_at_discharge": "Stable", "advice": "Complete oral course"}},
        headers=nurse)
    assert ds.status_code == 201, ds.text
    assert ds.json()["content"]["presenting_complaints"] == "Severe pneumonia (synthetic)"
    assert client.post("/api/v1/documents", json={
        "patient_id": pid, "admission_id": adm, "kind": "discharge_summary", "content": {}},
        headers=nurse).status_code == 409
    sign = f"/api/v1/documents/{ds.json()['id']}/sign"
    assert client.post(sign, json={"registration_number": "MMC-12345"},
                       headers=doc).status_code == 409  # not discharged yet
    r = client.post(f"/api/v1/ipd/admissions/{adm}/discharge", json={
        "outcome": "recovered", "summary": "See discharge summary"}, headers=doc)
    assert r.status_code == 200, r.text
    s = client.post(sign, json={"registration_number": "MMC-12345"}, headers=doc)
    assert s.status_code == 200 and s.json()["discharged_at"]
    assert client.get(f"/api/v1/documents/{ds.json()['id']}",
                      headers=auth_headers_b).status_code == 404
    assert client.get("/api/v1/tpa/claims", headers=auth_headers_b).json() == []
    assert client.get("/api/v1/ambulance/vehicles", headers=auth_headers_b).json() == []
