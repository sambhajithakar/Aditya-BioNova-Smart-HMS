"""M9.1 pharmacy commercial API schemas."""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .schemas import InvoiceDetailOut, StrictModel

_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_HSN_RE = re.compile(r"^[0-9]{4,8}$")
GST_RATES = (0, 5, 12, 18, 28)
SCHEDULES = ("otc", "g", "h", "h1", "x")
SCHEDULES_NEEDING_RX = ("h", "h1", "x")
SALE_PAY_METHODS = ("cash", "upi", "card")


# --- settings and products ------------------------------------------------------------
class PharmacySettingsIn(StrictModel):
    default_margin_pct: float = Field(default=0, ge=0, le=500)
    max_discount_pct: float = Field(default=0, ge=0, le=100)
    round_to_rupee: bool = False
    require_rx_for_scheduled: bool = True


class PharmacySettingsOut(PharmacySettingsIn):
    model_config = ConfigDict(from_attributes=True)
    configured: bool = False  # False = nothing saved yet; these are the neutral defaults


class ProductIn(StrictModel):
    hsn_code: str = Field(default="", max_length=8)
    gst_rate: float = 0
    margin_pct: float | None = Field(default=None, ge=0, le=500)
    reorder_level: int = Field(default=0, ge=0, le=1_000_000)
    barcode: str = Field(default="", max_length=64)
    schedule: str = "otc"
    pack_label: str = Field(default="", max_length=40)
    is_active: bool = True

    @field_validator("hsn_code")
    @classmethod
    def _hsn(cls, v: str) -> str:
        v = v.strip()
        if v and not _HSN_RE.match(v):
            raise ValueError("hsn_code must be 4 to 8 digits")
        return v

    @field_validator("gst_rate")
    @classmethod
    def _gst(cls, v: float) -> float:
        if v not in GST_RATES:
            raise ValueError(f"gst_rate must be one of {GST_RATES}")
        return v

    @field_validator("schedule")
    @classmethod
    def _schedule(cls, v: str) -> str:
        v = v.lower()
        if v not in SCHEDULES:
            raise ValueError(f"schedule must be one of {SCHEDULES}")
        return v


class ProductOut(BaseModel):
    drug_id: uuid.UUID
    generic_name: str
    hsn_code: str = ""
    gst_rate: float = 0
    margin_pct: float | None = None
    reorder_level: int = 0
    barcode: str = ""
    schedule: str = "otc"
    pack_label: str = ""
    is_active: bool = True
    configured: bool = False
    on_hand: int = 0


class LookupBatchOut(BaseModel):
    batch_id: uuid.UUID
    branch_id: uuid.UUID
    batch_number: str
    expiry_date: date
    quantity_on_hand: int
    mrp: float
    selling_price: float
    unit_price: float | None  # what a sale charges per unit (GST-inclusive); None = not priced


class LookupOut(BaseModel):
    product: ProductOut
    matched_batch_id: uuid.UUID | None = None
    batches: list[LookupBatchOut] = []


# --- suppliers -------------------------------------------------------------------------
class SupplierIn(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    gstin: str = Field(default="", max_length=15)
    drug_licence_no: str = Field(default="", max_length=60)
    phone: str = Field(default="", max_length=20)
    email: str = Field(default="", max_length=120)
    address: str = Field(default="", max_length=300)

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v: str) -> str:
        v = v.strip().upper()
        if v and not _GSTIN_RE.match(v):
            raise ValueError("gstin is not a valid 15-character GSTIN")
        return v


class SupplierUpdateIn(StrictModel):
    gstin: str | None = Field(default=None, max_length=15)
    drug_licence_no: str | None = Field(default=None, max_length=60)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    status: str | None = None

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip().upper()
        if v and not _GSTIN_RE.match(v):
            raise ValueError("gstin is not a valid 15-character GSTIN")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str | None) -> str | None:
        if v is not None and v not in ("active", "inactive"):
            raise ValueError("status must be active or inactive")
        return v


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    gstin: str
    drug_licence_no: str
    phone: str
    email: str
    address: str
    status: str
    created_at: datetime


# --- purchase orders -----------------------------------------------------------------
class POItemIn(StrictModel):
    drug_id: uuid.UUID
    quantity: int = Field(gt=0, le=1_000_000)
    rate: float = Field(default=0, ge=0, le=10_000_000)
    gst_rate: float = 0

    @field_validator("gst_rate")
    @classmethod
    def _gst(cls, v: float) -> float:
        if v not in GST_RATES:
            raise ValueError(f"gst_rate must be one of {GST_RATES}")
        return v


class POIn(StrictModel):
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    expected_date: date | None = None
    notes: str = Field(default="", max_length=500)
    items: list[POItemIn] = Field(min_length=1, max_length=200)


class POItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    drug_id: uuid.UUID
    generic_name: str = ""
    quantity: int
    rate: float
    gst_rate: float
    received_quantity: int


class POOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    supplier_name: str = ""
    po_number: str
    status: str
    expected_date: date | None
    notes: str
    estimated_total: float
    created_at: datetime
    items: list[POItemOut] = []


# --- goods receipts -----------------------------------------------------------------
class GRNItemIn(StrictModel):
    drug_id: uuid.UUID
    purchase_order_item_id: uuid.UUID | None = None
    batch_number: str = Field(min_length=1, max_length=60)
    expiry_date: date
    quantity: int = Field(gt=0, le=1_000_000)
    free_quantity: int = Field(default=0, ge=0, le=1_000_000)
    purchase_rate: float = Field(ge=0, le=10_000_000)  # per unit, excluding GST
    gst_rate: float = 0
    mrp: float = Field(default=0, ge=0, le=10_000_000)  # per unit, GST-inclusive
    selling_price: float = Field(default=0, ge=0, le=10_000_000)  # 0 = price from MRP/margin
    barcode: str = Field(default="", max_length=64)

    @field_validator("gst_rate")
    @classmethod
    def _gst(cls, v: float) -> float:
        if v not in GST_RATES:
            raise ValueError(f"gst_rate must be one of {GST_RATES}")
        return v

    @model_validator(mode="after")
    def _mrp_cap(self) -> "GRNItemIn":
        if self.mrp > 0 and self.selling_price > self.mrp:
            raise ValueError("selling_price cannot exceed MRP")
        return self


class GRNIn(StrictModel):
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None = None
    supplier_invoice_no: str = Field(default="", max_length=40)
    supplier_invoice_date: date | None = None
    notes: str = Field(default="", max_length=500)
    items: list[GRNItemIn] = Field(min_length=1, max_length=200)


class GRNItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    drug_id: uuid.UUID
    batch_id: uuid.UUID
    batch_number: str
    expiry_date: date
    quantity: int
    free_quantity: int
    purchase_rate: float
    mrp: float
    selling_price: float
    gst_rate: float
    line_taxable: float
    line_tax: float


class GRNOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    grn_number: str
    supplier_invoice_no: str
    supplier_invoice_date: date | None
    taxable_total: float
    tax_total: float
    total: float
    notes: str
    created_at: datetime
    items: list[GRNItemOut] = []


# --- sales -----------------------------------------------------------------------------
class SaleItemIn(StrictModel):
    drug_id: uuid.UUID
    quantity: int = Field(gt=0, le=100_000)
    batch_id: uuid.UUID | None = None  # scanned batch; otherwise FEFO


class SalePaymentIn(StrictModel):
    method: str
    amount: float = Field(gt=0, le=10_000_000)

    @field_validator("method")
    @classmethod
    def _method(cls, v: str) -> str:
        if v not in SALE_PAY_METHODS:
            raise ValueError(f"method must be one of {SALE_PAY_METHODS}")
        return v


class SaleIn(StrictModel):
    branch_id: uuid.UUID
    prescription_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None
    customer_name: str = Field(default="", max_length=120)
    items: list[SaleItemIn] = Field(min_length=1, max_length=100)
    discount: float = Field(default=0, ge=0, le=10_000_000)
    payments: list[SalePaymentIn] = Field(default=[], max_length=5)
    notes: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _subject(self) -> "SaleIn":
        self.customer_name = self.customer_name.strip()
        if not (self.prescription_id or self.patient_id or self.customer_name):
            raise ValueError("a prescription, a patient or a customer name is required")
        if len({(i.drug_id, i.batch_id) for i in self.items}) != len(self.items):
            raise ValueError("each drug (and batch) may appear only once")
        return self


class CreditNoteItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_item_id: uuid.UUID
    quantity: int
    restocked: bool
    taxable: float
    tax: float
    amount: float


class CreditNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_id: uuid.UUID
    cn_number: str
    reason: str
    kind: str
    taxable_total: float
    tax_total: float
    total: float
    refunded_amount: float
    refund_method: str
    created_at: datetime
    items: list[CreditNoteItemOut] = []


class SaleLineOut(BaseModel):
    invoice_item_id: uuid.UUID
    drug_id: uuid.UUID | None
    generic_name: str
    batch_id: uuid.UUID | None
    batch_number: str
    expiry_date: date | None
    hsn_code: str
    quantity: int
    returned_quantity: int
    mrp: float
    unit_price: float
    gst_rate: float
    taxable: float
    cgst: float
    sgst: float
    line_total: float
    schedule: str


class SaleOut(BaseModel):
    invoice: InvoiceDetailOut
    lines: list[SaleLineOut] = []
    credit_notes: list[CreditNoteOut] = []
    patient_name: str = ""
    patient_uhid: str = ""
    prescription_id: uuid.UUID | None = None
    balance_due: float = 0
    gst_summary: list[dict] = []


class ReturnItemIn(StrictModel):
    invoice_item_id: uuid.UUID
    quantity: int = Field(gt=0, le=100_000)
    restock: bool = True  # False for damaged returns: no stock comes back


class ReturnIn(StrictModel):
    items: list[ReturnItemIn] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=3, max_length=300)


class CancelIn(StrictModel):
    reason: str = Field(min_length=3, max_length=300)
