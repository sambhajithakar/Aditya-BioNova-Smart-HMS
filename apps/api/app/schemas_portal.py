"""M9.8 patient portal and advanced report schemas."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from .schemas import StrictModel, _normalize_phone_digits


class PortalPhoneIn(StrictModel):
    phone: str = Field(min_length=6, max_length=20)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        digits = _normalize_phone_digits(v)
        if not 10 <= len(digits) <= 15:
            raise ValueError("phone must contain 10-15 digits")
        return digits


class PortalVerifyIn(PortalPhoneIn):
    code: str = Field(pattern=r"^\d{6}$")


class PortalOrgOut(BaseModel):
    slug: str
    name: str


class PortalOtpOut(BaseModel):
    sent: bool = True
    expires_in: int
    # always the same reply whether or not the number is registered
    message: str = "If this number is registered with the hospital, a code has been sent."


class PortalTokenOut(BaseModel):
    token: str
    expires_at: datetime


class PortalPatientOut(BaseModel):
    id: uuid.UUID
    uhid: str
    full_name: str
    gender: str
    date_of_birth: date | None


class PortalBranchOut(BaseModel):
    id: uuid.UUID
    name: str
    address: str | None = None
    phone: str | None = None


class PortalMeOut(BaseModel):
    organization_name: str
    phone_masked: str
    patients: list[PortalPatientOut]
    branches: list[PortalBranchOut]


class PortalSlotOut(BaseModel):
    starts_at: datetime
    ends_at: datetime
    available: bool


class PortalBookIn(StrictModel):
    patient_id: uuid.UUID
    branch_id: uuid.UUID
    starts_at: datetime
    reason: str = Field(default="", max_length=300)


class PortalAppointmentOut(BaseModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    branch_name: str
    starts_at: datetime
    ends_at: datetime
    status: str
    reason: str
    booked_online: bool


class PortalRxItemOut(BaseModel):
    drug: str
    dose: str
    route: str
    frequency: str
    duration_days: int
    instructions: str


class PortalRxOut(BaseModel):
    id: uuid.UUID
    signed_at: datetime | None
    prescriber_name: str
    diagnosis_text: str
    advice: str
    follow_up: str
    items: list[PortalRxItemOut]


class PortalLabOut(BaseModel):
    order_id: uuid.UUID
    test_name: str
    value: str
    unit: str
    reference_range: str
    flag: str
    released_at: datetime | None


class PortalDocOut(BaseModel):
    id: uuid.UUID
    doc_number: str
    kind: str
    signed_at: datetime | None
    signer_name: str
    content: dict


class PortalInvoiceOut(BaseModel):
    id: uuid.UUID
    invoice_number: str
    invoice_kind: str
    issued_at: datetime | None
    total: float
    amount_paid: float
    balance: float
    status: str


# --- advanced reports ----------------------------------------------------------------
class DoctorPerfRow(BaseModel):
    user_id: uuid.UUID | None
    name: str
    consultations: int
    patients: int
    prescriptions_signed: int
    avg_wait_minutes: float | None
    avg_consult_minutes: float | None
    revenue: float


class DoctorPerfOut(BaseModel):
    date_from: date
    date_to: date
    rows: list[DoctorPerfRow]
    note: str


class ProfitStream(BaseModel):
    stream: str
    collected: float
    refunded: float
    net: float


class ProfitOut(BaseModel):
    date_from: date
    date_to: date
    streams: list[ProfitStream]
    revenue_net: float
    pharmacy_cost_of_goods: float
    gross_profit: float
    expenses: float
    expense_by_category: list[dict]
    net_profit: float
    basis: str


class QueueDisplayRow(BaseModel):
    token_number: int
    status: str
    doctor_name: str
    patient_initials: str


class QueueDisplayOut(BaseModel):
    branch_name: str
    service_date: date
    now_serving: list[QueueDisplayRow]
    waiting: list[QueueDisplayRow]
    waiting_count: int
    generated_at: datetime
