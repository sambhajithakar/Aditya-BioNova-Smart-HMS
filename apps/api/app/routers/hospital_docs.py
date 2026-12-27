"""M9.6 clinical documents, insurance / TPA claims, ambulance trips and ICU flowsheet.

* Documents (feature ``consultation``): discharge summary, sick-leave and fitness
  certificates, referral letter. A draft is written by clinical staff, signed by a
  doctor with their registration number, then frozen (database trigger); a signed
  document can only be voided with a reason. The software never writes the content.
* Insurance / TPA (feature ``insurance_tpa``): payers, patient policies and a claim
  per admission moving through pre-authorisation, query, submission and settlement.
  Tracking only: no insurer or TPA portal is connected, and settlement amounts are
  recorded as reported by the payer (money is received through billing as usual).
* Ambulance (feature ``emergency``): fleet and trip log; a dispatched vehicle is
  busy until the trip completes or is cancelled.
* ICU flowsheet (feature ``nursing``): hourly observations, immutable, void with reason.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auditing import record_event
from ..db import get_db
from ..deps import Principal, get_client_ip, get_correlation_id, require_permission
from ..models import Admission, Branch, Organization, Patient, User
from ..models_hospital import Ambulance, AmbulanceTrip, ClaimEvent, ClinicalDocument, \
    ErVisit, IcuObservation, InsuranceClaim, InsurancePolicy, TpaPayer
from ..schemas_hospital import AMOUNT_FIELD, CLAIM_FLOW, DOC_FIELDS, AmbulanceIn, \
    AmbulanceOut, AmbulanceStatusIn, ClaimEventOut, ClaimIn, ClaimOut, ClaimTransitionIn, \
    DocumentIn, DocumentOut, DocumentPatch, DocumentSignIn, DocumentVoidIn, IcuObsIn, \
    IcuObsOut, IoVoidIn, PayerIn, PayerOut, PolicyIn, PolicyOut, TripActionIn, TripIn, \
    TripOut, _validate_content, missing_fields
from ..services.pharmacy_billing import next_number

docs_router = APIRouter(prefix="/documents", tags=["clinical-documents"])
tpa_router = APIRouter(prefix="/tpa", tags=["insurance-tpa"])
amb_router = APIRouter(prefix="/ambulance", tags=["ambulance"])
icu_router = APIRouter(prefix="/ipd", tags=["icu"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(db, request, principal, action, rtype, rid, meta=None):
    record_event(db, action=action, organization_id=str(principal.organization_id),
                 actor_user_id=str(principal.user_id), resource_type=rtype,
                 resource_id=str(rid), metadata=meta or {},
                 correlation_id=get_correlation_id(request), ip_address=get_client_ip(request))


def _own(db: Session, model, principal: Principal, row_id: uuid.UUID, what: str, lock=False):
    q = select(model).where(model.id == row_id,
                            model.organization_id == principal.organization_id)
    row = db.scalar(q.with_for_update() if lock else q)
    if row is None:
        raise HTTPException(status_code=404, detail=f"{what} not found")
    return row


def _f(v) -> float | None:
    return None if v is None else float(v)


# ========================================================================== documents

def _doc_out(db: Session, d: ClinicalDocument) -> DocumentOut:
    out = DocumentOut.model_validate(d)
    p = db.get(Patient, d.patient_id)
    out.patient_name, out.patient_uhid = (p.full_name, p.uhid) if p else ("", "")
    out.missing = missing_fields(d.kind, d.content) if d.status == "draft" else []
    org = db.get(Organization, d.organization_id)
    out.organization_name = org.name if org else ""
    if d.admission_id:
        a = db.get(Admission, d.admission_id)
        if a:
            out.admitted_at, out.discharged_at = a.admitted_at, a.discharged_at
    return out


@docs_router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_document(payload: DocumentIn, request: Request,
                    principal: Principal = Depends(require_permission("document.write")),
                    db: Session = Depends(get_db, scope="function")) -> DocumentOut:
    _own(db, Patient, principal, payload.patient_id, "Patient")
    content = {k: v.strip() for k, v in payload.content.items()}
    if payload.admission_id:
        a = _own(db, Admission, principal, payload.admission_id, "Admission")
        if a.patient_id != payload.patient_id:
            raise HTTPException(status_code=422, detail="Admission is not for this patient")
        if payload.kind == "discharge_summary":
            if db.scalar(select(ClinicalDocument.id).where(
                    ClinicalDocument.admission_id == a.id,
                    ClinicalDocument.kind == "discharge_summary",
                    ClinicalDocument.status != "void")):
                raise HTTPException(status_code=409,
                                    detail="This admission already has a discharge summary")
            content.setdefault("presenting_complaints", a.reason)
    d = ClinicalDocument(organization_id=principal.organization_id,
                         patient_id=payload.patient_id, admission_id=payload.admission_id,
                         doc_number=next_number(db, principal.organization_id, prefix="DOC",
                                                table="clinical_documents", column="doc_number"),
                         kind=payload.kind, content=content, created_by=principal.user_id,
                         updated_by=principal.user_id)
    db.add(d)
    db.flush()
    _audit(db, request, principal, "document.create", "clinical_document", d.id,
           {"kind": d.kind, "number": d.doc_number})
    db.refresh(d)
    out = _doc_out(db, d)
    db.commit()
    return out


@docs_router.get("", response_model=list[DocumentOut])
def list_documents(patient_id: uuid.UUID | None = None, admission_id: uuid.UUID | None = None,
                   kind: str | None = None, limit: int = Query(default=50, ge=1, le=200),
                   principal: Principal = Depends(require_permission("document.read")),
                   db: Session = Depends(get_db, scope="function")) -> list[DocumentOut]:
    q = select(ClinicalDocument).where(
        ClinicalDocument.organization_id == principal.organization_id)
    if patient_id:
        q = q.where(ClinicalDocument.patient_id == patient_id)
    if admission_id:
        q = q.where(ClinicalDocument.admission_id == admission_id)
    if kind:
        q = q.where(ClinicalDocument.kind == kind)
    rows = db.scalars(q.order_by(ClinicalDocument.created_at.desc()).limit(limit)).all()
    return [_doc_out(db, d) for d in rows]


@docs_router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: uuid.UUID,
                 principal: Principal = Depends(require_permission("document.read")),
                 db: Session = Depends(get_db, scope="function")) -> DocumentOut:
    return _doc_out(db, _own(db, ClinicalDocument, principal, doc_id, "Document"))


@docs_router.patch("/{doc_id}", response_model=DocumentOut)
def edit_document(doc_id: uuid.UUID, payload: DocumentPatch,
                  principal: Principal = Depends(require_permission("document.write")),
                  db: Session = Depends(get_db, scope="function")) -> DocumentOut:
    d = _own(db, ClinicalDocument, principal, doc_id, "Document", lock=True)
    if d.status != "draft":
        raise HTTPException(status_code=409, detail=f"Document is {d.status}; it cannot change")
    merged = {**d.content, **{k: v.strip() for k, v in payload.content.items()}}
    try:
        _validate_content(d.kind, merged)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    d.content, d.updated_by, d.updated_at = merged, principal.user_id, _now()
    db.flush()
    out = _doc_out(db, d)
    db.commit()
    return out


@docs_router.post("/{doc_id}/sign", response_model=DocumentOut)
def sign_document(doc_id: uuid.UUID, payload: DocumentSignIn, request: Request,
                  principal: Principal = Depends(require_permission("document.sign")),
                  db: Session = Depends(get_db, scope="function")) -> DocumentOut:
    d = _own(db, ClinicalDocument, principal, doc_id, "Document", lock=True)
    if d.status != "draft":
        raise HTTPException(status_code=409, detail=f"Document is {d.status}")
    missing = missing_fields(d.kind, d.content)
    if missing:
        raise HTTPException(status_code=422, detail={"message": "Fill these fields first",
                                                     "missing": missing})
    if d.kind == "discharge_summary":
        a = db.get(Admission, d.admission_id)
        if a is None or a.status != "discharged":
            raise HTTPException(status_code=409,
                                detail="Sign the discharge summary after the discharge")
    user = db.get(User, principal.user_id)
    d.status, d.signed_by, d.signed_at = "signed", principal.user_id, _now()
    d.signer_name = user.full_name if user else ""
    d.signer_registration = payload.registration_number.strip()
    d.updated_at = _now()
    _audit(db, request, principal, "document.sign", "clinical_document", d.id,
           {"kind": d.kind, "number": d.doc_number})
    db.flush()
    out = _doc_out(db, d)
    db.commit()
    return out


@docs_router.post("/{doc_id}/void", response_model=DocumentOut)
def void_document(doc_id: uuid.UUID, payload: DocumentVoidIn, request: Request,
                  principal: Principal = Depends(require_permission("document.sign")),
                  db: Session = Depends(get_db, scope="function")) -> DocumentOut:
    d = _own(db, ClinicalDocument, principal, doc_id, "Document", lock=True)
    if d.status == "void":
        raise HTTPException(status_code=409, detail="Document is already void")
    d.status, d.void_reason = "void", payload.reason.strip()
    d.voided_by, d.voided_at, d.updated_at = principal.user_id, _now(), _now()
    _audit(db, request, principal, "document.void", "clinical_document", d.id,
           {"reason": d.void_reason})
    db.flush()
    out = _doc_out(db, d)
    db.commit()
    return out


@docs_router.get("/templates/fields", response_model=dict[str, dict[str, bool]])
def document_fields(principal: Principal = Depends(require_permission("document.read"))
                    ) -> dict[str, dict[str, bool]]:
    return DOC_FIELDS


# ===================================================================== insurance / TPA

@tpa_router.post("/payers", response_model=PayerOut, status_code=status.HTTP_201_CREATED)
def add_payer(payload: PayerIn, request: Request,
              principal: Principal = Depends(require_permission("tpa.manage")),
              db: Session = Depends(get_db, scope="function")) -> PayerOut:
    name = payload.name.strip()
    if db.scalar(select(TpaPayer.id).where(TpaPayer.organization_id == principal.organization_id,
                                           TpaPayer.name == name)):
        raise HTTPException(status_code=409, detail="A payer with this name exists")
    p = TpaPayer(organization_id=principal.organization_id, name=name, kind=payload.kind,
                 contact=payload.contact.strip())
    db.add(p)
    db.flush()
    _audit(db, request, principal, "tpa.payer.create", "tpa_payer", p.id, {"name": name})
    db.refresh(p)
    out = PayerOut.model_validate(p)
    db.commit()
    return out


@tpa_router.get("/payers", response_model=list[PayerOut])
def list_payers(principal: Principal = Depends(require_permission("tpa.read")),
                db: Session = Depends(get_db, scope="function")) -> list[PayerOut]:
    return [PayerOut.model_validate(p) for p in db.scalars(select(TpaPayer).where(
        TpaPayer.organization_id == principal.organization_id).order_by(TpaPayer.name)).all()]


def _policy_out(db: Session, p: InsurancePolicy) -> PolicyOut:
    out = PolicyOut.model_validate(p)
    payer = db.get(TpaPayer, p.payer_id)
    out.payer_name = payer.name if payer else ""
    return out


@tpa_router.post("/policies", response_model=PolicyOut, status_code=status.HTTP_201_CREATED)
def add_policy(payload: PolicyIn, request: Request,
               principal: Principal = Depends(require_permission("tpa.manage")),
               db: Session = Depends(get_db, scope="function")) -> PolicyOut:
    _own(db, Patient, principal, payload.patient_id, "Patient")
    _own(db, TpaPayer, principal, payload.payer_id, "Payer")
    if db.scalar(select(InsurancePolicy.id).where(
            InsurancePolicy.organization_id == principal.organization_id,
            InsurancePolicy.payer_id == payload.payer_id,
            InsurancePolicy.patient_id == payload.patient_id,
            InsurancePolicy.policy_number == payload.policy_number.strip())):
        raise HTTPException(status_code=409, detail="This policy is already recorded")
    p = InsurancePolicy(organization_id=principal.organization_id,
                        patient_id=payload.patient_id, payer_id=payload.payer_id,
                        policy_number=payload.policy_number.strip(),
                        member_id=payload.member_id.strip(),
                        holder_name=payload.holder_name.strip(), valid_from=payload.valid_from,
                        valid_to=payload.valid_to,
                        sum_insured=None if payload.sum_insured is None
                        else Decimal(str(payload.sum_insured)),
                        created_by=principal.user_id)
    db.add(p)
    db.flush()
    _audit(db, request, principal, "tpa.policy.create", "insurance_policy", p.id)
    db.refresh(p)
    out = _policy_out(db, p)
    db.commit()
    return out


@tpa_router.get("/policies", response_model=list[PolicyOut])
def list_policies(patient_id: uuid.UUID,
                  principal: Principal = Depends(require_permission("tpa.read")),
                  db: Session = Depends(get_db, scope="function")) -> list[PolicyOut]:
    rows = db.scalars(select(InsurancePolicy).where(
        InsurancePolicy.organization_id == principal.organization_id,
        InsurancePolicy.patient_id == patient_id)).all()
    return [_policy_out(db, p) for p in rows]


def _claim_out(db: Session, c: InsuranceClaim, events: bool = False) -> ClaimOut:
    out = ClaimOut.model_validate(c)
    pol = db.get(InsurancePolicy, c.policy_id)
    if pol:
        out.policy_number = pol.policy_number
        payer = db.get(TpaPayer, pol.payer_id)
        out.payer_name = payer.name if payer else ""
        pat = db.get(Patient, pol.patient_id)
        out.patient_name, out.patient_uhid = (pat.full_name, pat.uhid) if pat else ("", "")
    out.next_statuses = list(CLAIM_FLOW.get(c.status, ()))
    if events:
        out.events = [ClaimEventOut.model_validate(e) for e in db.scalars(
            select(ClaimEvent).where(ClaimEvent.claim_id == c.id)
            .order_by(ClaimEvent.created_at, ClaimEvent.id)).all()]
    return out


@tpa_router.post("/claims", response_model=ClaimOut, status_code=status.HTTP_201_CREATED)
def open_claim(payload: ClaimIn, request: Request,
               principal: Principal = Depends(require_permission("tpa.manage")),
               db: Session = Depends(get_db, scope="function")) -> ClaimOut:
    a = _own(db, Admission, principal, payload.admission_id, "Admission")
    pol = _own(db, InsurancePolicy, principal, payload.policy_id, "Policy")
    if pol.patient_id != a.patient_id:
        raise HTTPException(status_code=422, detail="Policy is not the admitted patient's")
    if not pol.is_active:
        raise HTTPException(status_code=409, detail="Policy is inactive")
    if db.scalar(select(InsuranceClaim.id).where(
            InsuranceClaim.admission_id == a.id,
            InsuranceClaim.status.notin_(("cancelled", "claim_rejected", "preauth_rejected")))):
        raise HTTPException(status_code=409, detail="This admission already has an open claim")
    c = InsuranceClaim(organization_id=principal.organization_id, admission_id=a.id,
                       policy_id=pol.id,
                       claim_number=next_number(db, principal.organization_id, prefix="CLM",
                                                table="insurance_claims",
                                                column="claim_number"),
                       diagnosis=payload.diagnosis.strip(), procedure=payload.procedure.strip(),
                       estimated_amount=None if payload.estimated_amount is None
                       else Decimal(str(payload.estimated_amount)),
                       created_by=principal.user_id)
    db.add(c)
    db.flush()
    _audit(db, request, principal, "tpa.claim.create", "insurance_claim", c.id,
           {"number": c.claim_number})
    db.refresh(c)
    out = _claim_out(db, c, events=True)
    db.commit()
    return out


@tpa_router.get("/claims", response_model=list[ClaimOut])
def list_claims(claim_status: str | None = Query(default=None, alias="status"),
                admission_id: uuid.UUID | None = None,
                principal: Principal = Depends(require_permission("tpa.read")),
                db: Session = Depends(get_db, scope="function")) -> list[ClaimOut]:
    q = select(InsuranceClaim).where(InsuranceClaim.organization_id == principal.organization_id)
    if claim_status:
        q = q.where(InsuranceClaim.status == claim_status)
    if admission_id:
        q = q.where(InsuranceClaim.admission_id == admission_id)
    return [_claim_out(db, c) for c in db.scalars(
        q.order_by(InsuranceClaim.updated_at.desc()).limit(200)).all()]


@tpa_router.get("/claims/{claim_id}", response_model=ClaimOut)
def get_claim(claim_id: uuid.UUID, principal: Principal = Depends(require_permission("tpa.read")),
              db: Session = Depends(get_db, scope="function")) -> ClaimOut:
    return _claim_out(db, _own(db, InsuranceClaim, principal, claim_id, "Claim"), events=True)


@tpa_router.post("/claims/{claim_id}/transition", response_model=ClaimOut)
def transition_claim(claim_id: uuid.UUID, payload: ClaimTransitionIn, request: Request,
                     principal: Principal = Depends(require_permission("tpa.manage")),
                     db: Session = Depends(get_db, scope="function")) -> ClaimOut:
    c = _own(db, InsuranceClaim, principal, claim_id, "Claim", lock=True)
    allowed = CLAIM_FLOW.get(c.status, ())
    if payload.to_status not in allowed:
        raise HTTPException(status_code=409, detail=(
            f"A {c.status} claim can move to: {', '.join(allowed) or 'nothing (final)'}"))
    field = AMOUNT_FIELD.get(payload.to_status)
    amount = payload.amount
    if field == "estimated_amount" and amount is None:
        amount = _f(c.estimated_amount)
    if field and amount is None:
        raise HTTPException(status_code=422, detail=f"Give the amount for {payload.to_status}")
    if payload.to_status in ("preauth_rejected", "claim_rejected", "query", "cancelled") \
            and len(payload.note.strip()) < 3:
        raise HTTPException(status_code=422, detail="Give the payer's reason or the note")
    if field:
        setattr(c, field, Decimal(str(amount)))
    if payload.to_status == "settled":
        claimed = _f(c.claimed_amount) or 0.0
        if amount > claimed + 0.001:
            raise HTTPException(status_code=422, detail="Settled more than the claimed amount")
        c.deduction_amount = Decimal(str(payload.deduction_amount if payload.deduction_amount
                                         is not None else round(claimed - amount, 2)))
    if payload.payer_reference is not None:
        c.payer_reference = payload.payer_reference.strip()
    db.add(ClaimEvent(organization_id=principal.organization_id, claim_id=c.id,
                      from_status=c.status, to_status=payload.to_status,
                      amount=None if amount is None or not field else Decimal(str(amount)),
                      note=payload.note.strip(), created_by=principal.user_id))
    _audit(db, request, principal, "tpa.claim.transition", "insurance_claim", c.id,
           {"from": c.status, "to": payload.to_status, "amount": amount})
    c.status, c.updated_at = payload.to_status, _now()
    db.flush()
    out = _claim_out(db, c, events=True)
    db.commit()
    return out


# ========================================================================== ambulance

def _trip_out(db: Session, t: AmbulanceTrip) -> TripOut:
    out = TripOut.model_validate(t)
    if t.ambulance_id:
        a = db.get(Ambulance, t.ambulance_id)
        out.vehicle_number = a.vehicle_number if a else ""
    return out


@amb_router.post("/vehicles", response_model=AmbulanceOut, status_code=status.HTTP_201_CREATED)
def add_vehicle(payload: AmbulanceIn, request: Request,
                principal: Principal = Depends(require_permission("ambulance.manage")),
                db: Session = Depends(get_db, scope="function")) -> AmbulanceOut:
    _own(db, Branch, principal, payload.branch_id, "Branch")
    num = payload.vehicle_number.strip().upper().replace(" ", "")
    if db.scalar(select(Ambulance.id).where(Ambulance.organization_id == principal.organization_id,
                                            Ambulance.vehicle_number == num)):
        raise HTTPException(status_code=409, detail="This vehicle is already registered")
    a = Ambulance(organization_id=principal.organization_id, branch_id=payload.branch_id,
                  vehicle_number=num, label=payload.label.strip(),
                  vehicle_type=payload.vehicle_type, driver_name=payload.driver_name.strip(),
                  driver_phone=payload.driver_phone.strip())
    db.add(a)
    db.flush()
    _audit(db, request, principal, "ambulance.create", "ambulance", a.id, {"vehicle": num})
    db.refresh(a)
    out = AmbulanceOut.model_validate(a)
    db.commit()
    return out


@amb_router.get("/vehicles", response_model=list[AmbulanceOut])
def list_vehicles(principal: Principal = Depends(require_permission("ambulance.read")),
                  db: Session = Depends(get_db, scope="function")) -> list[AmbulanceOut]:
    return [AmbulanceOut.model_validate(a) for a in db.scalars(select(Ambulance).where(
        Ambulance.organization_id == principal.organization_id)
        .order_by(Ambulance.vehicle_number)).all()]


@amb_router.post("/vehicles/{vehicle_id}/status", response_model=AmbulanceOut)
def set_vehicle_status(vehicle_id: uuid.UUID, payload: AmbulanceStatusIn, request: Request,
                       principal: Principal = Depends(require_permission("ambulance.manage")),
                       db: Session = Depends(get_db, scope="function")) -> AmbulanceOut:
    a = _own(db, Ambulance, principal, vehicle_id, "Ambulance", lock=True)
    if a.status == "on_trip":
        raise HTTPException(status_code=409, detail="Ambulance is on a trip")
    if a.status == "retired":
        raise HTTPException(status_code=409, detail="Ambulance is retired")
    a.status = payload.status
    _audit(db, request, principal, "ambulance.status", "ambulance", a.id,
           {"status": payload.status})
    db.flush()
    out = AmbulanceOut.model_validate(a)
    db.commit()
    return out


@amb_router.post("/trips", response_model=TripOut, status_code=status.HTTP_201_CREATED)
def request_trip(payload: TripIn, request: Request,
                 principal: Principal = Depends(require_permission("ambulance.manage")),
                 db: Session = Depends(get_db, scope="function")) -> TripOut:
    _own(db, Branch, principal, payload.branch_id, "Branch")
    if payload.patient_id:
        _own(db, Patient, principal, payload.patient_id, "Patient")
    t = AmbulanceTrip(organization_id=principal.organization_id, branch_id=payload.branch_id,
                      patient_id=payload.patient_id,
                      trip_number=next_number(db, principal.organization_id, prefix="AMB",
                                              table="ambulance_trips", column="trip_number"),
                      trip_type=payload.trip_type, caller_name=payload.caller_name.strip(),
                      caller_phone=payload.caller_phone.strip(),
                      pickup_location=payload.pickup_location.strip(),
                      destination=payload.destination.strip(),
                      patient_description=payload.patient_description.strip(),
                      created_by=principal.user_id)
    db.add(t)
    db.flush()
    _audit(db, request, principal, "ambulance.trip.request", "ambulance_trip", t.id,
           {"number": t.trip_number})
    db.refresh(t)
    out = _trip_out(db, t)
    db.commit()
    return out


@amb_router.get("/trips", response_model=list[TripOut])
def list_trips(open_only: bool = False, hours: int = Query(default=48, ge=1, le=24 * 31),
               principal: Principal = Depends(require_permission("ambulance.read")),
               db: Session = Depends(get_db, scope="function")) -> list[TripOut]:
    q = select(AmbulanceTrip).where(AmbulanceTrip.organization_id == principal.organization_id)
    if open_only:
        q = q.where(AmbulanceTrip.status.in_(("requested", "dispatched", "arrived")))
    else:
        q = q.where(AmbulanceTrip.requested_at >= _now() - timedelta(hours=hours))
    return [_trip_out(db, t) for t in db.scalars(
        q.order_by(AmbulanceTrip.requested_at.desc())).all()]


@amb_router.post("/trips/{trip_id}/action", response_model=TripOut)
def trip_action(trip_id: uuid.UUID, payload: TripActionIn, request: Request,
                principal: Principal = Depends(require_permission("ambulance.manage")),
                db: Session = Depends(get_db, scope="function")) -> TripOut:
    t = _own(db, AmbulanceTrip, principal, trip_id, "Trip", lock=True)
    now = _now()

    def release():
        if t.ambulance_id:
            a = db.scalar(select(Ambulance).where(Ambulance.id == t.ambulance_id)
                          .with_for_update())
            if a and a.status == "on_trip":
                a.status = "available"

    if payload.action == "dispatch":
        if t.status != "requested":
            raise HTTPException(status_code=409, detail=f"Trip is {t.status}")
        if payload.ambulance_id is None:
            raise HTTPException(status_code=422, detail="Choose the ambulance")
        a = _own(db, Ambulance, principal, payload.ambulance_id, "Ambulance", lock=True)
        if a.status != "available":
            raise HTTPException(status_code=409, detail=f"{a.vehicle_number} is {a.status}")
        a.status = "on_trip"
        t.ambulance_id, t.status, t.dispatched_at = a.id, "dispatched", now
        t.odometer_start = payload.odometer
    elif payload.action == "arrive":
        if t.status != "dispatched":
            raise HTTPException(status_code=409, detail=f"Trip is {t.status}")
        t.status, t.arrived_at = "arrived", now
    elif payload.action == "complete":
        if t.status not in ("dispatched", "arrived"):
            raise HTTPException(status_code=409, detail=f"Trip is {t.status}")
        if payload.odometer is not None and t.odometer_start is not None \
                and payload.odometer < t.odometer_start:
            raise HTTPException(status_code=422, detail="Odometer is below the start reading")
        if payload.er_visit_id:
            _own(db, ErVisit, principal, payload.er_visit_id, "Emergency visit")
            t.er_visit_id = payload.er_visit_id
        t.status, t.completed_at, t.odometer_end = "completed", now, payload.odometer
        release()
    else:  # cancel
        if t.status in ("completed", "cancelled"):
            raise HTTPException(status_code=409, detail=f"Trip is {t.status}")
        if len(payload.reason.strip()) < 3:
            raise HTTPException(status_code=422, detail="Give the reason for cancelling")
        t.status, t.cancel_reason = "cancelled", payload.reason.strip()
        release()
    if payload.notes.strip():
        t.notes = (t.notes + "\n" if t.notes else "") + payload.notes.strip()
    t.updated_at = now
    _audit(db, request, principal, f"ambulance.trip.{payload.action}", "ambulance_trip", t.id)
    db.flush()
    out = _trip_out(db, t)
    db.commit()
    return out


# ======================================================================== ICU flowsheet

@icu_router.post("/admissions/{admission_id}/icu-observations", response_model=IcuObsOut,
                 status_code=status.HTTP_201_CREATED)
def add_icu_obs(admission_id: uuid.UUID, payload: IcuObsIn,
                principal: Principal = Depends(require_permission("icu.chart")),
                db: Session = Depends(get_db, scope="function")) -> IcuObsOut:
    a = _own(db, Admission, principal, admission_id, "Admission")
    if a.status != "admitted":
        raise HTTPException(status_code=409, detail="Patient is discharged")
    at = payload.observed_at or _now()
    if at.tzinfo is None or at > _now() + timedelta(minutes=5) or at < a.admitted_at:
        raise HTTPException(status_code=422,
                            detail="Time must have a zone and lie between admission and now")
    o = IcuObservation(organization_id=principal.organization_id, admission_id=a.id,
                       observed_at=at, vitals=payload.vitals.model_dump(exclude_none=True),
                       ventilator=payload.ventilator.model_dump(exclude_none=True,
                                                                exclude_defaults=True),
                       infusions=[i.model_dump() for i in payload.infusions],
                       note=payload.note.strip(), recorded_by=principal.user_id)
    db.add(o)
    db.flush()
    db.refresh(o)
    out = IcuObsOut.model_validate(o)
    db.commit()
    return out


@icu_router.get("/admissions/{admission_id}/icu-observations", response_model=list[IcuObsOut])
def icu_flowsheet(admission_id: uuid.UUID, hours: int = Query(default=24, ge=1, le=24 * 30),
                  principal: Principal = Depends(require_permission("nursing.read")),
                  db: Session = Depends(get_db, scope="function")) -> list[IcuObsOut]:
    _own(db, Admission, principal, admission_id, "Admission")
    rows = db.scalars(select(IcuObservation).where(
        IcuObservation.admission_id == admission_id,
        IcuObservation.observed_at >= _now() - timedelta(hours=hours))
        .order_by(IcuObservation.observed_at.desc())).all()
    return [IcuObsOut.model_validate(o) for o in rows]


@icu_router.post("/icu-observations/{obs_id}/void", response_model=IcuObsOut)
def void_icu_obs(obs_id: uuid.UUID, payload: IoVoidIn, request: Request,
                 principal: Principal = Depends(require_permission("icu.chart")),
                 db: Session = Depends(get_db, scope="function")) -> IcuObsOut:
    o = _own(db, IcuObservation, principal, obs_id, "Observation", lock=True)
    if o.status != "active":
        raise HTTPException(status_code=409, detail="Observation is already void")
    o.status, o.void_reason, o.voided_by, o.voided_at = "void", payload.reason.strip(), \
        principal.user_id, _now()
    _audit(db, request, principal, "icu.observation.void", "icu_observation", o.id)
    db.flush()
    out = IcuObsOut.model_validate(o)
    db.commit()
    return out
