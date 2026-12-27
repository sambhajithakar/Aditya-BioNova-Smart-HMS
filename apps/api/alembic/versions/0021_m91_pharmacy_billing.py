"""M9.1: pharmacy commercial module.

* ``pharmacy_settings``: per-organization pricing policy (margin, discount
  limit, rounding). Nothing is hard-coded; defaults are neutral.
* ``pharmacy_products``: per-organization product data on top of the global
  ``drug_catalog``: HSN, GST rate, margin, reorder level, barcode and drug
  schedule (H, H1 and X need a prescription).
* ``suppliers``: supplier master (GSTIN, drug licence).
* ``purchase_orders`` and ``purchase_order_items``.
* ``goods_receipts`` and ``goods_receipt_items`` (immutable). A GRN creates
  stock batches with MRP and selling price, plus 'receive' movements.
* ``stock_batches`` gains ``mrp``, ``selling_price``, ``barcode``,
  ``supplier_id`` and ``purchase_gst_rate``. The selling price can never
  exceed the MRP.
* invoices:
  - gain ``invoice_kind`` (opd, pharmacy, ipd, lab), ``customer_name`` for
    walk-in OTC sales, ``dispense_id`` (unique: one bill per dispense),
    ``prices_include_tax`` and ``credited_total``
  - ``patient_id`` becomes optional for walk-in pharmacy sales only
* ``invoice_items`` gains the drug, batch, HSN, MRP and dispense line.
* ``dispenses`` gains ``customer_name`` (walk-in).
* ``credit_notes`` and ``credit_note_items`` (immutable) record returns and
  cancellations. A credit note posts a ``credit_note`` ledger entry, at most
  once per note. Invariant: ledger balance = total - credited - paid.

Revision ID: 0021
Revises: 0020
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

GUC_ORG = "nullif(current_setting('app.current_org_id', true), '')::uuid"

PERMS = [
    ("pharmacy.sell", "Bill pharmacy sales (Rx and OTC), take payments, process returns"),
    ("pharmacy.purchase", "Manage suppliers, purchase orders and goods receipts"),
    ("pharmacy.reports", "View pharmacy sales, purchase, GST and profitability reports"),
    ("pharmacy.discount_override", "Give discounts above the configured limit"),
    ("pharmacy.settings", "Configure pharmacy pricing policy and product tax data"),
]
ROLE_GRANTS = {
    "owner": [p for p, _ in PERMS],
    "admin": [p for p, _ in PERMS],
    "pharmacist": ["pharmacy.sell", "pharmacy.purchase", "pharmacy.reports"],
    "billing": ["pharmacy.sell", "pharmacy.reports"],
    "auditor": ["pharmacy.reports"],
}
NEW_TABLES = (
    "pharmacy_settings", "pharmacy_products", "suppliers",
    "purchase_orders", "purchase_order_items",
    "goods_receipts", "goods_receipt_items",
    "credit_notes", "credit_note_items",
)
IMMUTABLE = ("goods_receipts", "goods_receipt_items", "credit_notes", "credit_note_items")


def _pk() -> sa.Column:
    return sa.Column("id", UUID(as_uuid=True), primary_key=True,
                     server_default=sa.text("gen_random_uuid()"))


def _org() -> sa.Column:
    return sa.Column("organization_id", UUID(as_uuid=True),
                     sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)


def _fk(name: str, table: str, *, nullable: bool = False, ondelete: str = "RESTRICT"):
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey(f"{table}.id", ondelete=ondelete),
                     nullable=nullable)


def _user(name: str) -> sa.Column:
    return _fk(name, "users", nullable=True, ondelete="SET NULL")


def _money(name: str, default: str = "0") -> sa.Column:
    return sa.Column(name, sa.Numeric(12, 2), nullable=False, server_default=default)


def _rate(name: str) -> sa.Column:
    return sa.Column(name, sa.Numeric(5, 2), nullable=False, server_default="0")


def _ts(name: str = "created_at") -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False,
                     server_default=sa.text("now()"))


def _txt(name: str, length: int, default: str = "") -> sa.Column:
    return sa.Column(name, sa.String(length), nullable=False, server_default=default)


def upgrade() -> None:
    # --- masters ------------------------------------------------------------------
    op.create_table(
        "pharmacy_settings", _pk(), _org(),
        sa.Column("default_margin_pct", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("max_discount_pct", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("round_to_rupee", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("require_rx_for_scheduled", sa.Boolean(), nullable=False,
                  server_default=sa.text("true")),
        _user("updated_by"), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", name="uq_pharmacy_settings_org"),
        sa.CheckConstraint("default_margin_pct >= 0 AND default_margin_pct <= 500",
                           name="ck_phset_margin"),
        sa.CheckConstraint("max_discount_pct >= 0 AND max_discount_pct <= 100",
                           name="ck_phset_discount"),
    )
    op.create_table(
        "pharmacy_products", _pk(), _org(), _fk("drug_id", "drug_catalog"),
        _txt("hsn_code", 8), _rate("gst_rate"),
        sa.Column("margin_pct", sa.Numeric(6, 2), nullable=True),
        sa.Column("reorder_level", sa.Integer(), nullable=False, server_default="0"),
        _txt("barcode", 64), _txt("schedule", 4, "otc"),
        _txt("pack_label", 40),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        _user("updated_by"), _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "drug_id", name="uq_phprod_org_drug"),
        sa.CheckConstraint("gst_rate IN (0, 5, 12, 18, 28)", name="ck_phprod_gst_rate"),
        sa.CheckConstraint("hsn_code = '' OR hsn_code ~ '^[0-9]{4,8}$'", name="ck_phprod_hsn"),
        sa.CheckConstraint("schedule IN ('otc','g','h','h1','x')", name="ck_phprod_schedule"),
        sa.CheckConstraint("margin_pct IS NULL OR (margin_pct >= 0 AND margin_pct <= 500)",
                           name="ck_phprod_margin"),
        sa.CheckConstraint("reorder_level >= 0", name="ck_phprod_reorder"),
    )
    op.create_index("ix_phprod_org_barcode", "pharmacy_products",
                    ["organization_id", "barcode"],
                    postgresql_where=sa.text("barcode <> ''"))
    op.create_table(
        "suppliers", _pk(), _org(),
        sa.Column("name", sa.String(160), nullable=False),
        _txt("gstin", 15), _txt("drug_licence_no", 60), _txt("phone", 20),
        _txt("email", 120), _txt("address", 300),
        _txt("status", 10, "active"),
        _user("created_by"), _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "name", name="uq_supplier_org_name"),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_supplier_status"),
        sa.CheckConstraint(
            "gstin = '' OR gstin ~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$'",
            name="ck_supplier_gstin"),
    )

    # --- purchasing -----------------------------------------------------------------
    op.create_table(
        "purchase_orders", _pk(), _org(), _fk("branch_id", "branches"),
        _fk("supplier_id", "suppliers"),
        sa.Column("po_number", sa.String(20), nullable=False),
        _txt("status", 12, "draft"),
        sa.Column("expected_date", sa.Date(), nullable=True),
        _txt("notes", 500), _money("estimated_total"),
        _user("created_by"), _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "po_number", name="uq_po_org_number"),
        sa.CheckConstraint(
            "status IN ('draft','ordered','partial','received','cancelled')",
            name="ck_po_status"),
    )
    op.create_table(
        "purchase_order_items", _pk(), _org(),
        _fk("purchase_order_id", "purchase_orders", ondelete="CASCADE"),
        _fk("drug_id", "drug_catalog"),
        sa.Column("quantity", sa.Integer(), nullable=False),
        _money("rate"), _rate("gst_rate"),
        sa.Column("received_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("quantity > 0 AND rate >= 0", name="ck_poitem_amounts"),
        sa.CheckConstraint("received_quantity >= 0", name="ck_poitem_received"),
    )
    op.create_index("ix_poitem_org_po", "purchase_order_items",
                    ["organization_id", "purchase_order_id"])
    op.create_table(
        "goods_receipts", _pk(), _org(), _fk("branch_id", "branches"),
        _fk("supplier_id", "suppliers"),
        _fk("purchase_order_id", "purchase_orders", nullable=True),
        sa.Column("grn_number", sa.String(20), nullable=False),
        _txt("supplier_invoice_no", 40),
        sa.Column("supplier_invoice_date", sa.Date(), nullable=True),
        _money("taxable_total"), _money("tax_total"), _money("total"),
        _txt("notes", 500), _user("received_by"), _ts(),
        sa.UniqueConstraint("organization_id", "grn_number", name="uq_grn_org_number"),
    )
    op.create_table(
        "goods_receipt_items", _pk(), _org(),
        _fk("goods_receipt_id", "goods_receipts", ondelete="CASCADE"),
        _fk("purchase_order_item_id", "purchase_order_items", nullable=True),
        _fk("drug_id", "drug_catalog"), _fk("batch_id", "stock_batches"),
        sa.Column("batch_number", sa.String(60), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("free_quantity", sa.Integer(), nullable=False, server_default="0"),
        _money("purchase_rate"), _money("mrp"), _money("selling_price"), _rate("gst_rate"),
        _money("line_taxable"), _money("line_tax"),
        sa.CheckConstraint("quantity > 0 AND free_quantity >= 0", name="ck_grnitem_qty"),
        sa.CheckConstraint("purchase_rate >= 0 AND mrp >= 0 AND selling_price >= 0",
                           name="ck_grnitem_prices"),
        sa.CheckConstraint("mrp = 0 OR selling_price <= mrp", name="ck_grnitem_mrp_cap"),
    )
    op.create_index("ix_grnitem_org_grn", "goods_receipt_items",
                    ["organization_id", "goods_receipt_id"])

    # --- batches: commercial fields ---------------------------------------------------
    op.add_column("stock_batches", _money("mrp"))
    op.add_column("stock_batches", _money("selling_price"))
    op.add_column("stock_batches", _txt("barcode", 64))
    op.add_column("stock_batches", _fk("supplier_id", "suppliers", nullable=True))
    op.add_column("stock_batches", _rate("purchase_gst_rate"))
    op.create_check_constraint("ck_batch_prices", "stock_batches",
                               "mrp >= 0 AND selling_price >= 0")
    op.create_check_constraint("ck_batch_mrp_cap", "stock_batches",
                               "mrp = 0 OR selling_price <= mrp")

    # --- invoices: kinds, walk-in, credit notes ------------------------------------------
    op.add_column("invoices", _txt("invoice_kind", 10, "opd"))
    op.add_column("invoices", _txt("customer_name", 120))
    op.add_column("invoices", _fk("dispense_id", "dispenses", nullable=True))
    op.add_column("invoices", sa.Column("prices_include_tax", sa.Boolean(), nullable=False,
                                        server_default=sa.text("false")))
    op.add_column("invoices", _money("credited_total"))
    op.alter_column("invoices", "patient_id", nullable=True)
    op.create_check_constraint("ck_inv_kind", "invoices",
                               "invoice_kind IN ('opd','pharmacy','ipd','lab')")
    op.create_check_constraint(
        "ck_inv_subject", "invoices",
        "patient_id IS NOT NULL OR (invoice_kind = 'pharmacy' AND customer_name <> '')")
    op.create_check_constraint("ck_inv_credited_bound", "invoices",
                               "credited_total >= 0 AND credited_total <= total")
    op.create_index("uq_inv_dispense", "invoices", ["dispense_id"], unique=True,
                    postgresql_where=sa.text("dispense_id IS NOT NULL"))
    op.create_index("ix_inv_org_kind_issued", "invoices",
                    ["organization_id", "invoice_kind", "issued_at"])
    op.add_column("invoice_items", _fk("drug_id", "drug_catalog", nullable=True))
    op.add_column("invoice_items", _fk("batch_id", "stock_batches", nullable=True))
    op.add_column("invoice_items", _fk("dispense_item_id", "dispense_items", nullable=True))
    op.add_column("invoice_items", _txt("hsn_code", 8))
    op.add_column("invoice_items", _money("mrp"))
    op.add_column("invoice_items", _money("line_tax"))
    op.add_column("dispenses", _txt("customer_name", 120))
    op.drop_constraint("ck_dispense_has_subject", "dispenses", type_="check")
    op.create_check_constraint(
        "ck_dispense_has_subject", "dispenses",
        "prescription_id IS NOT NULL OR patient_id IS NOT NULL OR customer_name <> ''")

    op.create_table(
        "credit_notes", _pk(), _org(), _fk("branch_id", "branches"),
        _fk("invoice_id", "invoices"),
        sa.Column("cn_number", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        _txt("kind", 12, "return"),
        _money("taxable_total"), _money("tax_total"), _money("total"),
        _money("refunded_amount"), _txt("refund_method", 10),
        _user("created_by"), _ts(),
        sa.UniqueConstraint("organization_id", "cn_number", name="uq_cn_org_number"),
        sa.CheckConstraint("kind IN ('return','cancel','adjustment')", name="ck_cn_kind"),
        sa.CheckConstraint("total > 0 AND refunded_amount >= 0 AND refunded_amount <= total",
                           name="ck_cn_amounts"),
    )
    op.create_index("ix_cn_org_invoice", "credit_notes", ["organization_id", "invoice_id"])
    op.create_table(
        "credit_note_items", _pk(), _org(),
        _fk("credit_note_id", "credit_notes", ondelete="CASCADE"),
        _fk("invoice_item_id", "invoice_items"),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("restocked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        _money("taxable"), _money("tax"), _money("amount"),
        sa.CheckConstraint("quantity > 0 AND amount > 0", name="ck_cnitem_amounts"),
    )
    op.create_index("ix_cnitem_org_item", "credit_note_items",
                    ["organization_id", "invoice_item_id"])

    # ledger: one credit_note entry per credit note
    op.add_column("ledger_entries", _fk("credit_note_id", "credit_notes", nullable=True,
                                        ondelete="SET NULL"))
    op.drop_constraint("ck_ledger_type", "ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_ledger_type", "ledger_entries",
        "entry_type IN ('charge','payment','refund','adjustment','credit_note')")
    op.create_index("uq_ledger_credit_note_once", "ledger_entries", ["credit_note_id"],
                    unique=True,
                    postgresql_where=sa.text(
                        "credit_note_id IS NOT NULL AND entry_type = 'credit_note'"))

    # issued invoices stay frozen; NULL-safe now that patient_id can be NULL
    op.execute("""
        CREATE OR REPLACE FUNCTION forbid_issued_invoice_change() RETURNS trigger AS $$
        BEGIN
            IF OLD.status <> 'draft' AND (
                NEW.invoice_number <> OLD.invoice_number
                OR NEW.subtotal <> OLD.subtotal
                OR NEW.discount <> OLD.discount
                OR NEW.tax_total <> OLD.tax_total
                OR NEW.total <> OLD.total
                OR NEW.branch_id <> OLD.branch_id
                OR NEW.patient_id IS DISTINCT FROM OLD.patient_id
                OR NEW.invoice_kind <> OLD.invoice_kind
                OR NEW.customer_name <> OLD.customer_name
                OR NEW.dispense_id IS DISTINCT FROM OLD.dispense_id
                OR NEW.prices_include_tax <> OLD.prices_include_tax
                OR NEW.credited_total < OLD.credited_total
            ) THEN
                RAISE EXCEPTION 'invoice % is issued; financials are frozen',
                    OLD.id;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    # --- RLS, grants, immutability ---------------------------------------------------
    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"""CREATE POLICY {table}_tenant ON {table}
            USING (organization_id = {GUC_ORG}) WITH CHECK (organization_id = {GUC_ORG});""")
        op.execute(f"REVOKE DELETE ON {table} FROM hms_app;")
    op.execute("""
        CREATE OR REPLACE FUNCTION forbid_pharmacy_document_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is immutable (blocked %)', TG_TABLE_NAME, TG_OP
              USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$ LANGUAGE plpgsql;
    """)
    for table in IMMUTABLE:
        op.execute(f"REVOKE UPDATE ON {table} FROM hms_app;")
        op.execute(f"""CREATE TRIGGER trg_{table}_immutable BEFORE UPDATE OR DELETE
            ON {table} FOR EACH ROW EXECUTE FUNCTION forbid_pharmacy_document_mutation();""")

    # --- permissions ------------------------------------------------------------------
    op.bulk_insert(sa.table("permissions", sa.column("key", sa.String),
                            sa.column("description", sa.Text)),
                   [{"key": k, "description": d} for k, d in PERMS])
    conn = op.get_bind()
    role_ids = {key: str(rid) for rid, key in
                conn.execute(sa.text("SELECT id, key FROM roles")).fetchall()}
    op.bulk_insert(
        sa.table("role_permissions", sa.column("role_id", sa.String),
                 sa.column("permission_key", sa.String)),
        [{"role_id": role_ids[r], "permission_key": p}
         for r, perms in ROLE_GRANTS.items() if r in role_ids for p in perms],
    )


def downgrade() -> None:
    conn = op.get_bind()
    if conn.execute(sa.text(
            "SELECT 1 FROM invoices WHERE patient_id IS NULL LIMIT 1")).first():
        raise RuntimeError("walk-in pharmacy invoices exist; cannot restore NOT NULL patient_id")
    keys = [p for p, _ in PERMS]
    for stmt in ("DELETE FROM role_permissions WHERE permission_key IN :keys",
                 "DELETE FROM permissions WHERE key IN :keys"):
        conn.execute(sa.text(stmt).bindparams(sa.bindparam("keys", expanding=True)),
                     {"keys": keys})
    op.execute("""
        CREATE OR REPLACE FUNCTION forbid_issued_invoice_change() RETURNS trigger AS $$
        BEGIN
            IF OLD.status <> 'draft' AND (
                NEW.invoice_number <> OLD.invoice_number
                OR NEW.subtotal <> OLD.subtotal
                OR NEW.discount <> OLD.discount
                OR NEW.tax_total <> OLD.tax_total
                OR NEW.total <> OLD.total
                OR NEW.branch_id <> OLD.branch_id
                OR NEW.patient_id <> OLD.patient_id
            ) THEN
                RAISE EXCEPTION 'invoice % is issued; financials are frozen',
                    OLD.id;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.drop_index("uq_ledger_credit_note_once", table_name="ledger_entries")
    op.drop_constraint("ck_ledger_type", "ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_ledger_type", "ledger_entries",
        "entry_type IN ('charge','payment','refund','adjustment')")
    op.drop_column("ledger_entries", "credit_note_id")
    for table in IMMUTABLE:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table};")
    op.drop_table("credit_note_items")
    op.drop_table("credit_notes")
    op.drop_constraint("ck_dispense_has_subject", "dispenses", type_="check")
    op.create_check_constraint("ck_dispense_has_subject", "dispenses",
                               "prescription_id IS NOT NULL OR patient_id IS NOT NULL")
    op.drop_column("dispenses", "customer_name")
    for col in ("line_tax", "mrp", "hsn_code", "dispense_item_id", "batch_id", "drug_id"):
        op.drop_column("invoice_items", col)
    op.drop_index("ix_inv_org_kind_issued", table_name="invoices")
    op.drop_index("uq_inv_dispense", table_name="invoices")
    for ck in ("ck_inv_credited_bound", "ck_inv_subject", "ck_inv_kind"):
        op.drop_constraint(ck, "invoices", type_="check")
    op.alter_column("invoices", "patient_id", nullable=False)
    for col in ("credited_total", "prices_include_tax", "dispense_id", "customer_name",
                "invoice_kind"):
        op.drop_column("invoices", col)
    op.drop_constraint("ck_batch_mrp_cap", "stock_batches", type_="check")
    op.drop_constraint("ck_batch_prices", "stock_batches", type_="check")
    for col in ("purchase_gst_rate", "supplier_id", "barcode", "selling_price", "mrp"):
        op.drop_column("stock_batches", col)
    op.drop_table("goods_receipt_items")
    op.drop_table("goods_receipts")
    op.drop_table("purchase_order_items")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")
    op.drop_index("ix_phprod_org_barcode", table_name="pharmacy_products")
    op.drop_table("pharmacy_products")
    op.drop_table("pharmacy_settings")
    op.execute("DROP FUNCTION IF EXISTS forbid_pharmacy_document_mutation()")
