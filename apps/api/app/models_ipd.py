"""M9.2 IPD billing models (migration 0022).

Prices and charging rules are the hospital owner's data; nothing is built
in. The running bill is computed on demand:
- bed days from the stay's ward history and the owner's bed-day rule
- posted charges (manual, lab, pharmacy), net of voids
- a package (covered categories are not billed again)
- approved discounts, less advances

Settlement freezes it into one IPD invoice per stay.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import ARRAY, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, \
    Integer, Numeric, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.functions import now

from .db import Base

CATEGORIES = ("room", "doctor_visit", "service", "procedure", "nursing", "lab",
              "pharmacy", "consumable", "other")
_CAT_SQL = ",".join(f"'{c}'" for c in CATEGORIES)
_GST_SQL = "gst_rate IN (0, 5, 12, 18, 28)"


def _org() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"),
                         nullable=False)


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                         server_default=text("gen_random_uuid()"))


def _fk(table: str, *, nullable: bool = False):
    return mapped_column(UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete="RESTRICT"),
                         nullable=nullable)


def _user() -> Mapped[uuid.UUID | None]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
                         nullable=True)


def _money() -> Mapped[float]:
    return mapped_column(Numeric(12, 2), nullable=False, default=0, server_default="0")


def _rate() -> Mapped[float]:
    return mapped_column(Numeric(5, 2), nullable=False, default=0, server_default="0")


def _txt(length: int, default: str = "") -> Mapped[str]:
    return mapped_column(String(length), nullable=False, default=default,
                         server_default=default)


def _ts() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=now())


def _cats() -> Mapped[list[str]]:
    return mapped_column(ARRAY(String(20)), nullable=False, default=list, server_default="{}")


class IpdBillingSettings(Base):
    __tablename__ = "ipd_billing_settings"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    bed_day_rule: Mapped[str] = _txt(20, "calendar_day")
    grace_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=0,
                                             server_default="0")
    count_discharge_day: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                                      server_default="false")
    max_discount_pct: Mapped[float] = _rate()
    updated_by: Mapped[uuid.UUID | None] = _user()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_ipd_settings_org"),
        CheckConstraint("bed_day_rule IN ('calendar_day','per_24h')", name="ck_ipd_bed_rule"),
        CheckConstraint("grace_hours BETWEEN 0 AND 23", name="ck_ipd_grace"),
        CheckConstraint("max_discount_pct BETWEEN 0 AND 100", name="ck_ipd_max_discount"),
    )


class IpdTariffItem(Base):
    __tablename__ = "ipd_tariff_items"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    unit: Mapped[str] = _txt(10, "each")
    rate: Mapped[float] = _money()
    gst_rate: Mapped[float] = _rate()
    sac_code: Mapped[str] = _txt(8)
    lab_test_id: Mapped[uuid.UUID | None] = _fk("lab_test_catalog", nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True,
                                            server_default="true")
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_ipd_tariff_code"),
        CheckConstraint(f"category IN ({_CAT_SQL})", name="ck_ipd_tariff_category"),
        CheckConstraint("unit IN ('day','visit','each','hour')", name="ck_ipd_tariff_unit"),
        CheckConstraint("rate >= 0", name="ck_ipd_tariff_rate"),
        CheckConstraint(_GST_SQL, name="ck_ipd_tariff_gst"),
        CheckConstraint("lab_test_id IS NULL OR category = 'lab'", name="ck_ipd_tariff_lab"),
        Index("uq_ipd_tariff_lab_test", "organization_id", "lab_test_id", unique=True,
              postgresql_where=text("lab_test_id IS NOT NULL")),
    )


class IpdPackage(Base):
    __tablename__ = "ipd_packages"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    price: Mapped[float] = _money()
    gst_rate: Mapped[float] = _rate()
    covered_categories: Mapped[list[str]] = _cats()
    notes: Mapped[str] = _txt(500)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True,
                                            server_default="true")
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_ipd_package_code"),
        CheckConstraint("price > 0", name="ck_ipd_package_price"),
        CheckConstraint(_GST_SQL, name="ck_ipd_package_gst"),
        CheckConstraint(f"covered_categories <@ ARRAY[{_CAT_SQL}]::varchar[]",
                        name="ck_ipd_package_cats"),
    )


class IpdAdmissionPackage(Base):
    __tablename__ = "ipd_admission_packages"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    package_id: Mapped[uuid.UUID] = _fk("ipd_packages")
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    price: Mapped[float] = _money()
    gst_rate: Mapped[float] = _rate()
    covered_categories: Mapped[list[str]] = _cats()
    status: Mapped[str] = _txt(10, "active")
    void_reason: Mapped[str] = _txt(300)
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    voided_by: Mapped[uuid.UUID | None] = _user()
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        CheckConstraint("status IN ('active','void')", name="ck_ipd_adm_pkg_status"),
        CheckConstraint("price > 0", name="ck_ipd_adm_pkg_price"),
        Index("uq_ipd_adm_pkg_active", "admission_id", unique=True,
              postgresql_where=text("status = 'active'")),
    )


class IpdCharge(Base):
    __tablename__ = "ipd_charges"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    tariff_item_id: Mapped[uuid.UUID | None] = _fk("ipd_tariff_items", nullable=True)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    unit_rate: Mapped[float] = _money()
    gst_rate: Mapped[float] = _rate()
    amount: Mapped[float] = _money()
    tax: Mapped[float] = _money()
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = _txt(12, "manual")
    source_ref: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = _txt(10, "active")
    void_reason: Mapped[str] = _txt(300)
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    voided_by: Mapped[uuid.UUID | None] = _user()
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        CheckConstraint(f"category IN ({_CAT_SQL})", name="ck_ipd_charge_category"),
        CheckConstraint("quantity > 0", name="ck_ipd_charge_qty"),
        CheckConstraint("unit_rate >= 0 AND amount >= 0 AND tax >= 0",
                        name="ck_ipd_charge_money"),
        CheckConstraint(_GST_SQL, name="ck_ipd_charge_gst"),
        CheckConstraint("source IN ('manual','lab','pharmacy')", name="ck_ipd_charge_source"),
        CheckConstraint("(source = 'manual') = (source_ref IS NULL)", name="ck_ipd_charge_ref"),
        CheckConstraint("status IN ('active','void')", name="ck_ipd_charge_status"),
        CheckConstraint("(status = 'void') = (voided_at IS NOT NULL)", name="ck_ipd_charge_void"),
        Index("ix_ipd_charges_admission", "organization_id", "admission_id"),
        Index("uq_ipd_charge_source_once", "source", "source_ref", unique=True,
              postgresql_where=text("source_ref IS NOT NULL AND status = 'active'")),
    )


class IpdDeposit(Base):
    __tablename__ = "ipd_deposits"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    receipt_number: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = _txt(10, "deposit")
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    reference: Mapped[str] = _txt(80)
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("organization_id", "receipt_number", name="uq_ipd_deposit_receipt"),
        CheckConstraint("kind IN ('deposit','refund')", name="ck_ipd_deposit_kind"),
        CheckConstraint("amount > 0", name="ck_ipd_deposit_amount"),
        CheckConstraint("method IN ('cash','upi','card')", name="ck_ipd_deposit_method"),
        Index("ix_ipd_deposits_admission", "organization_id", "admission_id"),
    )


class IpdDiscount(Base):
    __tablename__ = "ipd_discounts"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = _txt(10, "pending")
    decision_note: Mapped[str] = _txt(300)
    requested_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    decided_by: Mapped[uuid.UUID | None] = _user()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_ipd_discount_amount"),
        CheckConstraint("status IN ('pending','approved','rejected')",
                        name="ck_ipd_discount_status"),
        CheckConstraint("(status = 'pending') = (decided_at IS NULL)",
                        name="ck_ipd_discount_decided"),
    )
