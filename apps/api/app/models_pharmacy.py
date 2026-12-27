"""M9.1 pharmacy commercial models (migration 0021).

The sale flow writes, in ONE transaction:
- a dispense, with FEFO or a scanned batch, plus 'dispense' stock movements
- a pharmacy invoice: GST-inclusive prices, one invoice per dispense
- the payments, plus the ledger charge and payment entries

Returns write a credit note, restock movements and refunds the same way.
Masters (suppliers, product tax data, settings) are per organization.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, \
    Numeric, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.functions import now

from .db import Base


def _org() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"),
                         nullable=False)


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                         server_default=text("gen_random_uuid()"))


def _fk(table: str, *, nullable: bool = False, ondelete: str = "RESTRICT"):
    return mapped_column(UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete=ondelete),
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


class PharmacySettings(Base):
    """Pricing policy chosen by the organization (OWNER_DECISIONS A5)."""

    __tablename__ = "pharmacy_settings"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    default_margin_pct: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0,
                                                      server_default="0")
    max_discount_pct: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0,
                                                    server_default="0")
    round_to_rupee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                                 server_default=text("false"))
    require_rx_for_scheduled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True,
                                                           server_default=text("true"))
    updated_by: Mapped[uuid.UUID | None] = _user()
    updated_at: Mapped[datetime] = _ts()

    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_pharmacy_settings_org"),
        CheckConstraint("default_margin_pct >= 0 AND default_margin_pct <= 500",
                        name="ck_phset_margin"),
        CheckConstraint("max_discount_pct >= 0 AND max_discount_pct <= 100",
                        name="ck_phset_discount"),
    )


class PharmacyProduct(Base):
    """Per-organization tax and stocking data for a catalogue drug."""

    __tablename__ = "pharmacy_products"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    drug_id: Mapped[uuid.UUID] = _fk("drug_catalog")
    hsn_code: Mapped[str] = _txt(8)
    gst_rate: Mapped[float] = _rate()
    margin_pct: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    reorder_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0,
                                               server_default="0")
    barcode: Mapped[str] = _txt(64)
    schedule: Mapped[str] = _txt(4, "otc")
    pack_label: Mapped[str] = _txt(40)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True,
                                            server_default=text("true"))
    updated_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()

    __table_args__ = (
        UniqueConstraint("organization_id", "drug_id", name="uq_phprod_org_drug"),
        CheckConstraint("gst_rate IN (0, 5, 12, 18, 28)", name="ck_phprod_gst_rate"),
        CheckConstraint("hsn_code = '' OR hsn_code ~ '^[0-9]{4,8}$'", name="ck_phprod_hsn"),
        CheckConstraint("schedule IN ('otc','g','h','h1','x')", name="ck_phprod_schedule"),
        CheckConstraint("margin_pct IS NULL OR (margin_pct >= 0 AND margin_pct <= 500)",
                        name="ck_phprod_margin"),
        CheckConstraint("reorder_level >= 0", name="ck_phprod_reorder"),
        Index("ix_phprod_org_barcode", "organization_id", "barcode",
              postgresql_where=text("barcode <> ''")),
    )


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    gstin: Mapped[str] = _txt(15)
    drug_licence_no: Mapped[str] = _txt(60)
    phone: Mapped[str] = _txt(20)
    email: Mapped[str] = _txt(120)
    address: Mapped[str] = _txt(300)
    status: Mapped[str] = _txt(10, "active")
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()

    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_supplier_org_name"),
        CheckConstraint("status IN ('active','inactive')", name="ck_supplier_status"),
        CheckConstraint(
            "gstin = '' OR gstin ~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$'",
            name="ck_supplier_gstin"),
    )


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    branch_id: Mapped[uuid.UUID] = _fk("branches")
    supplier_id: Mapped[uuid.UUID] = _fk("suppliers")
    po_number: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = _txt(12, "draft")
    expected_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = _txt(500)
    estimated_total: Mapped[float] = _money()
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()

    __table_args__ = (
        UniqueConstraint("organization_id", "po_number", name="uq_po_org_number"),
        CheckConstraint("status IN ('draft','ordered','partial','received','cancelled')",
                        name="ck_po_status"),
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    purchase_order_id: Mapped[uuid.UUID] = _fk("purchase_orders", ondelete="CASCADE")
    drug_id: Mapped[uuid.UUID] = _fk("drug_catalog")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    rate: Mapped[float] = _money()
    gst_rate: Mapped[float] = _rate()
    received_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0,
                                                   server_default="0")
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    __table_args__ = (
        CheckConstraint("quantity > 0 AND rate >= 0", name="ck_poitem_amounts"),
        CheckConstraint("received_quantity >= 0", name="ck_poitem_received"),
        Index("ix_poitem_org_po", "organization_id", "purchase_order_id"),
    )


class GoodsReceipt(Base):
    """Immutable goods receipt note (trigger)."""

    __tablename__ = "goods_receipts"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    branch_id: Mapped[uuid.UUID] = _fk("branches")
    supplier_id: Mapped[uuid.UUID] = _fk("suppliers")
    purchase_order_id: Mapped[uuid.UUID | None] = _fk("purchase_orders", nullable=True)
    grn_number: Mapped[str] = mapped_column(String(20), nullable=False)
    supplier_invoice_no: Mapped[str] = _txt(40)
    supplier_invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    taxable_total: Mapped[float] = _money()
    tax_total: Mapped[float] = _money()
    total: Mapped[float] = _money()
    notes: Mapped[str] = _txt(500)
    received_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()

    __table_args__ = (
        UniqueConstraint("organization_id", "grn_number", name="uq_grn_org_number"),
    )


class GoodsReceiptItem(Base):
    __tablename__ = "goods_receipt_items"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    goods_receipt_id: Mapped[uuid.UUID] = _fk("goods_receipts", ondelete="CASCADE")
    purchase_order_item_id: Mapped[uuid.UUID | None] = _fk("purchase_order_items",
                                                           nullable=True)
    drug_id: Mapped[uuid.UUID] = _fk("drug_catalog")
    batch_id: Mapped[uuid.UUID] = _fk("stock_batches")
    batch_number: Mapped[str] = mapped_column(String(60), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    free_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0,
                                               server_default="0")
    purchase_rate: Mapped[float] = _money()
    mrp: Mapped[float] = _money()
    selling_price: Mapped[float] = _money()
    gst_rate: Mapped[float] = _rate()
    line_taxable: Mapped[float] = _money()
    line_tax: Mapped[float] = _money()

    __table_args__ = (
        CheckConstraint("quantity > 0 AND free_quantity >= 0", name="ck_grnitem_qty"),
        CheckConstraint("purchase_rate >= 0 AND mrp >= 0 AND selling_price >= 0",
                        name="ck_grnitem_prices"),
        CheckConstraint("mrp = 0 OR selling_price <= mrp", name="ck_grnitem_mrp_cap"),
        Index("ix_grnitem_org_grn", "organization_id", "goods_receipt_id"),
    )


class CreditNote(Base):
    """Immutable credit note: a return, cancellation or adjustment."""

    __tablename__ = "credit_notes"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    branch_id: Mapped[uuid.UUID] = _fk("branches")
    invoice_id: Mapped[uuid.UUID] = _fk("invoices")
    cn_number: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    kind: Mapped[str] = _txt(12, "return")
    taxable_total: Mapped[float] = _money()
    tax_total: Mapped[float] = _money()
    total: Mapped[float] = _money()
    refunded_amount: Mapped[float] = _money()
    refund_method: Mapped[str] = _txt(10)
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()

    __table_args__ = (
        UniqueConstraint("organization_id", "cn_number", name="uq_cn_org_number"),
        CheckConstraint("kind IN ('return','cancel','adjustment')", name="ck_cn_kind"),
        CheckConstraint("total > 0 AND refunded_amount >= 0 AND refunded_amount <= total",
                        name="ck_cn_amounts"),
        Index("ix_cn_org_invoice", "organization_id", "invoice_id"),
    )


class CreditNoteItem(Base):
    __tablename__ = "credit_note_items"

    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    credit_note_id: Mapped[uuid.UUID] = _fk("credit_notes", ondelete="CASCADE")
    invoice_item_id: Mapped[uuid.UUID] = _fk("invoice_items")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    restocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                            server_default=text("false"))
    taxable: Mapped[float] = _money()
    tax: Mapped[float] = _money()
    amount: Mapped[float] = _money()

    __table_args__ = (
        CheckConstraint("quantity > 0 AND amount > 0", name="ck_cnitem_amounts"),
        Index("ix_cnitem_org_item", "organization_id", "invoice_item_id"),
    )
