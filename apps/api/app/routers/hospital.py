"""M9.4 / M9.5 hospital clinical workflows.

* Emergency (feature ``emergency``): arrival (identified or not) → triage 1–5 with
  vitals → treatment / observation → disposition. A medico-legal case (MLC) is
  recorded with its details and can never be un-marked; a disposed visit is
  closed. Every step is an append-only event.
* Operation theatre (feature ``ot``): rooms, bookings with no overlap per room,
  the WHO surgical safety checklist (sign in → time out → sign out, every item
  confirmed, immutable), and immutable operative / anaesthesia notes. A case
  cannot start before sign in and time out, or finish before sign out.
* Nursing (feature ``nursing``): medication orders written by a doctor (only
  stopped, never edited), an immutable administration record per dose
  (given / held / refused / missed with a reason), intake and output with daily
  balance (void with reason), and care plans.

Nothing here decides care: the software records what clinicians decide and do.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auditing import record_event
from ..db import get_db
from ..deps import Principal, get_client_ip, get_correlation_id, require_permission
from ..models import Admission, Branch, Patient
from ..models_hospital import CarePlan, ErEvent, ErVisit, IoEntry, MarAdministration, MarOrder, \
    OtBooking, OtChecklist, OtNote, OtRoom
from ..schemas_hospital import ER_CLOSED, ER_OPEN, OT_CHECKLIST, CarePlanIn, CarePlanOut, \
    CarePlanPatch, ErDisposeIn, ErEventOut, ErLinkIn, ErMlcIn, ErNoteIn, ErStatusIn, \
    ErTriageIn, ErVisitIn, ErVisitOut, IoDayOut, IoEntryOut, IoIn, IoVoidIn, MarAdministerIn, \
    MarAdministrationOut, MarOrderIn, MarOrderOut, MarStopIn, OtBookingIn, OtBookingOut, \
    OtCancelIn, OtChecklistIn, OtChecklistOut, OtNoteIn, OtNoteOut, OtRoomIn, OtRoomOut
from ..services.clinical import idempotent_replay, idempotent_store
from ..services.ipd_billing import org_tz
from ..services.pharmacy_billing import next_number

er_router = APIRouter(prefix="/er", tags=["emergency"])
ot_router = APIRouter(prefix="/ot", tags=["operation-theatre"])
nursing_router = APIRouter(prefix="/ipd", tags=["nursing"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(db, request, principal, action, rtype, rid, meta=None):
    record_event(db, action=action, organization_id=str(principal.organization_id),
                 actor_user_id=str(principal.user_id), resource_type=rtype,
                 resource_id=str(rid), metadata=meta or {},
                 correlation_id=get_correlation_id(request), ip_address=get_client_ip(request))


def _branch(db: Session, principal: Principal, branch_id: uuid.UUID) -> Branch:
    b = db.get(Branch, branch_id)
    if b is None or b.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")
    return b


def _patient(db: Session, principal: Principal, patient_id: uuid.UUID) -> Patient:
    p = db.get(Patient, patient_id)
    if p is None or p.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Patient not found")
    return p


def _names(db: Session, ids) -> dict[uuid.UUID, tuple[str, str]]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {pid: (name, uhid) for pid, name, uhid in db.execute(
        select(Patient.id, Patient.full_name, Patient.uhid).where(Patient.id.in_(ids))).all()}


# =========================================================================== emergency

def _visit(db: Session, principal: Principal, visit_id: uuid.UUID, lock: bool = False
           ) -> ErVisit:
    q = select(ErVisit).where(ErVisit.id == visit_id,
                              ErVisit.organization_id == principal.organization_id)
    v = db.scalar(q.with_for_update() if lock else q)
    if v is None:
        raise HTTPException(status_code=404, detail="Emergency visit not found")
    return v


def _visit_out(db: Session, v: ErVisit, events: bool = False) -> ErVisitOut:
    out = ErVisitOut.model_validate(v)
    if v.patient_id:
        out.patient_name, out.patient_uhid = _names(db, [v.patient_id]).get(v.patient_id,
                                                                            ("", ""))
    if events:
        out.events = [ErEventOut.model_validate(e) for e in db.scalars(
            select(ErEvent).where(ErEvent.visit_id == v.id).order_by(ErEvent.created_at,
                                                                     ErEvent.id)).all()]
    return out


def _event(db: Session, principal: Principal, v: ErVisit, kind: str, body: str) -> None:
    db.add(ErEvent(organization_id=principal.organization_id, visit_id=v.id, kind=kind,
                   text=body[:2000], created_by=principal.user_id))


def _open(v: ErVisit) -> None:
    if v.status in ER_CLOSED:
        raise HTTPException(status_code=409, detail=f"Emergency visit {v.er_number} is closed")


@er_router.post("/visits", response_model=ErVisitOut, status_code=status.HTTP_201_CREATED)
def register_visit(payload: ErVisitIn, request: Request,
                   idempotency_key: str | None = Header(default=None),
                   principal: Principal = Depends(require_permission("er.register")),
                   db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    ep = "POST /er/visits"
    body = payload.model_dump(mode="json")
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=ep, payload=body)
    if replay is not None:
        return ErVisitOut.model_validate(replay["body"])
    _branch(db, principal, payload.branch_id)
    if payload.patient_id:
        _patient(db, principal, payload.patient_id)
    v = ErVisit(organization_id=principal.organization_id, branch_id=payload.branch_id,
                patient_id=payload.patient_id,
                er_number=next_number(db, principal.organization_id, prefix="ER",
                                      table="er_visits", column="er_number"),
                unidentified_label=payload.unidentified_label.strip(),
                arrival_mode=payload.arrival_mode,
                chief_complaint=payload.chief_complaint.strip(), created_by=principal.user_id)
    db.add(v)
    db.flush()
    _event(db, principal, v, "status", f"arrived ({payload.arrival_mode})")
    _audit(db, request, principal, "er.visit.register", "er_visit", v.id,
           {"er_number": v.er_number, "identified": bool(v.patient_id)})
    db.flush()
    db.refresh(v)
    out = _visit_out(db, v)
    idempotent_store(db, organization_id=principal.organization_id, key=idempotency_key,
                     endpoint=ep, payload=body, status=201, body=out.model_dump(mode="json"))
    db.commit()
    return out


@er_router.get("/board", response_model=list[ErVisitOut])
def er_board(branch_id: uuid.UUID | None = None,
             include_closed_hours: int = Query(default=0, ge=0, le=72),
             principal: Principal = Depends(require_permission("er.read")),
             db: Session = Depends(get_db, scope="function")) -> list[ErVisitOut]:
    """Open visits, most urgent first (triage 1 first; untriaged after level 1–2,
    then by arrival). Optionally the visits closed in the last N hours."""
    q = select(ErVisit).where(ErVisit.organization_id == principal.organization_id)
    if branch_id:
        q = q.where(ErVisit.branch_id == branch_id)
    if include_closed_hours:
        since = _now() - timedelta(hours=include_closed_hours)
        q = q.where((ErVisit.status.in_(ER_OPEN)) | (ErVisit.disposition_at >= since))
    else:
        q = q.where(ErVisit.status.in_(ER_OPEN))
    rows = db.scalars(q.order_by(ErVisit.arrived_at)).all()
    names = _names(db, [r.patient_id for r in rows])

    def rank(v: ErVisit):
        closed = v.status in ER_CLOSED
        lvl = v.triage_level if v.triage_level is not None else 2.5
        return (closed, lvl, v.arrived_at)

    out = []
    for v in sorted(rows, key=rank):
        o = ErVisitOut.model_validate(v)
        if v.patient_id:
            o.patient_name, o.patient_uhid = names.get(v.patient_id, ("", ""))
        out.append(o)
    return out


@er_router.get("/visits/{visit_id}", response_model=ErVisitOut)
def get_visit(visit_id: uuid.UUID, principal: Principal = Depends(require_permission("er.read")),
              db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    return _visit_out(db, _visit(db, principal, visit_id), events=True)


@er_router.post("/visits/{visit_id}/triage", response_model=ErVisitOut)
def triage(visit_id: uuid.UUID, payload: ErTriageIn, request: Request,
           principal: Principal = Depends(require_permission("er.manage")),
           db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    v = _visit(db, principal, visit_id, lock=True)
    _open(v)
    before = v.triage_level
    v.triage_level, v.triaged_by, v.triaged_at = payload.level, principal.user_id, _now()
    v.vitals = payload.vitals.model_dump(exclude_none=True)
    v.updated_at = _now()
    vit = ", ".join(f"{k}={val}" for k, val in v.vitals.items())
    _event(db, principal, v, "triage",
           f"triage {before or '-'} → {payload.level}" + (f"; {vit}" if vit else "")
           + (f"; {payload.note}" if payload.note else ""))
    _audit(db, request, principal, "er.visit.triage", "er_visit", v.id,
           {"from": before, "to": payload.level})
    db.flush()
    out = _visit_out(db, v, events=True)
    db.commit()
    return out


@er_router.post("/visits/{visit_id}/status", response_model=ErVisitOut)
def set_status(visit_id: uuid.UUID, payload: ErStatusIn, request: Request,
               principal: Principal = Depends(require_permission("er.manage")),
               db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    v = _visit(db, principal, visit_id, lock=True)
    _open(v)
    if v.triage_level is None:
        raise HTTPException(status_code=409, detail="Triage the patient first")
    if v.status != payload.status:
        _event(db, principal, v, "status", f"{v.status} → {payload.status}")
        v.status, v.updated_at = payload.status, _now()
        if v.attending_user_id is None:
            v.attending_user_id = principal.user_id
        _audit(db, request, principal, "er.visit.status", "er_visit", v.id,
               {"status": payload.status})
    db.flush()
    out = _visit_out(db, v, events=True)
    db.commit()
    return out


@er_router.post("/visits/{visit_id}/mlc", response_model=ErVisitOut)
def mark_mlc(visit_id: uuid.UUID, payload: ErMlcIn, request: Request,
             principal: Principal = Depends(require_permission("er.manage")),
             db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    v = _visit(db, principal, visit_id, lock=True)
    _open(v)
    if v.is_mlc:
        raise HTTPException(status_code=409, detail="Already recorded as a medico-legal case")
    v.is_mlc, v.mlc_number = True, payload.mlc_number.strip()
    v.police_station, v.mlc_details = payload.police_station.strip(), payload.details.strip()
    v.updated_at = _now()
    _event(db, principal, v, "mlc",
           f"medico-legal case recorded (MLC no. {v.mlc_number or 'pending'}; "
           f"police station {v.police_station or 'not given'}): {v.mlc_details}")
    _audit(db, request, principal, "er.visit.mlc", "er_visit", v.id,
           {"mlc_number": v.mlc_number})
    db.flush()
    out = _visit_out(db, v, events=True)
    db.commit()
    return out


@er_router.post("/visits/{visit_id}/notes", response_model=ErVisitOut)
def add_note(visit_id: uuid.UUID, payload: ErNoteIn,
             principal: Principal = Depends(require_permission("er.manage")),
             db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    v = _visit(db, principal, visit_id)
    _event(db, principal, v, "note", payload.text.strip())  # notes allowed after closure
    db.flush()
    out = _visit_out(db, v, events=True)
    db.commit()
    return out


@er_router.post("/visits/{visit_id}/link-patient", response_model=ErVisitOut)
def link_patient(visit_id: uuid.UUID, payload: ErLinkIn, request: Request,
                 principal: Principal = Depends(require_permission("er.manage")),
                 db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    """Attach a registered patient to an unidentified arrival (once)."""
    v = _visit(db, principal, visit_id, lock=True)
    if v.patient_id is not None:
        raise HTTPException(status_code=409, detail="This visit already has a patient")
    p = _patient(db, principal, payload.patient_id)
    v.patient_id, v.updated_at = p.id, _now()
    _event(db, principal, v, "link",
           f"identified as {p.uhid} (was: {v.unidentified_label or 'unidentified'})")
    _audit(db, request, principal, "er.visit.link", "er_visit", v.id, {"patient_id": str(p.id)})
    db.flush()
    out = _visit_out(db, v, events=True)
    db.commit()
    return out


@er_router.post("/visits/{visit_id}/dispose", response_model=ErVisitOut)
def dispose(visit_id: uuid.UUID, payload: ErDisposeIn, request: Request,
            principal: Principal = Depends(require_permission("er.manage")),
            db: Session = Depends(get_db, scope="function")) -> ErVisitOut:
    v = _visit(db, principal, visit_id, lock=True)
    _open(v)
    if v.triage_level is None:
        raise HTTPException(status_code=409, detail="Triage the patient first")
    if payload.disposition == "admitted":
        if v.patient_id is None:
            raise HTTPException(status_code=409,
                                detail="Register and link the patient before admission")
        if payload.admission_id is None:
            raise HTTPException(status_code=422, detail="Give the admission")
        a = db.get(Admission, payload.admission_id)
        if a is None or a.organization_id != principal.organization_id \
                or a.patient_id != v.patient_id:
            raise HTTPException(status_code=422, detail="Admission is not for this patient")
        v.admission_id = a.id
    v.status, v.disposition_note = payload.disposition, payload.note.strip()
    v.disposition_at = v.updated_at = _now()
    _event(db, principal, v, "status", f"disposition: {payload.disposition} — {v.disposition_note}")
    _audit(db, request, principal, "er.visit.dispose", "er_visit", v.id,
           {"disposition": payload.disposition, "mlc": v.is_mlc})
    db.flush()
    out = _visit_out(db, v, events=True)
    db.commit()
    return out


@er_router.get("/mlc-register", response_model=list[ErVisitOut])
def mlc_register(from_: date | None = Query(default=None, alias="from"),
                 to: date | None = None,
                 principal: Principal = Depends(require_permission("er.read")),
                 db: Session = Depends(get_db, scope="function")) -> list[ErVisitOut]:
    tz = org_tz(db, principal.organization_id)
    q = select(ErVisit).where(ErVisit.organization_id == principal.organization_id,
                              ErVisit.is_mlc.is_(True))
    if from_:
        q = q.where(ErVisit.arrived_at >= datetime.combine(from_, time.min, tz))
    if to:
        q = q.where(ErVisit.arrived_at < datetime.combine(to + timedelta(days=1), time.min, tz))
    rows = db.scalars(q.order_by(ErVisit.arrived_at)).all()
    return [_visit_out(db, v) for v in rows]


# ==================================================================== operation theatre

@ot_router.post("/rooms", response_model=OtRoomOut, status_code=status.HTTP_201_CREATED)
def create_room(payload: OtRoomIn, request: Request,
                principal: Principal = Depends(require_permission("ot.manage")),
                db: Session = Depends(get_db, scope="function")) -> OtRoomOut:
    _branch(db, principal, payload.branch_id)
    code = payload.code.strip().upper()
    if db.scalar(select(OtRoom.id).where(OtRoom.organization_id == principal.organization_id,
                                         OtRoom.code == code)):
        raise HTTPException(status_code=409, detail="A theatre with this code exists")
    r = OtRoom(organization_id=principal.organization_id, branch_id=payload.branch_id,
               code=code, name=payload.name.strip())
    db.add(r)
    db.flush()
    _audit(db, request, principal, "ot.room.create", "ot_room", r.id, {"code": code})
    db.flush()
    db.refresh(r)
    out = OtRoomOut.model_validate(r)
    db.commit()
    return out


@ot_router.get("/rooms", response_model=list[OtRoomOut])
def list_rooms(principal: Principal = Depends(require_permission("ot.read")),
               db: Session = Depends(get_db, scope="function")) -> list[OtRoomOut]:
    return [OtRoomOut.model_validate(r) for r in db.scalars(select(OtRoom).where(
        OtRoom.organization_id == principal.organization_id).order_by(OtRoom.code)).all()]


def _booking(db: Session, principal: Principal, booking_id: uuid.UUID, lock: bool = False
             ) -> OtBooking:
    q = select(OtBooking).where(OtBooking.id == booking_id,
                                OtBooking.organization_id == principal.organization_id)
    b = db.scalar(q.with_for_update() if lock else q)
    if b is None:
        raise HTTPException(status_code=404, detail="Theatre booking not found")
    return b


def _next_phase(done: set[str]) -> str | None:
    return next((p for p in OT_CHECKLIST if p not in done), None)


def _booking_out(db: Session, b: OtBooking, detail: bool = False) -> OtBookingOut:
    out = OtBookingOut.model_validate(b)
    out.patient_name, out.patient_uhid = _names(db, [b.patient_id]).get(b.patient_id, ("", ""))
    room = db.get(OtRoom, b.room_id)
    out.room_code = room.code if room else ""
    checks = db.scalars(select(OtChecklist).where(OtChecklist.booking_id == b.id)).all()
    order = list(OT_CHECKLIST)
    out.next_checklist = None if b.status == "cancelled" else _next_phase({c.phase
                                                                          for c in checks})
    if detail:
        out.checklists = [OtChecklistOut.model_validate(c)
                          for c in sorted(checks, key=lambda c: order.index(c.phase))]
        out.op_notes = [OtNoteOut.model_validate(n) for n in db.scalars(
            select(OtNote).where(OtNote.booking_id == b.id).order_by(OtNote.created_at)).all()]
    return out


@ot_router.post("/bookings", response_model=OtBookingOut, status_code=status.HTTP_201_CREATED)
def book(payload: OtBookingIn, request: Request,
         principal: Principal = Depends(require_permission("ot.manage")),
         db: Session = Depends(get_db, scope="function")) -> OtBookingOut:
    room = db.scalar(select(OtRoom).where(OtRoom.id == payload.room_id,
                                          OtRoom.organization_id == principal.organization_id)
                     .with_for_update())  # serializes bookings of one room
    if room is None or not room.is_active:
        raise HTTPException(status_code=404, detail="Theatre not found or inactive")
    _patient(db, principal, payload.patient_id)
    if payload.admission_id:
        a = db.get(Admission, payload.admission_id)
        if a is None or a.organization_id != principal.organization_id \
                or a.patient_id != payload.patient_id:
            raise HTTPException(status_code=422, detail="Admission is not for this patient")
    clash = db.scalar(select(OtBooking).where(
        OtBooking.room_id == room.id, OtBooking.status.in_(("scheduled", "in_progress")),
        OtBooking.scheduled_start < payload.scheduled_end,
        OtBooking.scheduled_end > payload.scheduled_start))
    if clash is not None:
        raise HTTPException(status_code=409, detail=(
            f"{room.code} is booked {clash.scheduled_start.isoformat()} – "
            f"{clash.scheduled_end.isoformat()} ({clash.procedure_name})"))
    b = OtBooking(organization_id=principal.organization_id, branch_id=room.branch_id,
                  room_id=room.id, patient_id=payload.patient_id,
                  admission_id=payload.admission_id,
                  procedure_name=payload.procedure_name.strip(),
                  surgeon_user_id=payload.surgeon_user_id,
                  surgeon_name=payload.surgeon_name.strip(),
                  anaesthetist_name=payload.anaesthetist_name.strip(),
                  anaesthesia_type=payload.anaesthesia_type,
                  scheduled_start=payload.scheduled_start, scheduled_end=payload.scheduled_end,
                  notes=payload.notes.strip(), created_by=principal.user_id)
    db.add(b)
    db.flush()
    _audit(db, request, principal, "ot.booking.create", "ot_booking", b.id,
           {"room": room.code, "start": payload.scheduled_start.isoformat()})
    db.flush()
    db.refresh(b)
    out = _booking_out(db, b)
    db.commit()
    return out


@ot_router.get("/schedule", response_model=list[OtBookingOut])
def schedule(day: date | None = None, room_id: uuid.UUID | None = None,
             principal: Principal = Depends(require_permission("ot.read")),
             db: Session = Depends(get_db, scope="function")) -> list[OtBookingOut]:
    tz = org_tz(db, principal.organization_id)
    d = day or datetime.now(tz).date()
    start = datetime.combine(d, time.min, tz)
    q = select(OtBooking).where(OtBooking.organization_id == principal.organization_id,
                                OtBooking.scheduled_start < start + timedelta(days=1),
                                OtBooking.scheduled_end > start)
    if room_id:
        q = q.where(OtBooking.room_id == room_id)
    return [_booking_out(db, b) for b in db.scalars(q.order_by(OtBooking.scheduled_start)).all()]


@ot_router.get("/bookings/{booking_id}", response_model=OtBookingOut)
def get_booking(booking_id: uuid.UUID,
                principal: Principal = Depends(require_permission("ot.read")),
                db: Session = Depends(get_db, scope="function")) -> OtBookingOut:
    return _booking_out(db, _booking(db, principal, booking_id), detail=True)


@ot_router.post("/bookings/{booking_id}/checklist", response_model=OtBookingOut)
def complete_checklist(booking_id: uuid.UUID, payload: OtChecklistIn, request: Request,
                       principal: Principal = Depends(require_permission("ot.manage")),
                       db: Session = Depends(get_db, scope="function")) -> OtBookingOut:
    b = _booking(db, principal, booking_id, lock=True)
    if b.status in ("cancelled", "completed"):
        raise HTTPException(status_code=409, detail=f"Booking is {b.status}")
    done = set(db.scalars(select(OtChecklist.phase).where(OtChecklist.booking_id == b.id)))
    expected = _next_phase(done)
    if payload.phase != expected:
        raise HTTPException(status_code=409, detail=(
            f"Next checklist phase is {expected}" if expected else "Checklist is complete"))
    required = OT_CHECKLIST[payload.phase]
    unknown = sorted(set(payload.items) - set(required))
    missing = [k for k in required if payload.items.get(k) is not True]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown checklist items: {unknown}")
    if missing:
        raise HTTPException(status_code=422, detail={
            "message": "Every item must be confirmed before this phase is recorded",
            "unconfirmed": missing})
    if payload.phase == "sign_out" and b.status != "in_progress":
        raise HTTPException(status_code=409, detail="Start the case before sign out")
    db.add(OtChecklist(organization_id=principal.organization_id, booking_id=b.id,
                       phase=payload.phase, items={k: True for k in required},
                       note=payload.note.strip(), completed_by=principal.user_id))
    _audit(db, request, principal, "ot.checklist." + payload.phase, "ot_booking", b.id)
    db.flush()
    out = _booking_out(db, b, detail=True)
    db.commit()
    return out


@ot_router.post("/bookings/{booking_id}/start", response_model=OtBookingOut)
def start_case(booking_id: uuid.UUID, request: Request,
               principal: Principal = Depends(require_permission("ot.manage")),
               db: Session = Depends(get_db, scope="function")) -> OtBookingOut:
    b = _booking(db, principal, booking_id, lock=True)
    if b.status != "scheduled":
        raise HTTPException(status_code=409, detail=f"Booking is {b.status}")
    done = set(db.scalars(select(OtChecklist.phase).where(OtChecklist.booking_id == b.id)))
    if not {"sign_in", "time_out"} <= done:
        raise HTTPException(status_code=409,
                            detail="Complete sign in and time out before starting")
    b.status, b.actual_start, b.updated_at = "in_progress", _now(), _now()
    _audit(db, request, principal, "ot.booking.start", "ot_booking", b.id)
    db.flush()
    out = _booking_out(db, b, detail=True)
    db.commit()
    return out


@ot_router.post("/bookings/{booking_id}/complete", response_model=OtBookingOut)
def complete_case(booking_id: uuid.UUID, request: Request,
                  principal: Principal = Depends(require_permission("ot.manage")),
                  db: Session = Depends(get_db, scope="function")) -> OtBookingOut:
    b = _booking(db, principal, booking_id, lock=True)
    if b.status != "in_progress":
        raise HTTPException(status_code=409, detail=f"Booking is {b.status}")
    done = set(db.scalars(select(OtChecklist.phase).where(OtChecklist.booking_id == b.id)))
    if "sign_out" not in done:
        raise HTTPException(status_code=409, detail="Complete sign out before finishing")
    if not db.scalar(select(OtNote.id).where(OtNote.booking_id == b.id,
                                             OtNote.note_type == "operative")):
        raise HTTPException(status_code=409, detail="Write the operative note before finishing")
    b.status, b.actual_end, b.updated_at = "completed", _now(), _now()
    _audit(db, request, principal, "ot.booking.complete", "ot_booking", b.id)
    db.flush()
    out = _booking_out(db, b, detail=True)
    db.commit()
    return out


@ot_router.post("/bookings/{booking_id}/cancel", response_model=OtBookingOut)
def cancel_case(booking_id: uuid.UUID, payload: OtCancelIn, request: Request,
                principal: Principal = Depends(require_permission("ot.manage")),
                db: Session = Depends(get_db, scope="function")) -> OtBookingOut:
    b = _booking(db, principal, booking_id, lock=True)
    if b.status != "scheduled":
        raise HTTPException(status_code=409, detail="Only a scheduled case can be cancelled")
    b.status, b.cancel_reason, b.updated_at = "cancelled", payload.reason.strip(), _now()
    _audit(db, request, principal, "ot.booking.cancel", "ot_booking", b.id,
           {"reason": b.cancel_reason})
    db.flush()
    out = _booking_out(db, b, detail=True)
    db.commit()
    return out


@ot_router.post("/bookings/{booking_id}/notes", response_model=OtBookingOut,
                status_code=status.HTTP_201_CREATED)
def add_ot_note(booking_id: uuid.UUID, payload: OtNoteIn, request: Request,
                principal: Principal = Depends(require_permission("ot.manage")),
                db: Session = Depends(get_db, scope="function")) -> OtBookingOut:
    b = _booking(db, principal, booking_id)
    if b.status not in ("in_progress", "completed"):
        raise HTTPException(status_code=409, detail="Notes are written once the case starts")
    db.add(OtNote(organization_id=principal.organization_id, booking_id=b.id,
                  note_type=payload.note_type, text=payload.text.strip(),
                  created_by=principal.user_id))
    _audit(db, request, principal, "ot.note.create", "ot_booking", b.id,
           {"type": payload.note_type})
    db.flush()
    out = _booking_out(db, b, detail=True)
    db.commit()
    return out


# ================================================================ nursing (MAR, I/O, care)

def _admission(db: Session, principal: Principal, admission_id: uuid.UUID,
               active: bool = False) -> Admission:
    a = db.get(Admission, admission_id)
    if a is None or a.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Admission not found")
    if active and a.status != "admitted":
        raise HTTPException(status_code=409, detail="Patient is discharged")
    return a


def _mar_out(db: Session, o: MarOrder) -> MarOrderOut:
    out = MarOrderOut.model_validate(o)
    out.administrations = [MarAdministrationOut.model_validate(x) for x in db.scalars(
        select(MarAdministration).where(MarAdministration.order_id == o.id)
        .order_by(MarAdministration.administered_at.desc())).all()]
    return out


@nursing_router.get("/admissions/{admission_id}/mar", response_model=list[MarOrderOut])
def list_mar(admission_id: uuid.UUID,
             principal: Principal = Depends(require_permission("nursing.read")),
             db: Session = Depends(get_db, scope="function")) -> list[MarOrderOut]:
    _admission(db, principal, admission_id)
    rows = db.scalars(select(MarOrder).where(MarOrder.admission_id == admission_id)
                      .order_by(MarOrder.status, MarOrder.start_at)).all()
    return [_mar_out(db, o) for o in rows]


@nursing_router.post("/admissions/{admission_id}/mar", response_model=MarOrderOut,
                     status_code=status.HTTP_201_CREATED)
def prescribe(admission_id: uuid.UUID, payload: MarOrderIn, request: Request,
              principal: Principal = Depends(require_permission("mar.prescribe")),
              db: Session = Depends(get_db, scope="function")) -> MarOrderOut:
    a = _admission(db, principal, admission_id, active=True)
    o = MarOrder(organization_id=principal.organization_id, admission_id=a.id,
                 drug_id=payload.drug_id, drug_name=payload.drug_name.strip(),
                 dose=payload.dose.strip(), route=payload.route,
                 frequency=payload.frequency.strip(), prn=payload.prn,
                 instructions=payload.instructions.strip(), prescribed_by=principal.user_id)
    db.add(o)
    db.flush()
    _audit(db, request, principal, "mar.order.create", "mar_order", o.id,
           {"admission_id": str(a.id), "drug": o.drug_name})
    db.flush()
    db.refresh(o)
    out = _mar_out(db, o)
    db.commit()
    return out


@nursing_router.post("/mar/{order_id}/stop", response_model=MarOrderOut)
def stop_order(order_id: uuid.UUID, payload: MarStopIn, request: Request,
               principal: Principal = Depends(require_permission("mar.prescribe")),
               db: Session = Depends(get_db, scope="function")) -> MarOrderOut:
    o = db.scalar(select(MarOrder).where(MarOrder.id == order_id,
                                         MarOrder.organization_id == principal.organization_id)
                  .with_for_update())
    if o is None:
        raise HTTPException(status_code=404, detail="Medication order not found")
    if o.status != "active":
        raise HTTPException(status_code=409, detail="Order is already stopped")
    o.status, o.stop_reason, o.stop_at, o.stopped_by = "stopped", payload.reason.strip(), \
        _now(), principal.user_id
    _audit(db, request, principal, "mar.order.stop", "mar_order", o.id,
           {"reason": o.stop_reason})
    db.flush()
    out = _mar_out(db, o)
    db.commit()
    return out


@nursing_router.post("/mar/{order_id}/administer", response_model=MarOrderOut,
                     status_code=status.HTTP_201_CREATED)
def administer(order_id: uuid.UUID, payload: MarAdministerIn, request: Request,
               idempotency_key: str | None = Header(default=None),
               principal: Principal = Depends(require_permission("mar.administer")),
               db: Session = Depends(get_db, scope="function")) -> MarOrderOut:
    ep = f"POST /ipd/mar/{order_id}/administer"
    body = payload.model_dump(mode="json")
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=ep, payload=body)
    if replay is not None:
        return MarOrderOut.model_validate(replay["body"])
    o = db.scalar(select(MarOrder).where(MarOrder.id == order_id,
                                         MarOrder.organization_id == principal.organization_id))
    if o is None:
        raise HTTPException(status_code=404, detail="Medication order not found")
    if o.status != "active":
        raise HTTPException(status_code=409, detail="Order is stopped")
    _admission(db, principal, o.admission_id, active=True)
    at = payload.administered_at or _now()
    if at.tzinfo is None:
        raise HTTPException(status_code=422, detail="administered_at needs a time zone")
    if at > _now() + timedelta(minutes=5) or at < o.start_at - timedelta(minutes=5):
        raise HTTPException(status_code=422,
                            detail="Time must be between the order start and now")
    db.add(MarAdministration(organization_id=principal.organization_id, order_id=o.id,
                             admission_id=o.admission_id, status=payload.status,
                             dose_given=payload.dose_given.strip() or
                             (o.dose if payload.status == "given" else ""),
                             administered_at=at, note=payload.note.strip(),
                             administered_by=principal.user_id))
    _audit(db, request, principal, "mar.administer", "mar_order", o.id,
           {"status": payload.status})
    db.flush()
    out = _mar_out(db, o)
    idempotent_store(db, organization_id=principal.organization_id, key=idempotency_key,
                     endpoint=ep, payload=body, status=201, body=out.model_dump(mode="json"))
    db.commit()
    return out


@nursing_router.post("/admissions/{admission_id}/io", response_model=IoEntryOut,
                     status_code=status.HTTP_201_CREATED)
def add_io(admission_id: uuid.UUID, payload: IoIn,
           idempotency_key: str | None = Header(default=None),
           principal: Principal = Depends(require_permission("nursing.write")),
           db: Session = Depends(get_db, scope="function")) -> IoEntryOut:
    # a retried entry from the Android outbox must not be recorded twice
    ep = f"POST /ipd/admissions/{admission_id}/io"
    body = payload.model_dump(mode="json")
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=ep, payload=body)
    if replay is not None:
        return IoEntryOut.model_validate(replay["body"])
    a = _admission(db, principal, admission_id, active=True)
    at = payload.recorded_at or _now()
    if at.tzinfo is None or at > _now() + timedelta(minutes=5) or at < a.admitted_at:
        raise HTTPException(status_code=422,
                            detail="Time must have a zone and lie between admission and now")
    e = IoEntry(organization_id=principal.organization_id, admission_id=a.id,
                kind=payload.kind, route=payload.route, volume_ml=payload.volume_ml,
                recorded_at=at, note=payload.note.strip(), recorded_by=principal.user_id)
    db.add(e)
    db.flush()
    db.refresh(e)
    out = IoEntryOut.model_validate(e)
    idempotent_store(db, organization_id=principal.organization_id, key=idempotency_key,
                     endpoint=ep, payload=body, status=201, body=out.model_dump(mode="json"))
    db.commit()
    return out


@nursing_router.post("/io/{entry_id}/void", response_model=IoEntryOut)
def void_io(entry_id: uuid.UUID, payload: IoVoidIn, request: Request,
            principal: Principal = Depends(require_permission("nursing.write")),
            db: Session = Depends(get_db, scope="function")) -> IoEntryOut:
    e = db.scalar(select(IoEntry).where(IoEntry.id == entry_id,
                                        IoEntry.organization_id == principal.organization_id)
                  .with_for_update())
    if e is None:
        raise HTTPException(status_code=404, detail="Entry not found")
    if e.status != "active":
        raise HTTPException(status_code=409, detail="Entry is already void")
    e.status, e.void_reason, e.voided_by, e.voided_at = "void", payload.reason.strip(), \
        principal.user_id, _now()
    _audit(db, request, principal, "io.void", "io_entry", e.id, {"reason": e.void_reason})
    db.flush()
    out = IoEntryOut.model_validate(e)
    db.commit()
    return out


@nursing_router.get("/admissions/{admission_id}/io", response_model=list[IoDayOut])
def io_balance(admission_id: uuid.UUID,
               principal: Principal = Depends(require_permission("nursing.read")),
               db: Session = Depends(get_db, scope="function")) -> list[IoDayOut]:
    """Intake/output per calendar day in the organization's time zone, newest first;
    void entries are listed but not counted."""
    _admission(db, principal, admission_id)
    tz = org_tz(db, principal.organization_id)
    days: dict[str, list[IoEntry]] = defaultdict(list)
    for e in db.scalars(select(IoEntry).where(IoEntry.admission_id == admission_id)
                        .order_by(IoEntry.recorded_at)).all():
        days[e.recorded_at.astimezone(tz).date().isoformat()].append(e)
    out = []
    for d in sorted(days, reverse=True):
        live = [e for e in days[d] if e.status == "active"]
        intake = sum(e.volume_ml for e in live if e.kind == "intake")
        output = sum(e.volume_ml for e in live if e.kind == "output")
        routes: dict[str, int] = defaultdict(int)
        for e in live:
            routes[f"{e.kind}:{e.route}"] += e.volume_ml
        out.append(IoDayOut(date=d, intake_ml=intake, output_ml=output,
                            balance_ml=intake - output, by_route=dict(routes),
                            entries=[IoEntryOut.model_validate(e) for e in days[d]]))
    return out


@nursing_router.get("/admissions/{admission_id}/care-plans", response_model=list[CarePlanOut])
def list_care_plans(admission_id: uuid.UUID,
                    principal: Principal = Depends(require_permission("nursing.read")),
                    db: Session = Depends(get_db, scope="function")) -> list[CarePlanOut]:
    _admission(db, principal, admission_id)
    return [CarePlanOut.model_validate(c) for c in db.scalars(
        select(CarePlan).where(CarePlan.admission_id == admission_id)
        .order_by(CarePlan.status, CarePlan.created_at)).all()]


@nursing_router.post("/admissions/{admission_id}/care-plans", response_model=CarePlanOut,
                     status_code=status.HTTP_201_CREATED)
def add_care_plan(admission_id: uuid.UUID, payload: CarePlanIn,
                  principal: Principal = Depends(require_permission("nursing.write")),
                  db: Session = Depends(get_db, scope="function")) -> CarePlanOut:
    a = _admission(db, principal, admission_id, active=True)
    c = CarePlan(organization_id=principal.organization_id, admission_id=a.id,
                 problem=payload.problem.strip(), goal=payload.goal.strip(),
                 interventions=payload.interventions.strip(), created_by=principal.user_id,
                 updated_by=principal.user_id)
    db.add(c)
    db.flush()
    db.refresh(c)
    out = CarePlanOut.model_validate(c)
    db.commit()
    return out


@nursing_router.patch("/care-plans/{plan_id}", response_model=CarePlanOut)
def update_care_plan(plan_id: uuid.UUID, payload: CarePlanPatch,
                     principal: Principal = Depends(require_permission("nursing.write")),
                     db: Session = Depends(get_db, scope="function")) -> CarePlanOut:
    c = db.scalar(select(CarePlan).where(CarePlan.id == plan_id,
                                         CarePlan.organization_id == principal.organization_id)
                  .with_for_update())
    if c is None:
        raise HTTPException(status_code=404, detail="Care plan not found")
    if c.status == "resolved":
        raise HTTPException(status_code=409, detail="Care plan is resolved")
    if payload.evaluation is not None:
        c.evaluation = payload.evaluation.strip()
    if payload.status == "resolved":
        c.status, c.resolved_at = "resolved", _now()
    c.updated_by, c.updated_at = principal.user_id, _now()
    db.flush()
    db.refresh(c)
    out = CarePlanOut.model_validate(c)
    db.commit()
    return out


