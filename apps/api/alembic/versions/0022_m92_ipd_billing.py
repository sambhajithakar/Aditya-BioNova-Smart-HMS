"""M9.2: IPD (inpatient) billing.

Every price and charging rule here is the hospital owner's own data; none is
built in.

* ``ipd_billing_settings``: the bed-day rule (calendar day or 24-hour blocks,
  grace hours, whether the discharge day counts) and the discount limit.
  Until it is saved, bed charges are NOT computed and settlement is refused.
* ``ipd_tariff_items``: the tariff master. Category room, doctor_visit,
  service, procedure, nursing, lab, consumable or other; a unit; a pre-tax
  rate; GST and SAC. A lab tariff can name the lab test it prices.
* ``wards.room_tariff_id``: a ward's room category (its daily bed charge).
* ``ipd_packages`` and ``ipd_admission_packages``: package price, frozen on
  the stay, plus the charge categories the package covers.
* ``ipd_charges``: posted charges (manual, lab, pharmacy). Never deleted,
  only voided with a reason. A lab order item or dispense item is posted at
  most once.
* ``ipd_deposits``: advances and their refunds (immutable receipts).
* ``ipd_discounts``: discount requests; approval needs ``ipd.discount_approve``.
* ``invoices.admission_id``: the final IPD invoice, at most one per stay;
  ``invoice_items.ipd_category`` keeps each line's category for reports.

Revision ID: 0022
Revises: 0021
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

GUC_ORG = "nullif(current_setting('app.current_org_id', true), '')::uuid"
CATEGORIES = ("room", "doctor_visit", "service", "procedure", "nursing", "lab",
              "pharmacy", "consumable", "other")
CAT_SQL = ",".join(f"'{c}'" for c in CATEGORIES)
GST_SQL = "gst_rate IN (0, 5, 12, 18, 28)"

PERMS = [
    ("ipd.billing", "View the running bill, take advances, settle IPD stays"),
    ("ipd.charge", "Post and void charges on an inpatient stay"),
    ("ipd.tariff", "Manage the IPD tariff, room categories, packages and billing rules"),
    ("ipd.discount_approve", "Approve or reject IPD discounts"),
    ("ipd.reports", "View IPD revenue and outstanding reports"),
]
ROLE_GRANTS = {
    "owner": [p for p, _ in PERMS],
    "admin": [p for p, _ in PERMS],
    "billing": ["ipd.billing", "ipd.charge", "ipd.reports"],
    "receptionist": ["ipd.billing"],
    "doctor": ["ipd.charge"],
    "nurse": ["ipd.charge"],
    "auditor": ["ipd.reports"],
}
NEW_TABLES = ("ipd_billing_settings", "ipd_tariff_items", "ipd_packages",
              "ipd_admission_packages", "ipd_charges", "ipd_deposits", "ipd_discounts")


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


def _money(name: str) -> sa.Column:
    return sa.Column(name, sa.Numeric(12, 2), nullable=False, server_default="0")


def _ts(name: str = "created_at") -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False,
                     server_default=sa.text("now()"))


def _txt(name: str, length: int, default: str = "") -> sa.Column:
    return sa.Column(name, sa.String(length), nullable=False, server_default=default)


def upgrade() -> None:
    op.create_table(
        "ipd_billing_settings", _pk(), _org(),
        _txt("bed_day_rule", 20, "calendar_day"),
        sa.Column("grace_hours", sa.Integer, nullable=False, server_default="0"),
        sa.Column("count_discharge_day", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("max_discount_pct", sa.Numeric(5, 2), nullable=False, server_default="0"),
        _user("updated_by"), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", name="uq_ipd_settings_org"),
        sa.CheckConstraint("bed_day_rule IN ('calendar_day','per_24h')", name="ck_ipd_bed_rule"),
        sa.CheckConstraint("grace_hours BETWEEN 0 AND 23", name="ck_ipd_grace"),
        sa.CheckConstraint("max_discount_pct BETWEEN 0 AND 100", name="ck_ipd_max_discount"),
    )
    op.create_table(
        "ipd_tariff_items", _pk(), _org(),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        _txt("unit", 10, "each"),
        _money("rate"),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        _txt("sac_code", 8),
        _fk("lab_test_id", "lab_test_catalog", nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "code", name="uq_ipd_tariff_code"),
        sa.CheckConstraint(f"category IN ({CAT_SQL})", name="ck_ipd_tariff_category"),
        sa.CheckConstraint("unit IN ('day','visit','each','hour')", name="ck_ipd_tariff_unit"),
        sa.CheckConstraint("rate >= 0", name="ck_ipd_tariff_rate"),
        sa.CheckConstraint(GST_SQL, name="ck_ipd_tariff_gst"),
        sa.CheckConstraint("lab_test_id IS NULL OR category = 'lab'", name="ck_ipd_tariff_lab"),
    )
    op.create_index("uq_ipd_tariff_lab_test", "ipd_tariff_items",
                    ["organization_id", "lab_test_id"], unique=True,
                    postgresql_where=sa.text("lab_test_id IS NOT NULL"))
    op.add_column("wards", _fk("room_tariff_id", "ipd_tariff_items", nullable=True))

    op.create_table(
        "ipd_packages", _pk(), _org(),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        _money("price"),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("covered_categories", ARRAY(sa.String(20)), nullable=False,
                  server_default="{}"),
        _txt("notes", 500),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "code", name="uq_ipd_package_code"),
        sa.CheckConstraint("price > 0", name="ck_ipd_package_price"),
        sa.CheckConstraint(GST_SQL, name="ck_ipd_package_gst"),
        sa.CheckConstraint(f"covered_categories <@ ARRAY[{CAT_SQL}]::varchar[]",
                           name="ck_ipd_package_cats"),
    )
    op.create_table(
        "ipd_admission_packages", _pk(), _org(),
        _fk("admission_id", "admissions"), _fk("package_id", "ipd_packages"),
        sa.Column("name", sa.String(160), nullable=False),
        _money("price"),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("covered_categories", ARRAY(sa.String(20)), nullable=False,
                  server_default="{}"),
        _txt("status", 10, "active"), _txt("void_reason", 300),
        _user("created_by"), _ts(), _user("voided_by"),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active','void')", name="ck_ipd_adm_pkg_status"),
        sa.CheckConstraint("price > 0", name="ck_ipd_adm_pkg_price"),
    )
    op.create_index("uq_ipd_adm_pkg_active", "ipd_admission_packages", ["admission_id"],
                    unique=True, postgresql_where=sa.text("status = 'active'"))

    op.create_table(
        "ipd_charges", _pk(), _org(),
        _fk("admission_id", "admissions"),
        _fk("tariff_item_id", "ipd_tariff_items", nullable=True),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        _money("unit_rate"),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        _money("amount"),  # pre-tax
        _money("tax"),
        sa.Column("service_date", sa.Date, nullable=False),
        _txt("source", 12, "manual"),
        sa.Column("source_ref", UUID(as_uuid=True), nullable=True),
        _txt("status", 10, "active"), _txt("void_reason", 300),
        _user("created_by"), _ts(), _user("voided_by"),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"category IN ({CAT_SQL})", name="ck_ipd_charge_category"),
        sa.CheckConstraint("quantity > 0", name="ck_ipd_charge_qty"),
        sa.CheckConstraint("unit_rate >= 0 AND amount >= 0 AND tax >= 0",
                           name="ck_ipd_charge_money"),
        sa.CheckConstraint(GST_SQL, name="ck_ipd_charge_gst"),
        sa.CheckConstraint("source IN ('manual','lab','pharmacy')", name="ck_ipd_charge_source"),
        sa.CheckConstraint("(source = 'manual') = (source_ref IS NULL)",
                           name="ck_ipd_charge_ref"),
        sa.CheckConstraint("status IN ('active','void')", name="ck_ipd_charge_status"),
        sa.CheckConstraint("(status = 'void') = (voided_at IS NOT NULL)",
                           name="ck_ipd_charge_void"),
    )
    op.create_index("ix_ipd_charges_admission", "ipd_charges", ["organization_id", "admission_id"])
    op.create_index("uq_ipd_charge_source_once", "ipd_charges", ["source", "source_ref"],
                    unique=True,
                    postgresql_where=sa.text("source_ref IS NOT NULL AND status = 'active'"))

    op.create_table(
        "ipd_deposits", _pk(), _org(),
        _fk("admission_id", "admissions"),
        sa.Column("receipt_number", sa.String(20), nullable=False),
        _txt("kind", 10, "deposit"),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        _txt("reference", 80),
        _user("created_by"), _ts(),
        sa.UniqueConstraint("organization_id", "receipt_number", name="uq_ipd_deposit_receipt"),
        sa.CheckConstraint("kind IN ('deposit','refund')", name="ck_ipd_deposit_kind"),
        sa.CheckConstraint("amount > 0", name="ck_ipd_deposit_amount"),
        sa.CheckConstraint("method IN ('cash','upi','card')", name="ck_ipd_deposit_method"),
    )
    op.create_index("ix_ipd_deposits_admission", "ipd_deposits",
                    ["organization_id", "admission_id"])

    op.create_table(
        "ipd_discounts", _pk(), _org(),
        _fk("admission_id", "admissions"),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        _txt("status", 10, "pending"), _txt("decision_note", 300),
        _user("requested_by"), _ts(), _user("decided_by"),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="ck_ipd_discount_amount"),
        sa.CheckConstraint("status IN ('pending','approved','rejected')",
                           name="ck_ipd_discount_status"),
        sa.CheckConstraint("(status = 'pending') = (decided_at IS NULL)",
                           name="ck_ipd_discount_decided"),
    )

    op.add_column("invoice_items", _txt("ipd_category", 20))
    op.add_column("invoices", _fk("admission_id", "admissions", nullable=True))
    op.create_index("uq_inv_admission", "invoices", ["admission_id"], unique=True,
                    postgresql_where=sa.text("admission_id IS NOT NULL"))
    op.create_check_constraint(
        "ck_inv_admission_kind", "invoices",
        "admission_id IS NULL OR invoice_kind = 'ipd'")

    # --- RLS, grants, guarded updates ---------------------------------------------------
    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"""CREATE POLICY {table}_tenant ON {table}
            USING (organization_id = {GUC_ORG}) WITH CHECK (organization_id = {GUC_ORG});""")
        op.execute(f"REVOKE DELETE ON {table} FROM hms_app;")
    # deposits are receipts: immutable
    op.execute("REVOKE UPDATE ON ipd_deposits FROM hms_app;")
    op.execute("""
        CREATE OR REPLACE FUNCTION forbid_ipd_receipt_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is immutable (blocked %)', TG_TABLE_NAME, TG_OP
              USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""CREATE TRIGGER trg_ipd_deposits_immutable BEFORE UPDATE OR DELETE
        ON ipd_deposits FOR EACH ROW EXECUTE FUNCTION forbid_ipd_receipt_mutation();""")
    # charges and stay packages: the ONLY change is active -> void
    op.execute("""
        CREATE OR REPLACE FUNCTION ipd_void_only() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION '% rows are never deleted', TG_TABLE_NAME
                  USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            IF OLD.status <> 'active' OR NEW.status <> 'void'
               OR length(trim(NEW.void_reason)) < 3
               OR (to_jsonb(NEW) - ARRAY['status','void_reason','voided_by','voided_at'])
                  IS DISTINCT FROM
                  (to_jsonb(OLD) - ARRAY['status','void_reason','voided_by','voided_at'])
            THEN
                RAISE EXCEPTION '% may only be voided (with a reason)', TG_TABLE_NAME
                  USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    for table in ("ipd_charges", "ipd_admission_packages"):
        op.execute(f"""CREATE TRIGGER trg_{table}_void_only BEFORE UPDATE OR DELETE
            ON {table} FOR EACH ROW EXECUTE FUNCTION ipd_void_only();""")
    # discounts: decided once (pending -> approved | rejected), nothing else changes
    op.execute("""
        CREATE OR REPLACE FUNCTION ipd_discount_decide_once() RETURNS trigger AS $$
        BEGIN
            IF OLD.status <> 'pending' OR NEW.status = 'pending'
               OR NEW.amount <> OLD.amount OR NEW.reason <> OLD.reason
               OR NEW.admission_id <> OLD.admission_id
               OR NEW.requested_by IS DISTINCT FROM OLD.requested_by THEN
                RAISE EXCEPTION 'an IPD discount is decided once and never edited'
                  USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""CREATE TRIGGER trg_ipd_discounts_decide_once BEFORE UPDATE
        ON ipd_discounts FOR EACH ROW EXECUTE FUNCTION ipd_discount_decide_once();""")

    # the final invoice of a stay is frozen like any issued invoice; admission_id too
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
                OR NEW.admission_id IS DISTINCT FROM OLD.admission_id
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
            "SELECT 1 FROM invoices WHERE admission_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("IPD invoices exist; refusing to drop their admission link")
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
    op.drop_constraint("ck_inv_admission_kind", "invoices", type_="check")
    op.drop_index("uq_inv_admission", table_name="invoices")
    op.drop_column("invoices", "admission_id")
    op.drop_column("invoice_items", "ipd_category")
    for table in ("ipd_discounts", "ipd_deposits", "ipd_charges", "ipd_admission_packages",
                  "ipd_packages"):
        op.drop_table(table)
    op.drop_column("wards", "room_tariff_id")
    op.drop_index("uq_ipd_tariff_lab_test", table_name="ipd_tariff_items")
    op.drop_table("ipd_tariff_items")
    op.drop_table("ipd_billing_settings")
    for fn in ("ipd_discount_decide_once", "ipd_void_only", "forbid_ipd_receipt_mutation"):
        op.execute(f"DROP FUNCTION IF EXISTS {fn}();")
