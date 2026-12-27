"""M9.3 lab commercial schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .schemas import StrictModel

_GST = (0, 5, 12, 18, 28)


def _gst(v: float) -> float:
    if v not in _GST:
        raise ValueError(f"gst_rate must be one of {_GST}")
    return v


class LabPriceIn(StrictModel):
    price: float = Field(ge=0, le=10_000_000)
    gst_rate: float = 0
    sac_code: str = Field(default="", max_length=8)
    is_active: bool = True

    @field_validator("gst_rate")
    @classmethod
    def _g(cls, v: float) -> float:
        return _gst(v)


class LabPriceRow(BaseModel):
    test_id: uuid.UUID
    code: str
    name: str
    specimen_type: str
    unit: str
    price: float | None = None
    gst_rate: float = 0
    sac_code: str = ""
    is_active: bool = False


class LabPanelIn(StrictModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=160)
    price: float = Field(ge=0, le=10_000_000)
    gst_rate: float = 0
    test_ids: list[uuid.UUID] = Field(min_length=2, max_length=50)

    @field_validator("gst_rate")
    @classmethod
    def _g(cls, v: float) -> float:
        return _gst(v)


class LabPanelPatch(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    price: float | None = Field(default=None, ge=0, le=10_000_000)
    is_active: bool | None = None


class LabPanelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    price: float
    gst_rate: float
    test_ids: list[uuid.UUID]
    is_active: bool


class LabRangeIn(StrictModel):
    test_id: uuid.UUID
    sex: str = "any"
    age_min_years: int = Field(default=0, ge=0, le=150)
    age_max_years: int = Field(default=150, ge=0, le=150)
    low: float | None = None
    high: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    ref_text: str = Field(default="", max_length=120)

    @field_validator("sex")
    @classmethod
    def _sex(cls, v: str) -> str:
        if v not in ("any", "male", "female"):
            raise ValueError("sex must be any, male or female")
        return v

    @model_validator(mode="after")
    def _order(self) -> "LabRangeIn":
        if self.age_max_years < self.age_min_years:
            raise ValueError("age_max_years must be >= age_min_years")
        if self.low is not None and self.high is not None and self.low > self.high:
            raise ValueError("low must be <= high")
        if self.critical_low is not None and self.low is not None \
                and self.critical_low > self.low:
            raise ValueError("critical_low must be <= low")
        if self.critical_high is not None and self.high is not None \
                and self.critical_high < self.high:
            raise ValueError("critical_high must be >= high")
        if all(v is None for v in (self.low, self.high, self.critical_low,
                                   self.critical_high)) and not self.ref_text:
            raise ValueError("give limits or a reference text")
        return self


class LabRangePatch(StrictModel):
    is_active: bool


class LabRangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    test_id: uuid.UUID
    sex: str
    age_min_years: int
    age_max_years: int
    low: float | None
    high: float | None
    critical_low: float | None
    critical_high: float | None
    ref_text: str
    is_active: bool


class LabInvoiceIn(StrictModel):
    panel_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    discount: float = Field(default=0, ge=0, le=10_000_000)


class LabInvoiceOut(BaseModel):
    order_id: uuid.UUID
    invoice_id: uuid.UUID
    invoice_number: str
    total: float
    status: str


class CriticalAckIn(StrictModel):
    communicated_to: str = Field(min_length=2, max_length=160)
    note: str = Field(default="", max_length=500)


class CriticalRow(BaseModel):
    result_id: uuid.UUID
    order_id: uuid.UUID
    patient_id: uuid.UUID
    patient_name: str
    uhid: str
    test_code: str
    test_name: str
    value_text: str
    value_numeric: float | None
    unit: str
    reference_range: str
    status: str
    created_at: datetime
    acknowledged_at: datetime | None = None
    acknowledged_by: uuid.UUID | None = None
    communicated_to: str = ""


class TestCount(BaseModel):
    code: str
    name: str
    count: int


class LabAnalyticsOut(BaseModel):
    date_from: str
    date_to: str
    orders: int
    orders_by_status: dict[str, int]
    top_tests: list[TestCount]
    released_results: int
    median_tat_hours: float | None
    critical_results: int
    critical_unacknowledged: int
    lab_invoices: int
    lab_revenue: float


class Hl7ImportOut(BaseModel):
    order_id: uuid.UUID
    imported: int
    message_control_id: str
    order_status: str
