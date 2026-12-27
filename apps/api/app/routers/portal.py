"""M9.8 patient portal: phone one-time-code sign-in; patients see only their own
records and can book or cancel an appointment.

Security:
* The portal has its own opaque bearer tokens (``portal_sessions``, hashed),
  never staff JWTs; a portal token can't reach any staff endpoint and a staff
  token can't reach these.
* A phone number unlocks the active patients registered with that number in
  that one organization (families often share a phone).
* Code requests answer the same way whether or not the number is registered,
  are limited per number and per address, and codes expire after five minutes
  and five wrong attempts.
* Only finished clinical records are shown: signed prescriptions, released lab
  results, signed documents and issued invoices.
* The portal must be in the tenant's plan (feature ``patient_portal``).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import ratelimit
from ..auditing import record_event
from ..comms.base import Message, send
from ..config import get_settings
from ..db import get_db, set_branch_scope, set_request_context
from ..deps import get_client_ip
from ..entitlements import load_entitlements
from ..models import (
    Appointment, Branch, DrugCatalog, Invoice, LabOrder, LabResult, LabTestCatalog, Patient,
    Prescription, PrescriptionItem, User,
)
from ..models_hospital import ClinicalDocument
from ..models_portal import PortalOtp, PortalSession
from ..schemas_portal import (
    PortalAppointmentOut, PortalBookIn, PortalBranchOut, PortalDocOut, PortalInvoiceOut,
    PortalLabOut, PortalMeOut, PortalOrgOut, PortalOtpOut, PortalPatientOut, PortalPhoneIn,
    PortalRxItemOut, PortalRxOut, PortalSlotOut, PortalTokenOut, PortalVerifyIn,
)
from ..services.setup_rules import generate_slots
from ..timeutil import clinic_day_bounds, clinic_tz
from .setup import branch_sessions, load_settings_row, settings_doc

router = APIRouter(prefix="/portal", tags=["patient-portal"])

OTP_TTL = timedelta(minutes=5)
OTP_MAX_ATTEMPTS = 5
OTP_PER_WINDOW = 3          # codes per number per 15 minutes
SESSION_TTL = timedelta(hours=12)
MAX_OPEN_ONLINE_BOOKINGS = 3
BOOKING_HORIZON_DAYS = 60
FEATURE = "patient_portal"
_ONLINE_NOTE = "Booked via patient portal"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _resolve(db: Session, slug: str) -> tuple[uuid.UUID, str]:
    row = db.execute(text("SELECT id, name FROM portal_resolve_org(:s)"), {"s": slug}).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Hospital not found")
    org_id = row[0]
    set_request_context(db, org_id=str(org_id))
    set_branch_scope(db, None)
    ent = load_entitlements(db, org_id)
    if FEATURE not in ent.features or ent.effective_status in ("suspended", "cancelled"):
        raise HTTPException(status_code=404, detail="The patient portal is not enabled")
    return org_id, row[1]


def _code_hash(otp_id: uuid.UUID, code: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"portal-otp:{otp_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _patients_for(db: Session, org: uuid.UUID, phone: str) -> list[Patient]:
    # patients.phone keeps what staff typed; compare on digits (last 10)
    digits = func.right(func.regexp_replace(func.coalesce(Patient.phone, ""), r"\D", "", "g"), 10)
    return list(db.scalars(select(Patient).where(
        Patient.organization_id == org, Patient.status == "active",
        digits == phone[-10:]).order_by(Patient.full_name)).all())


@router.get("/{slug}", response_model=PortalOrgOut)
def portal_info(slug: str, db: Session = Depends(get_db, scope="function")) -> PortalOrgOut:
    _, name = _resolve(db, slug)
    return PortalOrgOut(slug=slug.lower(), name=name)


@router.post("/{slug}/otp", response_model=PortalOtpOut)
def request_code(slug: str, payload: PortalPhoneIn, request: Request,
                 db: Session = Depends(get_db, scope="function")) -> PortalOtpOut:
    ratelimit.hit("portal-otp-ip", get_client_ip(request), limit=20, window_seconds=60)
    org, name = _resolve(db, slug)
    phone = payload.phone
    recent = db.scalar(select(func.count()).select_from(PortalOtp).where(
        PortalOtp.organization_id == org, PortalOtp.phone == phone,
        PortalOtp.created_at > _now() - timedelta(minutes=15))) or 0
    if recent >= OTP_PER_WINDOW:
        raise HTTPException(status_code=429, detail="Too many codes requested; try again later",
                            headers={"Retry-After": "900"})
    otp = PortalOtp(id=uuid.uuid4(), organization_id=org, phone=phone,
                    expires_at=_now() + OTP_TTL, code_hash="")
    if _patients_for(db, org, phone):
        code = f"{secrets.randbelow(1_000_000):06d}"
        otp.code_hash = _code_hash(otp.id, code)
        send(Message(channel="sms", to=phone, sensitive=True, template="portal_otp",
                     variables=[code],
                     body=f"{code} is your {name} patient portal code. It expires in 5 minutes. "
                          "Do not share it."))
    else:
        otp.code_hash = "unregistered"  # can never match; same reply, same counter
    db.add(otp)
    db.flush()
    return PortalOtpOut(expires_in=int(OTP_TTL.total_seconds()))


@router.post("/{slug}/verify", response_model=PortalTokenOut)
def verify_code(slug: str, payload: PortalVerifyIn, request: Request,
                db: Session = Depends(get_db, scope="function")) -> PortalTokenOut:
    ratelimit.hit("portal-verify-ip", get_client_ip(request), limit=30, window_seconds=60)
    org, _ = _resolve(db, slug)
    otp = db.scalar(select(PortalOtp).where(
        PortalOtp.organization_id == org, PortalOtp.phone == payload.phone,
        PortalOtp.consumed_at.is_(None), PortalOtp.expires_at > _now())
        .order_by(PortalOtp.created_at.desc()).limit(1).with_for_update())
    bad = HTTPException(status_code=401, detail="Invalid or expired code")
    if otp is None or otp.attempts >= OTP_MAX_ATTEMPTS:
        raise bad
    if not hmac.compare_digest(otp.code_hash, _code_hash(otp.id, payload.code)):
        otp.attempts += 1
        db.flush()
        db.commit()  # the failed attempt must count even though we raise
        raise bad
    otp.consumed_at = _now()
    token = f"pt_{secrets.token_urlsafe(32)}"
    sess = PortalSession(organization_id=org, phone=payload.phone,
                         token_hash=hashlib.sha256(token.encode()).hexdigest(),
                         expires_at=_now() + SESSION_TTL)
    db.add(sess)
    db.flush()
    record_event(db, action="portal.login", organization_id=str(org),
                 resource_type="portal_session", resource_id=str(sess.id),
                 metadata={"phone_last4": payload.phone[-4:]},
                 ip_address=get_client_ip(request))
    return PortalTokenOut(token=f"{org}.{token}", expires_at=sess.expires_at)


# --- authenticated portal requests -------------------------------------------------------
@dataclass
class PortalUser:
    organization_id: uuid.UUID
    session: PortalSession
    patients: dict[uuid.UUID, Patient]


def portal_user(slug: str, authorization: str | None = Header(default=None),
                db: Session = Depends(get_db, scope="function")) -> PortalUser:
    unauth = HTTPException(status_code=401, detail="Sign in again",
                           headers={"WWW-Authenticate": "Bearer"})
    if not authorization or not authorization.lower().startswith("bearer "):
        raise unauth
    raw = authorization[7:].strip()
    org_part, _, token = raw.partition(".")
    if not token.startswith("pt_"):
        raise unauth
    org, _ = _resolve(db, slug)
    if org_part != str(org):
        raise unauth
    sess = db.scalar(select(PortalSession).where(
        PortalSession.organization_id == org,
        PortalSession.token_hash == hashlib.sha256(token.encode()).hexdigest()))
    if sess is None or sess.revoked_at is not None or sess.expires_at <= _now():
        raise unauth
    sess.last_seen_at = _now()
    pts = {p.id: p for p in _patients_for(db, org, sess.phone)}
    return PortalUser(org, sess, pts)


def _own(u: PortalUser, patient_id: uuid.UUID) -> Patient:
    p = u.patients.get(patient_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return p


def _branches(db: Session, org: uuid.UUID) -> list[Branch]:
    return list(db.scalars(select(Branch).where(Branch.organization_id == org,
                                                Branch.status == "active")
                           .order_by(Branch.name)).all())


@router.get("/{slug}/me", response_model=PortalMeOut)
def me(u: PortalUser = Depends(portal_user), db: Session = Depends(get_db, scope="function")):
    name = db.execute(text("SELECT name FROM organizations WHERE id = :o"),
                      {"o": str(u.organization_id)}).scalar() or ""
    return PortalMeOut(
        organization_name=name, phone_masked="******" + u.session.phone[-4:],
        patients=[PortalPatientOut(id=p.id, uhid=p.uhid, full_name=p.full_name, gender=p.gender,
                                   date_of_birth=p.date_of_birth) for p in u.patients.values()],
        branches=[PortalBranchOut(id=b.id, name=b.name, address=b.address, phone=b.phone)
                  for b in _branches(db, u.organization_id)])


@router.post("/{slug}/logout", status_code=204)
def logout(u: PortalUser = Depends(portal_user)) -> None:
    u.session.revoked_at = _now()


def _slots(db: Session, org: uuid.UUID, branch_id: uuid.UUID, day: date) -> list[PortalSlotOut]:
    schedule = settings_doc(load_settings_row(db, org)).schedule
    sessions = branch_sessions(db, org, branch_id)
    windows = generate_slots(day, sessions, schedule.slot_minutes, clinic_tz())
    start, end = clinic_day_bounds(day)
    booked = db.execute(select(Appointment.starts_at, Appointment.ends_at).where(
        Appointment.organization_id == org, Appointment.branch_id == branch_id,
        Appointment.status.in_(("scheduled", "checked_in")),
        Appointment.starts_at < end, Appointment.ends_at > start)).all()
    now = _now()
    out = []
    for s, e in windows:
        n = sum(1 for bs, be in booked if bs < e and be > s)
        out.append(PortalSlotOut(starts_at=s, ends_at=e,
                                 available=n < schedule.max_per_slot and s > now))
    return out


def _branch(db: Session, org: uuid.UUID, branch_id: uuid.UUID) -> Branch:
    b = db.get(Branch, branch_id)
    if b is None or b.organization_id != org or b.status != "active":
        raise HTTPException(status_code=404, detail="Branch not found")
    return b


@router.get("/{slug}/slots", response_model=list[PortalSlotOut])
def slots(branch_id: uuid.UUID, date: date,  # noqa: A002
          u: PortalUser = Depends(portal_user), db: Session = Depends(get_db, scope="function")):
    _branch(db, u.organization_id, branch_id)
    return _slots(db, u.organization_id, branch_id, date)


def _appt_out(a: Appointment, branch_names: dict[uuid.UUID, str]) -> PortalAppointmentOut:
    return PortalAppointmentOut(id=a.id, patient_id=a.patient_id,
                                branch_name=branch_names.get(a.branch_id, ""),
                                starts_at=a.starts_at, ends_at=a.ends_at, status=a.status,
                                reason=a.reason, booked_online=a.notes == _ONLINE_NOTE)


@router.get("/{slug}/appointments", response_model=list[PortalAppointmentOut])
def my_appointments(u: PortalUser = Depends(portal_user),
                    db: Session = Depends(get_db, scope="function")):
    if not u.patients:
        return []
    names = {b.id: b.name for b in _branches(db, u.organization_id)}
    rows = db.scalars(select(Appointment).where(
        Appointment.organization_id == u.organization_id,
        Appointment.patient_id.in_(list(u.patients)),
        Appointment.starts_at > _now() - timedelta(days=365))
        .order_by(Appointment.starts_at.desc()).limit(50)).all()
    return [_appt_out(a, names) for a in rows]


@router.post("/{slug}/appointments", response_model=PortalAppointmentOut, status_code=201)
def book(payload: PortalBookIn, request: Request, u: PortalUser = Depends(portal_user),
         db: Session = Depends(get_db, scope="function")):
    org = u.organization_id
    patient = _own(u, payload.patient_id)
    branch = _branch(db, org, payload.branch_id)
    ent = load_entitlements(db, org)
    if not ent.writable:
        raise HTTPException(status_code=409, detail="Online booking is unavailable right now")
    if payload.starts_at > _now() + timedelta(days=BOOKING_HORIZON_DAYS):
        raise HTTPException(status_code=422, detail="Too far ahead")
    # serialise bookings for this branch and day so the slot cap holds
    day = payload.starts_at.astimezone(clinic_tz()).date()
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
               {"k": f"portal-book:{branch.id}:{day}"})
    slot = next((s for s in _slots(db, org, branch.id, day)
                 if s.starts_at == payload.starts_at), None)
    if slot is None:
        raise HTTPException(status_code=422, detail="Not a bookable time")
    if not slot.available:
        raise HTTPException(status_code=409, detail="That time is no longer available")
    open_online = db.scalar(select(func.count()).select_from(Appointment).where(
        Appointment.organization_id == org, Appointment.patient_id == patient.id,
        Appointment.status == "scheduled", Appointment.notes == _ONLINE_NOTE,
        Appointment.starts_at > _now())) or 0
    if open_online >= MAX_OPEN_ONLINE_BOOKINGS:
        raise HTTPException(status_code=409,
                            detail="You already have the maximum number of online bookings")
    a = Appointment(organization_id=org, branch_id=branch.id, patient_id=patient.id,
                    starts_at=slot.starts_at, ends_at=slot.ends_at, reason=payload.reason,
                    status="scheduled", notes=_ONLINE_NOTE)
    db.add(a)
    db.flush()
    record_event(db, action="portal.appointment.book", organization_id=str(org),
                 resource_type="appointment", resource_id=str(a.id),
                 ip_address=get_client_ip(request))
    return _appt_out(a, {branch.id: branch.name})


@router.post("/{slug}/appointments/{appointment_id}/cancel", response_model=PortalAppointmentOut)
def cancel(appointment_id: uuid.UUID, request: Request, u: PortalUser = Depends(portal_user),
           db: Session = Depends(get_db, scope="function")):
    a = db.get(Appointment, appointment_id)
    if a is None or a.organization_id != u.organization_id or a.patient_id not in u.patients:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if a.status != "scheduled" or a.starts_at <= _now():
        raise HTTPException(status_code=409, detail="This appointment can't be cancelled online")
    a.status = "cancelled"
    db.flush()
    record_event(db, action="portal.appointment.cancel", organization_id=str(u.organization_id),
                 resource_type="appointment", resource_id=str(a.id),
                 ip_address=get_client_ip(request))
    names = {b.id: b.name for b in _branches(db, u.organization_id)}
    return _appt_out(a, names)


def _view(db: Session, u: PortalUser, patient: Patient, what: str) -> None:
    record_event(db, action=f"portal.view.{what}", organization_id=str(u.organization_id),
                 resource_type="patient", resource_id=str(patient.id))


@router.get("/{slug}/patients/{patient_id}/prescriptions", response_model=list[PortalRxOut])
def prescriptions(patient_id: uuid.UUID, u: PortalUser = Depends(portal_user),
                  db: Session = Depends(get_db, scope="function")):
    p = _own(u, patient_id)
    rxs = db.scalars(select(Prescription).where(
        Prescription.organization_id == u.organization_id, Prescription.patient_id == p.id,
        Prescription.status == "signed").order_by(Prescription.signed_at.desc()).limit(50)).all()
    users = dict(db.execute(select(User.id, User.full_name).where(
        User.id.in_({r.prescriber_user_id for r in rxs if r.prescriber_user_id}))).all())
    items: dict[uuid.UUID, list[PortalRxItemOut]] = {}
    if rxs:
        for it, drug in db.execute(select(PrescriptionItem, DrugCatalog.generic_name)
                                   .join(DrugCatalog, DrugCatalog.id == PrescriptionItem.drug_id)
                                   .where(PrescriptionItem.prescription_id.in_([r.id for r in rxs]))
                                   ).all():
            items.setdefault(it.prescription_id, []).append(PortalRxItemOut(
                drug=drug, dose=it.dose, route=it.route, frequency=it.frequency,
                duration_days=it.duration_days, instructions=it.instructions))
    _view(db, u, p, "prescriptions")
    return [PortalRxOut(id=r.id, signed_at=r.signed_at,
                        prescriber_name=users.get(r.prescriber_user_id, ""),
                        diagnosis_text=r.diagnosis_text, advice=r.advice, follow_up=r.follow_up,
                        items=items.get(r.id, [])) for r in rxs]


@router.get("/{slug}/patients/{patient_id}/lab-results", response_model=list[PortalLabOut])
def lab_results(patient_id: uuid.UUID, u: PortalUser = Depends(portal_user),
                db: Session = Depends(get_db, scope="function")):
    p = _own(u, patient_id)
    rows = db.execute(select(LabResult, LabTestCatalog.name)
                      .join(LabOrder, LabOrder.id == LabResult.order_id)
                      .join(LabTestCatalog, LabTestCatalog.id == LabResult.test_id)
                      .where(LabOrder.organization_id == u.organization_id,
                             LabOrder.patient_id == p.id, LabResult.status == "released")
                      .order_by(LabResult.released_at.desc()).limit(200)).all()
    _view(db, u, p, "lab_results")
    return [PortalLabOut(order_id=r.order_id, test_name=name,
                         value=str(r.value_numeric if r.value_numeric is not None
                                   else (r.value_text or "")),
                         unit=r.unit or "", reference_range=r.reference_range or "",
                         flag=r.flag or "", released_at=r.released_at) for r, name in rows]


@router.get("/{slug}/patients/{patient_id}/documents", response_model=list[PortalDocOut])
def documents(patient_id: uuid.UUID, u: PortalUser = Depends(portal_user),
              db: Session = Depends(get_db, scope="function")):
    p = _own(u, patient_id)
    rows = db.scalars(select(ClinicalDocument).where(
        ClinicalDocument.organization_id == u.organization_id,
        ClinicalDocument.patient_id == p.id, ClinicalDocument.status == "signed")
        .order_by(ClinicalDocument.signed_at.desc()).limit(50)).all()
    users = dict(db.execute(select(User.id, User.full_name).where(
        User.id.in_({d.signed_by for d in rows if d.signed_by}))).all())
    _view(db, u, p, "documents")
    return [PortalDocOut(id=d.id, doc_number=d.doc_number, kind=d.kind, signed_at=d.signed_at,
                         signer_name=users.get(d.signed_by, ""), content=d.content) for d in rows]


@router.get("/{slug}/patients/{patient_id}/invoices", response_model=list[PortalInvoiceOut])
def invoices(patient_id: uuid.UUID, u: PortalUser = Depends(portal_user),
             db: Session = Depends(get_db, scope="function")):
    p = _own(u, patient_id)
    rows = db.scalars(select(Invoice).where(
        Invoice.organization_id == u.organization_id, Invoice.patient_id == p.id,
        Invoice.status.notin_(("draft", "void")))
        .order_by(Invoice.issued_at.desc()).limit(100)).all()
    _view(db, u, p, "invoices")
    return [PortalInvoiceOut(
        id=i.id, invoice_number=i.invoice_number, invoice_kind=i.invoice_kind,
        issued_at=i.issued_at, total=float(i.total), amount_paid=float(i.amount_paid),
        balance=max(0.0, float(i.total) - float(i.amount_paid) - float(i.credited_total or 0)),
        status=i.status) for i in rows]
