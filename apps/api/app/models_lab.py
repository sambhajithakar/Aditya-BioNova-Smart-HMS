"""M9.3 laboratory commercial models (migration 0024).

Prices, panels and reference ranges are the organization's own data; nothing
is built in. Critical acknowledgements and the order→invoice link are
immutable records.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ARRAY, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, \
    Numeric, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.functions import now

from .db import Base

_GST_SQL = "gst_rate IN (0, 5, 12, 18, 28)"


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                         server_default=text("gen_random_uuid()"))


def _org() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"),
                         nullable=False)


def _fk(table: str, nullable: bool = False, ondelete: str = "RESTRICT"):
    return mapped_column(UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete=ondelete),
                         nullable=nullable)


def _user():
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
                         nullable=True)


def _ts():
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=now())


class LabPrice(Base):
    __tablename__ = "lab_prices"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    test_id: Mapped[uuid.UUID] = _fk("lab_test_catalog")
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default="0")
    sac_code: Mapped[str] = mapped_column(String(8), nullable=False, server_default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    updated_by: Mapped[uuid.UUID | None] = _user()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("organization_id", "test_id", name="uq_lab_price_test"),
        CheckConstraint("price >= 0", name="ck_lab_price_nonneg"),
        CheckConstraint(_GST_SQL, name="ck_lab_price_gst"),
    )


class LabPanel(Base):
    __tablename__ = "lab_panels"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default="0")
    test_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_lab_panel_code"),
        CheckConstraint("price >= 0", name="ck_lab_panel_price"),
        CheckConstraint(_GST_SQL, name="ck_lab_panel_gst"),
        CheckConstraint("cardinality(test_ids) >= 2", name="ck_lab_panel_tests"),
    )


class LabReferenceRange(Base):
    __tablename__ = "lab_reference_ranges"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    test_id: Mapped[uuid.UUID] = _fk("lab_test_catalog")
    sex: Mapped[str] = mapped_column(String(10), nullable=False, server_default="any")
    age_min_years: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    age_max_years: Mapped[int] = mapped_column(Integer, nullable=False, server_default="150")
    low: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    high: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    critical_low: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    critical_high: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    ref_text: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    updated_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (
        CheckConstraint("sex IN ('any','male','female')", name="ck_lab_range_sex"),
        CheckConstraint("age_min_years >= 0 AND age_max_years >= age_min_years",
                        name="ck_lab_range_age"),
        CheckConstraint("low IS NULL OR high IS NULL OR low <= high", name="ck_lab_range_lh"),
        CheckConstraint("critical_low IS NULL OR low IS NULL OR critical_low <= low",
                        name="ck_lab_range_clow"),
        CheckConstraint("critical_high IS NULL OR high IS NULL OR critical_high >= high",
                        name="ck_lab_range_chigh"),
        Index("ix_lab_range_test", "organization_id", "test_id"),
    )


class LabCriticalAck(Base):
    __tablename__ = "lab_critical_acks"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    result_id: Mapped[uuid.UUID] = _fk("lab_results")
    communicated_to: Mapped[str] = mapped_column(String(160), nullable=False)
    note: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
    acknowledged_by: Mapped[uuid.UUID | None] = _user()
    acknowledged_at: Mapped[datetime] = _ts()
    __table_args__ = (UniqueConstraint("result_id", name="uq_lab_critical_ack_result"),)


class LabOrderInvoice(Base):
    __tablename__ = "lab_order_invoices"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    order_id: Mapped[uuid.UUID] = _fk("lab_orders")
    invoice_id: Mapped[uuid.UUID] = _fk("invoices")
    created_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_lab_order_invoice_order"),
        UniqueConstraint("invoice_id", name="uq_lab_order_invoice_invoice"),
    )
