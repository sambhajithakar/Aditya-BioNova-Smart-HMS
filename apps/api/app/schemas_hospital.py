"""M9.4 / M9.5 schemas: emergency, operation theatre, MAR, intake/output, care plans."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .schemas import StrictModel

ER_ARRIVAL = ("walk_in", "ambulance", "referred", "police", "other")
ER_OPEN = ("waiting", "in_treatment", "observation")
ER_CLOSED = ("admitted", "discharged", "referred", "lama", "expired")
ANAESTHESIA = ("general", "spinal", "epidural", "regional", "local", "sedation", "none")
MAR_ROUTES = ("oral", "iv", "im", "sc", "sl", "topical", "inhalation", "pr", "ng", "other")
IO_INTAKE = ("oral", "iv", "ng", "blood", "other")
IO_OUTPUT = ("urine", "drain", "vomit", "stool", "ng_aspirate", "other")

# WHO surgical safety checklist, one key per item; every item must be confirmed
OT_CHECKLIST = {
    "sign_in": ("identity_confirmed", "site_marked", "consent_signed",
                "anaesthesia_check_done", "pulse_oximeter_on", "allergy_known",
                "airway_risk_assessed", "blood_loss_risk_assessed"),
    "time_out": ("team_introduced", "patient_procedure_site_confirmed",
                 "antibiotic_prophylaxis_considered", "critical_events_reviewed",
                 "imaging_displayed_if_needed"),
    "sign_out": ("procedure_recorded", "counts_correct", "specimen_labelled",
                 "equipment_problems_addressed", "recovery_plan_reviewed"),
}


def _one_of(v: str, allowed: tuple[str, ...], name: str) -> str:
    if v not in allowed:
        raise ValueError(f"{name} must be one of {allowed}")
    return v


class Vitals(StrictModel):
    bp_systolic: int | None = Field(default=None, ge=30, le=300)
    bp_diastolic: int | None = Field(default=None, ge=10, le=200)
    pulse: int | None = Field(default=None, ge=10, le=300)
    spo2: int | None = Field(default=None, ge=30, le=100)
    temp_c: float | None = Field(default=None, ge=25, le=45)
    resp_rate: int | None = Field(default=None, ge=2, le=80)
    gcs: int | None = Field(default=None, ge=3, le=15)
    pain: int | None = Field(default=None, ge=0, le=10)
    glucose_mg_dl: int | None = Field(default=None, ge=10, le=1500)


# --- emergency --------------------------------------------------------------------

class ErVisitIn(StrictModel):
    branch_id: uuid.UUID
    patient_id: uuid.UUID | None = None
    unidentified_label: str = Field(default="", max_length=120)
    arrival_mode: str = "walk_in"
    chief_complaint: str = Field(min_length=2, max_length=300)

    @field_validator("arrival_mode")
    @classmethod
    def _mode(cls, v: str) -> str:
        return _one_of(v, ER_ARRIVAL, "arrival_mode")

    @model_validator(mode="after")
    def _identity(self) -> "ErVisitIn":
        if self.patient_id is None and not self.unidentified_label.strip():
            raise ValueError("give a patient or a description of the unidentified patient")
        return self


class ErTriageIn(StrictModel):
    level: int = Field(ge=1, le=5)
    vitals: Vitals = Field(default_factory=Vitals)
    note: str = Field(default="", max_length=2000)


class ErStatusIn(StrictModel):
    status: str

    @field_validator("status")
    @classmethod
    def _s(cls, v: str) -> str:
        return _one_of(v, ("in_treatment", "observation"), "status")


class ErMlcIn(StrictModel):
    mlc_number: str = Field(default="", max_length=40)
    police_station: str = Field(default="", max_length=120)
    details: str = Field(min_length=5, max_length=1000)


class ErNoteIn(StrictModel):
    text: str = Field(min_length=2, max_length=2000)


class ErLinkIn(StrictModel):
    patient_id: uuid.UUID


class ErDisposeIn(StrictModel):
    disposition: str
    note: str = Field(min_length=3, max_length=1000)
    admission_id: uuid.UUID | None = None

    @field_validator("disposition")
    @classmethod
    def _d(cls, v: str) -> str:
        return _one_of(v, ER_CLOSED, "disposition")


class ErEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    text: str
    created_by: uuid.UUID | None
    created_at: datetime


class ErVisitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    branch_id: uuid.UUID
    er_number: str
    patient_id: uuid.UUID | None
    patient_name: str = ""
    patient_uhid: str = ""
    unidentified_label: str
    arrival_mode: str
    arrived_at: datetime
    triage_level: int | None
    triaged_at: datetime | None
    chief_complaint: str
    vitals: dict
    is_mlc: bool
    mlc_number: str
    police_station: str
    mlc_details: str
    status: str
    disposition_at: datetime | None
    disposition_note: str
    admission_id: uuid.UUID | None
    events: list[ErEventOut] = []


# --- operation theatre ---------------------------------------------------------------

class OtRoomIn(StrictModel):
    branch_id: uuid.UUID
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)


class OtRoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    branch_id: uuid.UUID
    code: str
    name: str
    is_active: bool


class OtBookingIn(StrictModel):
    room_id: uuid.UUID
    patient_id: uuid.UUID
    admission_id: uuid.UUID | None = None
    procedure_name: str = Field(min_length=2, max_length=200)
    surgeon_user_id: uuid.UUID | None = None
    surgeon_name: str = Field(default="", max_length=120)
    anaesthetist_name: str = Field(default="", max_length=120)
    anaesthesia_type: str = "general"
    scheduled_start: datetime
    scheduled_end: datetime
    notes: str = Field(default="", max_length=500)

    @field_validator("anaesthesia_type")
    @classmethod
    def _a(cls, v: str) -> str:
        return _one_of(v, ANAESTHESIA, "anaesthesia_type")

    @model_validator(mode="after")
    def _times(self) -> "OtBookingIn":
        if self.scheduled_start.tzinfo is None or self.scheduled_end.tzinfo is None:
            raise ValueError("times must include a time zone")
        if self.scheduled_end <= self.scheduled_start:
            raise ValueError("scheduled_end must be after scheduled_start")
        if (self.scheduled_end - self.scheduled_start).total_seconds() > 24 * 3600:
            raise ValueError("a booking cannot exceed 24 hours")
        if not self.surgeon_user_id and not self.surgeon_name.strip():
            raise ValueError("give the surgeon")
        return self


class OtChecklistIn(StrictModel):
    phase: str
    items: dict[str, bool]
    note: str = Field(default="", max_length=500)

    @field_validator("phase")
    @classmethod
    def _p(cls, v: str) -> str:
        return _one_of(v, tuple(OT_CHECKLIST), "phase")


class OtCancelIn(StrictModel):
    reason: str = Field(min_length=3, max_length=300)


class OtNoteIn(StrictModel):
    note_type: str
    text: str = Field(min_length=3, max_length=8000)

    @field_validator("note_type")
    @classmethod
    def _t(cls, v: str) -> str:
        return _one_of(v, ("operative", "anaesthesia", "post_op", "other"), "note_type")


class OtChecklistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    phase: str
    items: dict
    note: str
    completed_by: uuid.UUID | None
    completed_at: datetime


class OtNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    note_type: str
    text: str
    created_by: uuid.UUID | None
    created_at: datetime


class OtBookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    branch_id: uuid.UUID
    room_id: uuid.UUID
    room_code: str = ""
    patient_id: uuid.UUID
    patient_name: str = ""
    patient_uhid: str = ""
    admission_id: uuid.UUID | None
    procedure_name: str
    surgeon_user_id: uuid.UUID | None
    surgeon_name: str
    anaesthetist_name: str
    anaesthesia_type: str
    scheduled_start: datetime
    scheduled_end: datetime
    actual_start: datetime | None
    actual_end: datetime | None
    status: str
    cancel_reason: str
    notes: str
    checklists: list[OtChecklistOut] = []
    op_notes: list[OtNoteOut] = []
    next_checklist: str | None = None


# --- MAR, intake/output, care plans -----------------------------------------------------

class MarOrderIn(StrictModel):
    drug_id: uuid.UUID | None = None
    drug_name: str = Field(min_length=2, max_length=200)
    dose: str = Field(min_length=1, max_length=60)
    route: str
    frequency: str = Field(min_length=1, max_length=40)
    prn: bool = False
    instructions: str = Field(default="", max_length=500)

    @field_validator("route")
    @classmethod
    def _r(cls, v: str) -> str:
        return _one_of(v, MAR_ROUTES, "route")


class MarStopIn(StrictModel):
    reason: str = Field(min_length=3, max_length=300)


class MarAdministerIn(StrictModel):
    status: str = "given"
    dose_given: str = Field(default="", max_length=60)
    note: str = Field(default="", max_length=500)
    administered_at: datetime | None = None

    @field_validator("status")
    @classmethod
    def _s(cls, v: str) -> str:
        return _one_of(v, ("given", "held", "refused", "missed"), "status")

    @model_validator(mode="after")
    def _reason(self) -> "MarAdministerIn":
        if self.status != "given" and len(self.note.strip()) < 3:
            raise ValueError("a reason is required when a dose is not given")
        return self


class MarAdministrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: str
    dose_given: str
    administered_at: datetime
    note: str
    administered_by: uuid.UUID | None


class MarOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    admission_id: uuid.UUID
    drug_id: uuid.UUID | None
    drug_name: str
    dose: str
    route: str
    frequency: str
    prn: bool
    instructions: str
    start_at: datetime
    stop_at: datetime | None
    status: str
    stop_reason: str
    prescribed_by: uuid.UUID | None
    administrations: list[MarAdministrationOut] = []


class IoIn(StrictModel):
    kind: str
    route: str
    volume_ml: int = Field(ge=1, le=10000)
    note: str = Field(default="", max_length=300)
    recorded_at: datetime | None = None

    @model_validator(mode="after")
    def _route(self) -> "IoIn":
        allowed = IO_INTAKE if self.kind == "intake" else IO_OUTPUT if self.kind == "output" \
            else None
        if allowed is None:
            raise ValueError("kind must be intake or output")
        _one_of(self.route, allowed, f"route for {self.kind}")
        return self


class IoVoidIn(StrictModel):
    reason: str = Field(min_length=3, max_length=300)


class IoEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    route: str
    volume_ml: int
    recorded_at: datetime
    note: str
    status: str
    void_reason: str


class IoDayOut(BaseModel):
    date: str
    intake_ml: int
    output_ml: int
    balance_ml: int
    by_route: dict[str, int]
    entries: list[IoEntryOut]


class CarePlanIn(StrictModel):
    problem: str = Field(min_length=3, max_length=300)
    goal: str = Field(min_length=3, max_length=500)
    interventions: str = Field(min_length=3, max_length=2000)


class CarePlanPatch(StrictModel):
    evaluation: str | None = Field(default=None, max_length=2000)
    status: str | None = None

    @field_validator("status")
    @classmethod
    def _s(cls, v: str | None) -> str | None:
        return None if v is None else _one_of(v, ("active", "resolved"), "status")


class CarePlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    admission_id: uuid.UUID
    problem: str
    goal: str
    interventions: str
    evaluation: str
    status: str
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
