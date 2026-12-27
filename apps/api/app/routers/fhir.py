"""HL7 FHIR R4 read API (M9.10): CapabilityStatement, Patient read/search and
Patient/$everything. JSON only (``application/fhir+json``). Every export is
audited. Feature ``fhir_api``; permission ``fhir.read``.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auditing import record_event
from ..db import get_db
from ..deps import Principal, get_client_ip, require_permission
from ..models import Patient
from ..services.fhir import bundle, everything, patient_resource, uhid_system

router = APIRouter(prefix="/fhir/R4", tags=["fhir"])
FHIR_JSON = "application/fhir+json"


def _fhir(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, media_type=FHIR_JSON)


def _outcome(status: int, code: str, text: str) -> JSONResponse:
    return _fhir({"resourceType": "OperationOutcome",
                  "issue": [{"severity": "error", "code": code, "diagnostics": text}]}, status)


def _base(request: Request) -> str:
    return str(request.url_for("fhir_metadata")).rsplit("/metadata", 1)[0]


@router.get("/metadata", name="fhir_metadata")
def metadata(request: Request,
             principal: Principal = Depends(require_permission("fhir.read"))) -> JSONResponse:
    return _fhir({
        "resourceType": "CapabilityStatement", "status": "active", "kind": "instance",
        "date": "2026-12-27", "fhirVersion": "4.0.1", "format": ["json"],
        "software": {"name": "Aditya BioNova Smart HMS"},
        "implementation": {"description": "Read-only patient record export", "url": _base(request)},
        "rest": [{"mode": "server", "resource": [
            {"type": "Patient", "interaction": [{"code": "read"}, {"code": "search-type"}],
             "searchParam": [{"name": "identifier", "type": "token"}],
             "operation": [{"name": "everything",
                            "definition": "http://hl7.org/fhir/OperationDefinition/"
                                          "Patient-everything"}]},
        ] + [{"type": t} for t in ("Encounter", "Observation", "Condition", "AllergyIntolerance",
                                   "MedicationRequest", "DiagnosticReport")]}],
    })


def _patient(db: Session, principal: Principal, patient_id: str) -> Patient | None:
    try:
        pid = uuid.UUID(patient_id)
    except ValueError:
        return None
    p = db.get(Patient, pid)
    if p is None or p.organization_id != principal.organization_id or p.status == "merged":
        return None
    return p


def _audit(db: Session, principal: Principal, request: Request, what: str, pid) -> None:
    record_event(db, action=f"fhir.{what}", organization_id=str(principal.organization_id),
                 actor_user_id=str(principal.user_id), resource_type="patient",
                 resource_id=str(pid), ip_address=get_client_ip(request))


@router.get("/Patient/{patient_id}")
def read_patient(patient_id: str, request: Request,
                 principal: Principal = Depends(require_permission("fhir.read")),
                 db: Session = Depends(get_db, scope="function")) -> JSONResponse:
    p = _patient(db, principal, patient_id)
    if p is None:
        return _outcome(404, "not-found", "Patient not found")
    _audit(db, principal, request, "read", p.id)
    return _fhir(patient_resource(p, principal.organization_id))


@router.get("/Patient")
def search_patient(request: Request, identifier: str = Query(min_length=3, max_length=120),
                   principal: Principal = Depends(require_permission("fhir.read")),
                   db: Session = Depends(get_db, scope="function")) -> JSONResponse:
    system, _, value = identifier.rpartition("|")
    if system and system != uhid_system(principal.organization_id):
        return _fhir(bundle([], _base(request)))
    p = db.scalar(select(Patient).where(Patient.organization_id == principal.organization_id,
                                        Patient.uhid == value, Patient.status != "merged"))
    if p is not None:
        _audit(db, principal, request, "search", p.id)
    return _fhir(bundle([patient_resource(p, principal.organization_id)] if p else [],
                        _base(request)))


@router.get("/Patient/{patient_id}/$everything")
def patient_everything(patient_id: str, request: Request,
                       principal: Principal = Depends(require_permission("fhir.read")),
                       db: Session = Depends(get_db, scope="function")) -> JSONResponse:
    p = _patient(db, principal, patient_id)
    if p is None:
        return _outcome(404, "not-found", "Patient not found")
    res = everything(db, principal.organization_id, p)
    _audit(db, principal, request, "export", p.id)
    return _fhir(bundle(res, _base(request)))
