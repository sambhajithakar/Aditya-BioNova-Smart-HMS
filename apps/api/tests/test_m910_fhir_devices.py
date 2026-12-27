"""M9.10 FHIR R4 export and the glucometer / thermometer / weighing-scale profiles.

Proves:
- GATT parsers for 0x2A18, 0x2A1C, 0x2A9D on synthetic vectors (units, conversions,
  refusal flags, malformed payloads)
- readings from the new device kinds go through capture → clinician review → vitals
- FHIR: every resource in Patient/$everything validates against the R4B models of
  fhir.resources; references resolve inside the bundle; only finished records are
  exported; permission, edition gating, tenant isolation and audit
"""
from __future__ import annotations

import uuid

import pytest
from fhir.resources.R4B.bundle import Bundle

from app.devices import gatt
from tests.conftest import _auth
from tests.test_ai1_api import _member, _register
from tests.test_m3_clinical_billing import _patient, _start_encounter
from tests.test_m71_tenancy_saas import _sql
from tests.test_m82_devices import _capture, _device

API = "/api/v1"
# synthetic vectors, built by hand from the Bluetooth SIG field layouts
GLU_MGDL = {"characteristic": "2a18", "hex": "020100ea070c1b09000078b011"}       # 120 mg/dL
GLU_MMOL = {"characteristic": "2a18", "hex": "060100ea070c1b09000041c011"}       # 6.5 mmol/L
GLU_CONTROL = {"characteristic": "2a18", "hex": "020100ea070c1b09000078b01a"}    # control soln
GLU_STRIP = {"characteristic": "2a18", "hex": "0a0100ea070c1b09000078b0110800"}  # strip error
TEMP_C = {"characteristic": "2a1c", "hex": "04740100ff06"}                       # 37.2 °C mouth
TEMP_F = {"characteristic": "2a1c", "hex": "01da0300ff"}                         # 98.6 °F
WEIGHT_KG = {"characteristic": "2a9d", "hex": "001437"}                          # 70.5 kg
WEIGHT_LB = {"characteristic": "2a9d", "hex": "01463c"}                          # 154.3 lb


def _p(v):
    return gatt.parse(v["characteristic"], v["hex"])


def test_parsers():
    g = _p(GLU_MGDL)
    assert g["values"] == {"glucose_mg_dl": 120} and g["unit"] == "mg/dL"
    assert g["exact"]["sample"] == "capillary_whole_blood"
    assert g["device_time"] == "2026-12-27T09:00:00"
    assert _p(GLU_MMOL)["values"] == {"glucose_mg_dl": 117}  # 6.5 × 18.016
    assert _p(GLU_MMOL)["exact"]["glucose"] == "6.5"
    assert "control_solution" in _p(GLU_CONTROL)["flags"]
    assert gatt.refusal_reason(_p(GLU_CONTROL))
    assert "strip_insertion_error" in _p(GLU_STRIP)["flags"]
    assert gatt.refusal_reason(_p(GLU_STRIP))
    t = _p(TEMP_C)
    assert t["values"] == {"temperature_c": 37.2} and t["exact"]["site"] == "mouth"
    assert _p(TEMP_F)["values"] == {"temperature_c": 37.0} and _p(TEMP_F)["unit"] == "°F"
    assert _p(WEIGHT_KG)["values"] == {"weight_kg": 70.5}
    assert _p(WEIGHT_LB)["values"] == {"weight_kg": 70.0}
    for bad in (("2a9d", "00ffff"),            # unsuccessful measurement
                ("2a1c", "00ffff7f00"),        # NaN temperature
                ("2a18", "000100ea070c1b090000"),  # no concentration
                ("2a1c", "00740100"),          # truncated FLOAT
                ("2a9d", "80" + "1437")):      # reserved flag bit
        with pytest.raises(gatt.GattError):
            gatt.parse(*bad)


@pytest.fixture(scope="module")
def fx(client):
    org = _register(client)  # hospital_advanced: fhir_api + medical_devices
    h = _auth(org)
    br = client.post(f"{API}/branches", json={"name": "Main", "code": "MAIN"}, headers=h).json()
    p = _patient(client, h, allergies="Penicillin", name="FHIR Synthetic Patient")
    enc = _start_encounter(client, h, p, br).json()
    return {"org": org, "h": h, "br": br, "p": p, "enc": enc}


def test_new_profiles_through_review(client, fx):
    h, enc = fx["h"], fx["enc"]
    cases = [("glucometer", GLU_MGDL, "blood_glucose_mg_dl", 120),
             ("thermometer", TEMP_C, "temperature_c", 37.2),
             ("weighing_scale", WEIGHT_KG, "weight_kg", 70.5)]
    for kind, vec, field, want in cases:
        dev = _device(client, h, kind=kind)
        # a vector of another kind is refused for this device
        wrong, _ = _capture(client, h, dev, enc, vector=TEMP_C if kind != "thermometer"
                            else WEIGHT_KG)
        assert wrong.status_code == 422
        r, _ = _capture(client, h, dev, enc, vector=vec)
        assert r.status_code == 201, r.text
        ok = client.post(f"{API}/device-readings/{r.json()['id']}/accept", headers=h,
                         json={"surface": "web", "confirm_patient": True})
        assert ok.status_code == 200, ok.text
        vit = client.get(f"{API}/encounters/{enc['id']}", headers=h).json()["vitals"]
        assert any(v[field] == want and v["device_reading_id"] == r.json()["id"] for v in vit)
    dev = _device(client, h, kind="glucometer")
    refused, _ = _capture(client, h, dev, enc, vector=GLU_CONTROL)
    assert refused.status_code == 422 and "control_solution" in refused.text
    # manual glucose entry is range-checked
    assert client.post(f"{API}/encounters/{enc['id']}/vitals", headers=h,
                       json={"blood_glucose_mg_dl": 5}).status_code == 422


def _ids(bundle: dict) -> set[str]:
    return {f"{e['resource']['resourceType']}/{e['resource']['id']}" for e in bundle["entry"]}


def test_fhir_everything_validates(client, fx):
    h, p, enc = fx["h"], fx["p"], fx["enc"]
    client.post(f"{API}/encounters/{enc['id']}/vitals", headers=h, json={
        "bp_systolic": 128, "bp_diastolic": 82, "pulse": 76, "spo2": 98, "temperature_c": 37.1})
    client.post(f"{API}/encounters/{enc['id']}/diagnoses", headers=h, json={
        "code": "J06.9", "label": "Acute upper respiratory infection"})
    drug = client.get(f"{API}/prescriptions/drugs?q=paracetamol", headers=h).json()[0]
    rx = client.post(f"{API}/prescriptions", headers=h, json={
        "patient_id": p["id"], "encounter_id": enc["id"], "diagnosis_text": "URI",
        "items": [{"drug_id": drug["id"], "dose": "500 mg", "route": "oral",
                   "frequency": "TDS", "duration_days": 3}]}).json()
    client.post(f"{API}/prescriptions", headers=h, json={  # unsigned draft: not exported
        "patient_id": p["id"], "items": [{"drug_id": drug["id"], "dose": "1 g", "route": "oral",
                                          "frequency": "OD", "duration_days": 1}]})
    assert client.post(f"{API}/prescriptions/{rx['id']}/sign", headers=h,
                       json={}).status_code == 200

    meta = client.get(f"{API}/fhir/R4/metadata", headers=h)
    assert meta.status_code == 200 and meta.headers["content-type"].startswith(
        "application/fhir+json")
    assert meta.json()["fhirVersion"] == "4.0.1"

    r = client.get(f"{API}/fhir/R4/Patient/{p['id']}/$everything", headers=h)
    assert r.status_code == 200, r.text
    b = r.json()
    Bundle.model_validate(b)  # structural validation of every resource (R4B models)
    kinds = [e["resource"]["resourceType"] for e in b["entry"]]
    assert kinds[0] == "Patient"
    for k in ("Encounter", "Observation", "Condition", "AllergyIntolerance",
              "MedicationRequest"):
        assert k in kinds, k
    assert kinds.count("MedicationRequest") == 1  # the draft is not exported
    ids = _ids(b)
    for e in b["entry"]:  # every internal reference resolves inside the bundle
        res = e["resource"]
        for key in ("subject", "patient", "encounter"):
            if key in res:
                assert res[key]["reference"] in ids, (res["resourceType"], key)
    loinc = {c["code"] for e in b["entry"] if e["resource"]["resourceType"] == "Observation"
             for c in e["resource"]["code"].get("coding", [])}
    assert {"85354-9", "8867-4", "59408-5", "8310-5", "2339-0"} <= loinc
    cond = next(e["resource"] for e in b["entry"] if e["resource"]["resourceType"] == "Condition")
    assert cond["code"]["coding"][0]["system"] == "http://hl7.org/fhir/sid/icd-10"

    pat = client.get(f"{API}/fhir/R4/Patient/{p['id']}", headers=h).json()
    from fhir.resources.R4B.patient import Patient
    Patient.model_validate(pat)
    sys_ = pat["identifier"][0]["system"]
    found = client.get(f"{API}/fhir/R4/Patient?identifier={sys_}|{p['uhid']}", headers=h).json()
    assert found["total"] == 1 and found["entry"][0]["resource"]["id"] == p["id"]
    none = client.get(f"{API}/fhir/R4/Patient?identifier=urn:other|{p['uhid']}", headers=h)
    assert none.json()["total"] == 0
    missing = client.get(f"{API}/fhir/R4/Patient/{uuid.uuid4()}", headers=h)
    assert missing.status_code == 404 and missing.json()["resourceType"] == "OperationOutcome"
    acts = {a for (a,) in _sql("SELECT action FROM audit_events WHERE organization_id = %s",
                               (fx["org"]["organization"]["id"],))}
    assert {"fhir.export", "fhir.read", "fhir.search"} <= acts


def test_fhir_access_rules(client, fx):
    p = fx["p"]
    recep = _member(client, fx["h"], "receptionist")
    assert client.get(f"{API}/fhir/R4/Patient/{p['id']}/$everything",
                      headers=recep).status_code == 403
    other = _register(client)
    assert client.get(f"{API}/fhir/R4/Patient/{p['id']}",
                      headers=_auth(other)).status_code == 404
    starter = _register(client, plan="clinic_starter")  # edition without fhir_api
    assert client.get(f"{API}/fhir/R4/metadata", headers=_auth(starter)).status_code == 403
