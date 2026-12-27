"""HL7 FHIR R4 mapping (M9.10) for a patient's record.

Read-only export of finished data: the patient, OPD consultations and IPD
admissions (Encounter), vital signs (Observation, LOINC), diagnoses (Condition,
ICD-10 when the code looks like one), recorded allergies (AllergyIntolerance,
free text), signed prescriptions (MedicationRequest) and released lab results
(DiagnosticReport + Observation, local test codes).

Not an ABDM integration: no ABHA linking, consent artefacts or HIP/HIU flows —
those need ABDM sandbox credentials (owner decision). Structure is checked in
the tests against the R4B models of ``fhir.resources``; conformance to an
Indian implementation guide (NRCeS) has not been validated.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Admission, DrugCatalog, Encounter, EncounterDiagnosis, EncounterVitals, LabOrder, LabResult,
    LabTestCatalog, Patient, Prescription, PrescriptionItem, User,
)

LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
OBS_CAT = "http://terminology.hl7.org/CodeSystem/observation-category"
ACT = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
ICD10 = "http://hl7.org/fhir/sid/icd-10"
_ICD_RE = re.compile(r"^[A-Z][0-9]{2}(\.[0-9A-Z]{1,4})?$")

# (column, LOINC code, display, UCUM unit)
VITALS = [
    ("pulse", "8867-4", "Heart rate", "/min"),
    ("temperature_c", "8310-5", "Body temperature", "Cel"),
    ("spo2", "59408-5", "Oxygen saturation in Arterial blood by Pulse oximetry", "%"),
    ("respiratory_rate", "9279-1", "Respiratory rate", "/min"),
    ("weight_kg", "29463-7", "Body weight", "kg"),
    ("height_cm", "8302-2", "Body height", "cm"),
    # point-of-care glucose (glucometer or manual); not a vital sign in FHIR terms
    ("blood_glucose_mg_dl", "2339-0", "Glucose [Mass/volume] in Blood", "mg/dL"),
]


def _iso(v: datetime | None) -> str | None:
    if v is None:
        return None
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.isoformat()


def uhid_system(org_id: uuid.UUID) -> str:
    return f"urn:aditya-bionova-hms:{org_id}:uhid"


def patient_resource(p: Patient, org_id: uuid.UUID) -> dict:
    r: dict = {
        "resourceType": "Patient", "id": str(p.id),
        "identifier": [{"system": uhid_system(org_id), "value": p.uhid}],
        "active": p.status == "active",
        "name": [{"text": p.full_name}],
        "gender": p.gender if p.gender in ("male", "female", "other", "unknown") else "unknown",
    }
    if p.date_of_birth:
        r["birthDate"] = p.date_of_birth.isoformat()
    if p.phone:
        r["telecom"] = [{"system": "phone", "value": p.phone, "use": "mobile"}]
    if p.address:
        r["address"] = [{"text": p.address}]
    return r


def _ref(kind: str, rid) -> dict:
    return {"reference": f"{kind}/{rid}"}


def _qty(value, unit: str) -> dict:
    return {"value": float(value), "unit": unit, "system": UCUM, "code": unit}


def _vital_obs(v: EncounterVitals, patient_ref: dict, enc_ref: dict) -> list[dict]:
    base = {"status": "final", "subject": patient_ref, "encounter": enc_ref,
            "effectiveDateTime": _iso(v.recorded_at),
            "category": [{"coding": [{"system": OBS_CAT, "code": "vital-signs",
                                      "display": "Vital Signs"}]}]}
    out = []
    if v.bp_systolic is not None and v.bp_diastolic is not None:
        out.append({"resourceType": "Observation", "id": f"{v.id}-bp", **base,
                    "code": {"coding": [{"system": LOINC, "code": "85354-9",
                                         "display": "Blood pressure panel"}]},
                    "component": [
                        {"code": {"coding": [{"system": LOINC, "code": "8480-6",
                                              "display": "Systolic blood pressure"}]},
                         "valueQuantity": _qty(v.bp_systolic, "mm[Hg]")},
                        {"code": {"coding": [{"system": LOINC, "code": "8462-4",
                                              "display": "Diastolic blood pressure"}]},
                         "valueQuantity": _qty(v.bp_diastolic, "mm[Hg]")}]})
    for col, code, display, unit in VITALS:
        val = getattr(v, col)
        if val is not None:
            obs = {"resourceType": "Observation", "id": f"{v.id}-{code}", **base,
                   "code": {"coding": [{"system": LOINC, "code": code, "display": display}]},
                   "valueQuantity": _qty(val, unit)}
            if col == "blood_glucose_mg_dl":
                obs["category"] = [{"coding": [{"system": OBS_CAT, "code": "laboratory",
                                                "display": "Laboratory"}]}]
            out.append(obs)
    return out


def everything(db: Session, org_id: uuid.UUID, p: Patient) -> list[dict]:
    """All exportable resources for one patient (the patient first)."""
    pref = _ref("Patient", p.id)
    res: list[dict] = [patient_resource(p, org_id)]
    if (p.allergies or "").strip():
        res.append({"resourceType": "AllergyIntolerance", "id": f"{p.id}-allergy",
                    "clinicalStatus": {"coding": [{
                        "system": "http://terminology.hl7.org/CodeSystem/"
                                  "allergyintolerance-clinical", "code": "active"}]},
                    "verificationStatus": {"coding": [{
                        "system": "http://terminology.hl7.org/CodeSystem/"
                                  "allergyintolerance-verification", "code": "unconfirmed"}]},
                    "code": {"text": p.allergies.strip()}, "patient": pref})

    users: dict[uuid.UUID, str] = {}

    def who(uid):
        if uid and uid not in users:
            users[uid] = db.scalar(select(User.full_name).where(User.id == uid)) or ""
        return {"display": users[uid]} if uid and users.get(uid) else None

    encs = db.scalars(select(Encounter).where(Encounter.organization_id == org_id,
                                              Encounter.patient_id == p.id)
                      .order_by(Encounter.started_at)).all()
    for e in encs:
        ref = _ref("Encounter", e.id)
        enc = {"resourceType": "Encounter", "id": str(e.id),
               "status": "finished" if e.status == "completed" else "in-progress",
               "class": {"system": ACT, "code": "AMB", "display": "ambulatory"},
               "subject": pref, "period": {"start": _iso(e.started_at)}}
        if e.ended_at:
            enc["period"]["end"] = _iso(e.ended_at)
        if e.chief_complaint:
            enc["reasonCode"] = [{"text": e.chief_complaint[:300]}]
        if who(e.provider_user_id):
            enc["participant"] = [{"individual": who(e.provider_user_id)}]
        res.append(enc)
        for v in db.scalars(select(EncounterVitals).where(EncounterVitals.encounter_id == e.id)
                            .order_by(EncounterVitals.recorded_at)).all():
            res.extend(_vital_obs(v, pref, ref))
        for d in db.scalars(select(EncounterDiagnosis).where(
                EncounterDiagnosis.encounter_id == e.id)).all():
            code = {"text": d.label}
            if _ICD_RE.match(d.code or ""):
                code["coding"] = [{"system": ICD10, "code": d.code, "display": d.label}]
            ver = {"confirmed": "confirmed", "suspected": "provisional",
                   "ruled_out": "refuted"}.get(d.status, "unconfirmed")
            res.append({"resourceType": "Condition", "id": str(d.id),
                        "verificationStatus": {"coding": [{
                            "system": "http://terminology.hl7.org/CodeSystem/"
                                      "condition-ver-status", "code": ver}]},
                        "category": [{"coding": [{
                            "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                            "code": "encounter-diagnosis"}]}],
                        "code": code, "subject": pref, "encounter": ref,
                        "recordedDate": _iso(d.created_at)})

    for a in db.scalars(select(Admission).where(Admission.organization_id == org_id,
                                                Admission.patient_id == p.id)
                        .order_by(Admission.admitted_at)).all():
        enc = {"resourceType": "Encounter", "id": str(a.id),
               "status": "finished" if a.status == "discharged" else "in-progress",
               "class": {"system": ACT, "code": "IMP", "display": "inpatient encounter"},
               "subject": pref, "period": {"start": _iso(a.admitted_at)}}
        if a.discharged_at:
            enc["period"]["end"] = _iso(a.discharged_at)
        if a.reason:
            enc["reasonCode"] = [{"text": a.reason[:300]}]
        res.append(enc)

    rxs = db.scalars(select(Prescription).where(
        Prescription.organization_id == org_id, Prescription.patient_id == p.id,
        Prescription.status == "signed").order_by(Prescription.signed_at)).all()
    for rx in rxs:
        items = db.execute(select(PrescriptionItem, DrugCatalog.generic_name)
                           .join(DrugCatalog, DrugCatalog.id == PrescriptionItem.drug_id)
                           .where(PrescriptionItem.prescription_id == rx.id)).all()
        for it, drug in items:
            mr = {"resourceType": "MedicationRequest", "id": str(it.id), "status": "active",
                  "intent": "order", "medicationCodeableConcept": {"text": drug},
                  "subject": pref, "authoredOn": _iso(rx.signed_at),
                  "groupIdentifier": {"value": str(rx.id)},
                  "dosageInstruction": [{"text": " · ".join(x for x in (
                      it.dose, it.route, it.frequency, f"{it.duration_days} days",
                      it.instructions) if x)}]}
            if rx.encounter_id:
                mr["encounter"] = _ref("Encounter", rx.encounter_id)
            if who(rx.prescriber_user_id):
                mr["requester"] = who(rx.prescriber_user_id)
            res.append(mr)

    orders = db.scalars(select(LabOrder).where(LabOrder.organization_id == org_id,
                                               LabOrder.patient_id == p.id)
                        .order_by(LabOrder.created_at)).all()
    for o in orders:
        rows = db.execute(select(LabResult, LabTestCatalog)
                          .join(LabTestCatalog, LabTestCatalog.id == LabResult.test_id)
                          .where(LabResult.order_id == o.id, LabResult.status == "released")
                          ).all()
        if not rows:
            continue
        obs_refs = []
        for r, test in rows:
            obs = {"resourceType": "Observation", "id": str(r.id), "status": "final",
                   "category": [{"coding": [{"system": OBS_CAT, "code": "laboratory",
                                             "display": "Laboratory"}]}],
                   "code": {"coding": [{"system": "urn:aditya-bionova-hms:lab-test",
                                        "code": test.code, "display": test.name}],
                            "text": test.name},
                   "subject": pref, "issued": _iso(r.released_at)}
            if r.value_numeric is not None:
                obs["valueQuantity"] = {"value": float(r.value_numeric), "unit": r.unit or ""}
            elif r.value_text:
                obs["valueString"] = r.value_text
            if r.reference_range:
                obs["referenceRange"] = [{"text": r.reference_range}]
            flag = {"low": "L", "high": "H", "critical": "AA", "abnormal": "A",
                    "normal": "N"}.get(r.flag or "")
            if flag:
                obs["interpretation"] = [{"coding": [{
                    "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                    "code": flag}]}]
            if o.encounter_id:
                obs["encounter"] = _ref("Encounter", o.encounter_id)
            res.append(obs)
            obs_refs.append(_ref("Observation", r.id))
        last = max((r.released_at for r, _ in rows if r.released_at), default=None)
        res.append({"resourceType": "DiagnosticReport", "id": str(o.id), "status": "final",
                    "category": [{"coding": [{
                        "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                        "code": "LAB"}]}],
                    "code": {"text": "Laboratory report"}, "subject": pref,
                    "issued": _iso(last), "result": obs_refs})
    return res


def bundle(resources: list[dict], base: str, kind: str = "searchset") -> dict:
    entries = []
    for i, r in enumerate(resources):
        e = {"fullUrl": f"{base}/{r['resourceType']}/{r['id']}", "resource": r}
        if kind == "searchset":
            e["search"] = {"mode": "match" if i == 0 else "include"}
        entries.append(e)
    b = {"resourceType": "Bundle", "id": str(uuid.uuid4()), "type": kind,
         "timestamp": datetime.now(timezone.utc).isoformat(), "entry": entries}
    if kind == "searchset":
        b["total"] = 1 if resources else 0
    return b
