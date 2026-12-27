"""M9.4 / M9.5 emergency, operation theatre and nursing (MAR, intake/output, care plans).

Proves:
- emergency: unidentified arrival, triage order on the board, MLC recorded once and
  never un-marked (API and DB), disposition closes the visit, admission link checked,
  idempotent registration, MLC register
- theatre: no double booking per room, WHO checklist in order with every item
  confirmed, no start before sign in + time out, no finish before sign out and the
  operative note, notes and checklists immutable in the database
- nursing: only a prescriber writes or stops an order; administrations are
  immutable, a dose not given needs a reason; intake/output daily balance with
  voids; care plans resolve once
- RBAC and tenant isolation
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import _auth, register_org
from tests.test_m3_clinical_billing import _app_conn, _expect_blocked, _patient, _set_org
from tests.test_m91_pharmacy_billing import _member

ALL_SIGN_IN = {k: True for k in ("identity_confirmed", "site_marked", "consent_signed",
                                 "anaesthesia_check_done", "pulse_oximeter_on", "allergy_known",
                                 "airway_risk_assessed", "blood_loss_risk_assessed")}
ALL_TIME_OUT = {k: True for k in ("team_introduced", "patient_procedure_site_confirmed",
                                  "antibiotic_prophylaxis_considered", "critical_events_reviewed",
                                  "imaging_displayed_if_needed")}
ALL_SIGN_OUT = {k: True for k in ("procedure_recorded", "counts_correct", "specimen_labelled",
                                  "equipment_problems_addressed", "recovery_plan_reviewed")}


@pytest.fixture(scope="module")
def hc(client):
    slug = f"m94-{uuid.uuid4().hex[:8]}"
    org = register_org(client, slug=slug)
    h = _auth(org)
    br = client.post("/api/v1/branches", json={"name": "Main", "code": "MAIN"},
                     headers=h).json()
    ward = client.post("/api/v1/ipd/wards", json={"branch_id": br["id"], "name": "Surgical",
                                                  "code": "SW1"}, headers=h).json()
    bed = client.post("/api/v1/ipd/beds", json={"ward_id": ward["id"], "label": "SW1-1"},
                      headers=h).json()
    p = _patient(client, h, name="M94 Synthetic Patient")
    adm = client.post("/api/v1/ipd/admissions", json={
        "patient_id": p["id"], "ward_id": ward["id"], "bed_id": bed["id"],
        "reason": "Elective surgery (synthetic)"}, headers=h)
    assert adm.status_code == 201, adm.text
    return {"slug": slug, "org": org["organization"]["id"], "h": h, "branch": br["id"],
            "patient": p, "adm": adm.json(),
            "doctor": _member(client, h, slug, "doctor"),
            "nurse": _member(client, h, slug, "nurse"),
            "recep": _member(client, h, slug, "receptionist"),
            "billing": _member(client, h, slug, "billing")}


# =========================================================================== emergency
def test_emergency_flow(client, hc):
    h, nurse, doc, recep = hc["h"], hc["nurse"], hc["doctor"], hc["recep"]
    # reception registers an unidentified road-traffic arrival (idempotent)
    body = {"branch_id": hc["branch"], "unidentified_label": "Unknown male, ~30 y",
            "arrival_mode": "ambulance", "chief_complaint": "Road traffic accident"}
    r1 = client.post("/api/v1/er/visits", json=body,
                     headers={**recep, "Idempotency-Key": "er-1"})
    r2 = client.post("/api/v1/er/visits", json=body,
                     headers={**recep, "Idempotency-Key": "er-1"})
    assert r1.status_code == 201, r1.text
    assert r2.json()["id"] == r1.json()["id"] and r1.json()["er_number"] == "ER-000001"
    v = r1.json()
    assert client.post("/api/v1/er/visits", json={"branch_id": hc["branch"],
                       "chief_complaint": "x pain"}, headers=recep).status_code == 422
    minor = client.post("/api/v1/er/visits", json={
        "branch_id": hc["branch"], "patient_id": hc["patient"]["id"],
        "chief_complaint": "Minor cut"}, headers=recep).json()

    # reception cannot triage
    assert client.post(f"/api/v1/er/visits/{v['id']}/triage", json={"level": 1},
                       headers=recep).status_code == 403
    # cannot treat or dispose before triage
    assert client.post(f"/api/v1/er/visits/{v['id']}/status", json={
        "status": "in_treatment"}, headers=nurse).status_code == 409
    t = client.post(f"/api/v1/er/visits/{minor['id']}/triage", json={"level": 4},
                    headers=nurse)
    assert t.status_code == 200
    t = client.post(f"/api/v1/er/visits/{v['id']}/triage", json={
        "level": 1, "vitals": {"bp_systolic": 82, "bp_diastolic": 50, "pulse": 128,
                               "spo2": 91, "gcs": 12}, "note": "Hypotensive"}, headers=nurse)
    assert t.status_code == 200, t.text
    assert t.json()["vitals"]["spo2"] == 91
    assert client.post(f"/api/v1/er/visits/{v['id']}/triage", json={
        "level": 1, "vitals": {"spo2": 140}}, headers=nurse).status_code == 422

    board = client.get("/api/v1/er/board", headers=recep).json()
    assert [b["id"] for b in board][:2] == [v["id"], minor["id"]]  # most urgent first

    # medico-legal case: once, never un-marked
    m = client.post(f"/api/v1/er/visits/{v['id']}/mlc", json={
        "mlc_number": "MLC/2026/001", "police_station": "Synthetic PS",
        "details": "RTA, brought by ambulance; police informed (synthetic)"}, headers=doc)
    assert m.status_code == 200 and m.json()["is_mlc"] is True
    assert client.post(f"/api/v1/er/visits/{v['id']}/mlc", json={
        "details": "again again"}, headers=doc).status_code == 409

    # identify the patient, then admit (admission must be this patient's)
    other = _patient(client, h, name="M94 Other Patient")
    assert client.post(f"/api/v1/er/visits/{v['id']}/dispose", json={
        "disposition": "admitted", "note": "to surgical ward",
        "admission_id": hc["adm"]["id"]}, headers=doc).status_code == 409  # not linked
    assert client.post(f"/api/v1/er/visits/{v['id']}/link-patient", json={
        "patient_id": other["id"]}, headers=doc).status_code == 200
    assert client.post(f"/api/v1/er/visits/{v['id']}/link-patient", json={
        "patient_id": other["id"]}, headers=doc).status_code == 409
    assert client.post(f"/api/v1/er/visits/{v['id']}/dispose", json={
        "disposition": "admitted", "note": "to surgical ward",
        "admission_id": hc["adm"]["id"]}, headers=doc).status_code == 422  # other patient
    d = client.post(f"/api/v1/er/visits/{v['id']}/dispose", json={
        "disposition": "referred", "note": "Referred to district trauma centre"},
        headers=doc)
    assert d.status_code == 200 and d.json()["status"] == "referred"
    assert client.post(f"/api/v1/er/visits/{v['id']}/triage", json={"level": 2},
                       headers=nurse).status_code == 409  # closed
    n = client.post(f"/api/v1/er/visits/{v['id']}/notes", json={
        "text": "Handover call made to receiving hospital"}, headers=nurse)
    assert n.status_code == 200
    kinds = [e["kind"] for e in n.json()["events"]]
    assert kinds.count("triage") == 1 and "mlc" in kinds and "link" in kinds, kinds

    reg = client.get("/api/v1/er/mlc-register", headers=doc).json()
    assert [x["mlc_number"] for x in reg] == ["MLC/2026/001"]
    assert reg[0]["patient_name"] == "M94 Other Patient"
    assert v["id"] not in [b["id"] for b in client.get("/api/v1/er/board", headers=doc).json()]
    assert client.get("/api/v1/er/board", headers=hc["billing"]).status_code == 403

    # database: MLC cannot be un-marked, closed visit cannot be reopened, no deletes
    conn = _app_conn()
    with conn.cursor() as cur:
        _set_org(cur, hc["org"])
        _expect_blocked(cur, "UPDATE er_visits SET is_mlc = false WHERE id = %s", (v["id"],),
                        "cannot be un-marked")
        _expect_blocked(cur, "UPDATE er_visits SET status = 'waiting' WHERE id = %s",
                        (v["id"],), "is closed")
        _expect_blocked(cur, "DELETE FROM er_visits WHERE id = %s", (v["id"],),
                        "permission denied")
        _expect_blocked(cur, "UPDATE er_events SET text = 'x' WHERE visit_id = %s",
                        (v["id"],), "permission denied")
    conn.rollback()
    conn.close()


# ==================================================================== operation theatre
def test_theatre_flow(client, hc):
    h, doc, nurse, recep = hc["h"], hc["doctor"], hc["nurse"], hc["recep"]
    room = client.post("/api/v1/ot/rooms", json={"branch_id": hc["branch"], "code": "ot1",
                                                 "name": "Theatre 1"}, headers=h)
    assert room.status_code == 201 and room.json()["code"] == "OT1"
    assert client.post("/api/v1/ot/rooms", json={"branch_id": hc["branch"], "code": "OT1",
                                                 "name": "dup"}, headers=h).status_code == 409
    start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(hours=1)
    body = {"room_id": room.json()["id"], "patient_id": hc["patient"]["id"],
            "admission_id": hc["adm"]["id"], "procedure_name": "Laparoscopic appendicectomy",
            "surgeon_name": "Dr Synthetic", "anaesthesia_type": "general",
            "scheduled_start": start.isoformat(),
            "scheduled_end": (start + timedelta(hours=2)).isoformat()}
    assert client.post("/api/v1/ot/bookings", json=body, headers=recep).status_code == 403
    b = client.post("/api/v1/ot/bookings", json=body, headers=doc)
    assert b.status_code == 201, b.text
    b = b.json()
    assert b["next_checklist"] == "sign_in" and b["room_code"] == "OT1"
    overlap = {**body, "scheduled_start": (start + timedelta(hours=1)).isoformat(),
               "scheduled_end": (start + timedelta(hours=3)).isoformat()}
    r = client.post("/api/v1/ot/bookings", json=overlap, headers=doc)
    assert r.status_code == 409 and "OT1 is booked" in r.json()["detail"]
    back_to_back = {**body, "scheduled_start": (start + timedelta(hours=2)).isoformat(),
                    "scheduled_end": (start + timedelta(hours=3)).isoformat()}
    later = client.post("/api/v1/ot/bookings", json=back_to_back, headers=doc)
    assert later.status_code == 201
    bad = {**body, "scheduled_end": start.isoformat()}
    assert client.post("/api/v1/ot/bookings", json=bad, headers=doc).status_code == 422

    sched = client.get(f"/api/v1/ot/schedule?day={start.date().isoformat()}",
                       headers=recep).json()
    assert {x["id"] for x in sched} >= {b["id"], later.json()["id"]}

    url = f"/api/v1/ot/bookings/{b['id']}"
    assert client.post(f"{url}/start", headers=nurse).status_code == 409  # no checklist
    assert client.post(f"{url}/checklist", json={"phase": "time_out", "items": ALL_TIME_OUT},
                       headers=nurse).status_code == 409  # out of order
    partial = {**ALL_SIGN_IN, "consent_signed": False}
    r = client.post(f"{url}/checklist", json={"phase": "sign_in", "items": partial},
                    headers=nurse)
    assert r.status_code == 422 and r.json()["detail"]["unconfirmed"] == ["consent_signed"]
    assert client.post(f"{url}/checklist", json={"phase": "sign_in",
                       "items": {**ALL_SIGN_IN, "made_up": True}},
                       headers=nurse).status_code == 422
    assert client.post(f"{url}/checklist", json={"phase": "sign_in", "items": ALL_SIGN_IN},
                       headers=nurse).status_code == 200
    assert client.post(f"{url}/checklist", json={"phase": "sign_out", "items": ALL_SIGN_OUT},
                       headers=nurse).status_code == 409
    assert client.post(f"{url}/checklist", json={"phase": "time_out", "items": ALL_TIME_OUT},
                       headers=doc).status_code == 200
    assert client.post(f"{url}/notes", json={"note_type": "operative", "text": "early"},
                       headers=doc).status_code == 409  # not started
    s = client.post(f"{url}/start", headers=doc)
    assert s.status_code == 200 and s.json()["status"] == "in_progress"
    assert client.post(f"{url}/cancel", json={"reason": "late"},
                       headers=doc).status_code == 409
    assert client.post(f"{url}/checklist", json={"phase": "sign_out", "items": ALL_SIGN_OUT},
                       headers=nurse).status_code == 200
    assert client.post(f"{url}/complete", headers=doc).status_code == 409  # no op note
    assert client.post(f"{url}/notes", json={
        "note_type": "operative",
        "text": "Synthetic note: appendix removed, haemostasis secured"},
        headers=doc).status_code == 201
    c = client.post(f"{url}/complete", headers=doc)
    assert c.status_code == 200, c.text
    done = c.json()
    assert done["status"] == "completed" and done["next_checklist"] is None
    assert [x["phase"] for x in done["checklists"]] == ["sign_in", "time_out", "sign_out"]

    lu = f"/api/v1/ot/bookings/{later.json()['id']}"
    assert client.post(f"{lu}/cancel", json={"reason": "x"}, headers=doc).status_code == 422
    cx = client.post(f"{lu}/cancel", json={"reason": "Patient unfit (synthetic)"}, headers=doc)
    assert cx.status_code == 200 and cx.json()["next_checklist"] is None

    conn = _app_conn()
    with conn.cursor() as cur:
        _set_org(cur, hc["org"])
        _expect_blocked(cur, "UPDATE ot_notes SET text = 'edited' WHERE booking_id = %s",
                        (b["id"],), "permission denied")
        _expect_blocked(cur, "UPDATE ot_checklists SET note = 'x' WHERE booking_id = %s",
                        (b["id"],), "permission denied")
    conn.rollback()
    conn.close()


# ============================================================================= nursing
def test_mar_io_care_plans(client, hc):
    doc, nurse = hc["doctor"], hc["nurse"]
    adm = hc["adm"]["id"]
    order = {"drug_name": "Paracetamol 1 g", "dose": "1 g", "route": "iv",
             "frequency": "every 6 hours"}
    assert client.post(f"/api/v1/ipd/admissions/{adm}/mar", json=order,
                       headers=nurse).status_code == 403  # nurses do not prescribe
    assert client.post(f"/api/v1/ipd/admissions/{adm}/mar", json={**order, "route": "x"},
                       headers=doc).status_code == 422
    o = client.post(f"/api/v1/ipd/admissions/{adm}/mar", json=order, headers=doc)
    assert o.status_code == 201, o.text
    oid = o.json()["id"]
    g = client.post(f"/api/v1/ipd/mar/{oid}/administer", json={},
                    headers={**nurse, "Idempotency-Key": f"mar-{oid}-1"})
    g2 = client.post(f"/api/v1/ipd/mar/{oid}/administer", json={},
                     headers={**nurse, "Idempotency-Key": f"mar-{oid}-1"})
    assert g.status_code == 201, g.text
    assert len(g2.json()["administrations"]) == 1  # replay, not a second dose
    assert g.json()["administrations"][0]["dose_given"] == "1 g"
    assert client.post(f"/api/v1/ipd/mar/{oid}/administer", json={"status": "held"},
                       headers=nurse).status_code == 422  # reason required
    h2 = client.post(f"/api/v1/ipd/mar/{oid}/administer", json={
        "status": "held", "note": "Patient nil by mouth; doctor informed"}, headers=nurse)
    assert h2.status_code == 201 and len(h2.json()["administrations"]) == 2
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    assert client.post(f"/api/v1/ipd/mar/{oid}/administer", json={
        "administered_at": future}, headers=nurse).status_code == 422
    assert client.post(f"/api/v1/ipd/mar/{oid}/stop", json={"reason": "afebrile"},
                       headers=nurse).status_code == 403
    st = client.post(f"/api/v1/ipd/mar/{oid}/stop", json={"reason": "Afebrile for 48 h"},
                     headers=doc)
    assert st.status_code == 200 and st.json()["status"] == "stopped"
    assert client.post(f"/api/v1/ipd/mar/{oid}/administer", json={},
                       headers=nurse).status_code == 409
    mar = client.get(f"/api/v1/ipd/admissions/{adm}/mar", headers=nurse).json()
    assert mar[0]["stop_reason"] == "Afebrile for 48 h"

    # intake / output
    for kind, route, ml in (("intake", "iv", 1000), ("intake", "oral", 500),
                            ("output", "urine", 900), ("output", "drain", 50)):
        r = client.post(f"/api/v1/ipd/admissions/{adm}/io", json={
            "kind": kind, "route": route, "volume_ml": ml}, headers=nurse)
        assert r.status_code == 201, r.text
    # a retried entry with the same Idempotency-Key is recorded once
    key = {**nurse, "Idempotency-Key": f"io-{adm}"}
    first = client.post(f"/api/v1/ipd/admissions/{adm}/io", json={
        "kind": "intake", "route": "oral", "volume_ml": 150}, headers=key)
    again = client.post(f"/api/v1/ipd/admissions/{adm}/io", json={
        "kind": "intake", "route": "oral", "volume_ml": 150}, headers=key)
    assert first.status_code == 201 and again.json()["id"] == first.json()["id"]
    assert client.post(f"/api/v1/ipd/admissions/{adm}/io", json={
        "kind": "intake", "route": "oral", "volume_ml": 999}, headers=key).status_code == 409
    client.post(f"/api/v1/ipd/io/{first.json()['id']}/void", json={"reason": "Test entry"},
                headers=nurse)
    assert client.post(f"/api/v1/ipd/admissions/{adm}/io", json={
        "kind": "intake", "route": "urine", "volume_ml": 10}, headers=nurse).status_code == 422
    assert client.post(f"/api/v1/ipd/admissions/{adm}/io", json={
        "kind": "output", "route": "urine", "volume_ml": 0}, headers=nurse).status_code == 422
    wrong = client.post(f"/api/v1/ipd/admissions/{adm}/io", json={
        "kind": "output", "route": "urine", "volume_ml": 5000}, headers=nurse).json()
    assert client.post(f"/api/v1/ipd/io/{wrong['id']}/void", json={"reason": "Typo"},
                       headers=nurse).status_code == 200
    assert client.post(f"/api/v1/ipd/io/{wrong['id']}/void", json={"reason": "Typo"},
                       headers=nurse).status_code == 409
    day = client.get(f"/api/v1/ipd/admissions/{adm}/io", headers=doc).json()[0]
    assert (day["intake_ml"], day["output_ml"], day["balance_ml"]) == (1500, 950, 550)
    assert day["by_route"]["output:urine"] == 900 and len(day["entries"]) == 6

    # care plans
    cp = client.post(f"/api/v1/ipd/admissions/{adm}/care-plans", json={
        "problem": "Acute post-operative pain", "goal": "Pain score under 3 within 24 h",
        "interventions": "Assess pain 4-hourly; give prescribed analgesia; positioning"},
        headers=nurse)
    assert cp.status_code == 201
    u = client.patch(f"/api/v1/ipd/care-plans/{cp.json()['id']}", json={
        "evaluation": "Pain 2/10 at 18 h", "status": "resolved"}, headers=nurse)
    assert u.status_code == 200 and u.json()["resolved_at"]
    assert client.patch(f"/api/v1/ipd/care-plans/{cp.json()['id']}", json={
        "evaluation": "x"}, headers=nurse).status_code == 409
    assert client.get(f"/api/v1/ipd/admissions/{adm}/care-plans",
                      headers=hc["billing"]).status_code == 403

    conn = _app_conn()
    with conn.cursor() as cur:
        _set_org(cur, hc["org"])
        _expect_blocked(cur, "UPDATE mar_administrations SET status = 'given' "
                        "WHERE order_id = %s", (oid,), "permission denied")
        _expect_blocked(cur, "UPDATE mar_orders SET dose = '2 g' WHERE id = %s", (oid,),
                        "only stopped")
        _expect_blocked(cur, "UPDATE io_entries SET volume_ml = 1 WHERE admission_id = %s",
                        (adm,), "may only be voided")
    conn.rollback()
    conn.close()


def test_tenant_isolation(client, hc, auth_headers_b):
    visits = client.get("/api/v1/er/board", headers=hc["h"]).json()
    if visits:
        assert client.get(f"/api/v1/er/visits/{visits[0]['id']}",
                          headers=auth_headers_b).status_code == 404
    assert client.get(f"/api/v1/ipd/admissions/{hc['adm']['id']}/mar",
                      headers=auth_headers_b).status_code == 404
    assert all(r["code"] != "OT1" for r in client.get("/api/v1/ot/rooms",
                                                       headers=auth_headers_b).json())
