"""M9.2 IPD billing schemas."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models_ipd import CATEGORIES
from .schemas import StrictModel

GST_RATES = (0, 5, 12, 18, 28)
UNITS = ("day", "visit", "each", "hour")
PAY_METHODS = ("cash", "upi", "card")


def _gst(v: float) -> float:
    if v not in GST_RATES:
        raise ValueError(f"gst_rate must be one of {GST_RATES}")
    return v


def _category(v: str) -> str:
    if v not in CATEGORIES:
        raise ValueError(f"category must be one of {CATEGORIES}")
    return v


# --- settings ---------------------------------------------------------------------------
class IpdSettingsIn(StrictModel):
    bed_day_rule: str = Field(pattern="^(calendar_day|per_24h)$")
    grace_hours: int = Field(default=0, ge=0, le=23)
    count_discharge_day: bool = False
    max_discount_pct: float = Field(default=0, ge=0, le=100)


class IpdSettingsOut(BaseModel):
    configured: bool
    bed_day_rule: str | None = None
    grace_hours: int = 0
    count_discharge_day: bool = False
    max_discount_pct: float = 0


# --- tariff ------------------------------------------------------------------------------
class TariffIn(StrictModel):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=160)
    category: str
    unit: str = "each"
    rate: float = Field(ge=0, le=10_000_000)
    gst_rate: float = 0
    sac_code: str = Field(default="", max_length=8, pattern=r"^[0-9]*$")
    lab_test_id: uuid.UUID | None = None
    is_active: bool = True

    _c = field_validator("category")(classmethod(lambda cls, v: _category(v)))
    _g = field_validator("gst_rate")(classmethod(lambda cls, v: _gst(v)))

    @field_validator("unit")
    @classmethod
    def _unit(cls, v: str) -> str:
        if v not in UNITS:
            raise ValueError(f"unit must be one of {UNITS}")
        return v


class TariffPatch(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    rate: float | None = Field(default=None, ge=0, le=10_000_000)
    gst_rate: float | None = None
    sac_code: str | None = Field(default=None, max_length=8, pattern=r"^[0-9]*$")
    is_active: bool | None = None

    @field_validator("gst_rate")
    @classmethod
    def _g(cls, v: float | None) -> float | None:
        return None if v is None else _gst(v)


class TariffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    category: str
    unit: str
    rate: float
    gst_rate: float
    sac_code: str
    lab_test_id: uuid.UUID | None
    is_active: bool


class WardRoomIn(StrictModel):
    room_tariff_id: uuid.UUID | None


# --- packages -----------------------------------------------------------------------------
class PackageIn(StrictModel):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=160)
    price: float = Field(gt=0, le=100_000_000)
    gst_rate: float = 0
    covered_categories: list[str] = Field(default_factory=list, max_length=len(CATEGORIES))
    notes: str = Field(default="", max_length=500)
    is_active: bool = True

    _g = field_validator("gst_rate")(classmethod(lambda cls, v: _gst(v)))

    @field_validator("covered_categories")
    @classmethod
    def _cats(cls, v: list[str]) -> list[str]:
        return sorted({_category(c) for c in v})


class PackageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    price: float
    gst_rate: float
    covered_categories: list[str]
    notes: str
    is_active: bool


class ApplyPackageIn(StrictModel):
    package_id: uuid.UUID


class VoidIn(StrictModel):
    reason: str = Field(min_length=3, max_length=300)


# --- charges ------------------------------------------------------------------------------
class ChargeIn(StrictModel):
    """Either a tariff item (its rate and tax apply) or an ad-hoc line."""
    tariff_item_id: uuid.UUID | None = None
    quantity: float = Field(default=1, gt=0, le=10_000)
    service_date: date | None = None
    note: str = Field(default="", max_length=120)
    # ad-hoc only
    category: str | None = None
    description: str | None = Field(default=None, min_length=2, max_length=200)
    unit_rate: float | None = Field(default=None, ge=0, le=10_000_000)
    gst_rate: float = 0

    _g = field_validator("gst_rate")(classmethod(lambda cls, v: _gst(v)))

    @field_validator("category")
    @classmethod
    def _c(cls, v: str | None) -> str | None:
        return None if v is None else _category(v)


class PostLabIn(StrictModel):
    lab_order_id: uuid.UUID


class PostPharmacyIn(StrictModel):
    dispense_id: uuid.UUID


class ChargeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    tariff_item_id: uuid.UUID | None
    category: str
    description: str
    quantity: float
    unit_rate: float
    gst_rate: float
    amount: float
    tax: float
    service_date: date
    source: str
    status: str
    void_reason: str
    created_at: datetime


class PostResultOut(BaseModel):
    posted: list[ChargeOut]
    skipped: int  # already posted earlier


# --- deposits and discounts --------------------------------------------------------------
class DepositIn(StrictModel):
    amount: float = Field(gt=0, le=100_000_000)
    method: str = Field(pattern="^(cash|upi|card)$")
    reference: str = Field(default="", max_length=80)


class DepositOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    receipt_number: str
    kind: str
    amount: float
    method: str
    reference: str
    created_at: datetime


class DiscountIn(StrictModel):
    amount: float = Field(gt=0, le=100_000_000)
    reason: str = Field(min_length=3, max_length=300)


class DiscountDecisionIn(StrictModel):
    approve: bool
    note: str = Field(default="", max_length=300)


class DiscountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    amount: float
    reason: str
    status: str
    decision_note: str
    requested_by: uuid.UUID | None
    decided_by: uuid.UUID | None
    created_at: datetime
    decided_at: datetime | None


# --- running bill and settlement ---------------------------------------------------------
class BillLine(BaseModel):
    key: str  # "bed:<tariff>:<first day>" | "charge:<id>" | "package:<id>"
    category: str
    description: str
    quantity: float
    unit_rate: float
    gst_rate: float
    amount: float  # pre-tax, before discount
    tax: float
    included_in_package: bool = False
    sac_code: str = ""
    charge_id: uuid.UUID | None = None


class BillOut(BaseModel):
    admission_id: uuid.UUID
    patient_id: uuid.UUID
    patient_name: str
    patient_uhid: str
    admitted_at: datetime
    discharged_at: datetime | None
    status: str  # admitted | discharged
    configured: bool
    bed_days: int
    unpriced_wards: list[str]
    lines: list[BillLine]
    subtotal: float  # pre-tax, billable lines only
    discount: float  # approved
    tax_total: float
    total: float
    deposits: float  # net of deposit refunds
    balance: float  # total - deposits (negative = to refund)
    pending_discounts: float
    package: str | None
    settled: bool
    invoice_id: uuid.UUID | None
    invoice_number: str | None
    amount_paid: float = 0
    credited_total: float = 0
    balance_due: float = 0
    deposits_list: list[DepositOut] = []
    discounts: list[DiscountOut] = []


class SettleIn(StrictModel):
    refund_method: str = Field(default="cash", pattern="^(cash|upi|card)$")
    payments: list[DepositIn] = Field(default_factory=list, max_length=5)
    notes: str = Field(default="", max_length=500)


class IpdCreditNoteIn(StrictModel):
    amount: float = Field(gt=0, le=100_000_000)
    reason: str = Field(min_length=3, max_length=300)
