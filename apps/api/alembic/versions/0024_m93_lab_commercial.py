"""M9.3 laboratory commercial.

- ``lab_prices``: the organization's own price for each catalogue test (no
  built-in prices; a test without a price cannot be billed).
- ``lab_panels``: owner-defined packages (a set of tests at one price).
- ``lab_reference_ranges``: per-organization ranges by sex and age, with
  critical limits; results are flagged against them when imported.
- ``lab_critical_acks``: who was told about a critical result, when (immutable).
- ``lab_order_invoices``: one lab invoice per order (immutable link).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

GUC_ORG = "nullif(current_setting('app.current_org_id', true), '')::uuid"
GST_SQL = "gst_rate IN (0, 5, 12, 18, 28)"
PERMS = [
    ("lab.price", "Manage lab prices, panels and reference ranges"),
    ("lab.bill", "Create the invoice for a lab order"),
    ("lab.critical_ack", "Acknowledge critical lab results"),
    ("lab.reports", "View lab analytics"),
]
ROLE_GRANTS = {
    "owner": [p for p, _ in PERMS],
    "admin": [p for p, _ in PERMS],
    "billing": ["lab.bill", "lab.reports"],
    "receptionist": ["lab.bill"],
    "doctor": ["lab.critical_ack"],
    "nurse": ["lab.critical_ack"],
    "lab_technician": ["lab.critical_ack", "lab.reports"],
    "auditor": ["lab.reports"],
}
NEW_TABLES = ("lab_prices", "lab_panels", "lab_reference_ranges", "lab_critical_acks",
              "lab_order_invoices")


def _pk():
    return sa.Column("id", UUID(as_uuid=True), primary_key=True,
                     server_default=sa.text("gen_random_uuid()"))


def _org():
    return sa.Column("organization_id", UUID(as_uuid=True),
                     sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)


def _fk(name, table, *, nullable=False, ondelete="RESTRICT"):
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey(f"{table}.id", ondelete=ondelete),
                     nullable=nullable)


def _ts(name="created_at"):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False,
                     server_default=sa.text("now()"))


def _user(name):
    return _fk(name, "users", nullable=True, ondelete="SET NULL")


def upgrade() -> None:
    op.create_table(
        "lab_prices", _pk(), _org(), _fk("test_id", "lab_test_catalog"),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("sac_code", sa.String(8), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        _user("updated_by"), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "test_id", name="uq_lab_price_test"),
        sa.CheckConstraint("price >= 0", name="ck_lab_price_nonneg"),
        sa.CheckConstraint(GST_SQL, name="ck_lab_price_gst"),
    )
    op.create_table(
        "lab_panels", _pk(), _org(),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("test_ids", ARRAY(UUID(as_uuid=True)), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "code", name="uq_lab_panel_code"),
        sa.CheckConstraint("price >= 0", name="ck_lab_panel_price"),
        sa.CheckConstraint(GST_SQL, name="ck_lab_panel_gst"),
        sa.CheckConstraint("cardinality(test_ids) >= 2", name="ck_lab_panel_tests"),
    )
    op.create_table(
        "lab_reference_ranges", _pk(), _org(), _fk("test_id", "lab_test_catalog"),
        sa.Column("sex", sa.String(10), nullable=False, server_default="any"),
        sa.Column("age_min_years", sa.Integer, nullable=False, server_default="0"),
        sa.Column("age_max_years", sa.Integer, nullable=False, server_default="150"),
        sa.Column("low", sa.Numeric(14, 4), nullable=True),
        sa.Column("high", sa.Numeric(14, 4), nullable=True),
        sa.Column("critical_low", sa.Numeric(14, 4), nullable=True),
        sa.Column("critical_high", sa.Numeric(14, 4), nullable=True),
        sa.Column("ref_text", sa.String(120), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        _user("updated_by"), _ts(), _ts("updated_at"),
        sa.CheckConstraint("sex IN ('any','male','female')", name="ck_lab_range_sex"),
        sa.CheckConstraint("age_min_years >= 0 AND age_max_years >= age_min_years",
                           name="ck_lab_range_age"),
        sa.CheckConstraint("low IS NULL OR high IS NULL OR low <= high", name="ck_lab_range_lh"),
        sa.CheckConstraint("critical_low IS NULL OR low IS NULL OR critical_low <= low",
                           name="ck_lab_range_clow"),
        sa.CheckConstraint("critical_high IS NULL OR high IS NULL OR critical_high >= high",
                           name="ck_lab_range_chigh"),
    )
    op.create_index("ix_lab_range_test", "lab_reference_ranges", ["organization_id", "test_id"])
    op.create_table(
        "lab_critical_acks", _pk(), _org(), _fk("result_id", "lab_results"),
        sa.Column("communicated_to", sa.String(160), nullable=False),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
        _user("acknowledged_by"), _ts("acknowledged_at"),
        sa.UniqueConstraint("result_id", name="uq_lab_critical_ack_result"),
    )
    op.create_table(
        "lab_order_invoices", _pk(), _org(), _fk("order_id", "lab_orders"),
        _fk("invoice_id", "invoices"), _ts(),
        sa.UniqueConstraint("order_id", name="uq_lab_order_invoice_order"),
        sa.UniqueConstraint("invoice_id", name="uq_lab_order_invoice_invoice"),
    )

    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"""CREATE POLICY {table}_tenant ON {table}
            USING (organization_id = {GUC_ORG}) WITH CHECK (organization_id = {GUC_ORG});""")
        op.execute(f"REVOKE DELETE ON {table} FROM hms_app;")
    op.execute("""
        CREATE OR REPLACE FUNCTION forbid_lab_record_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is immutable (blocked %)', TG_TABLE_NAME, TG_OP
              USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$ LANGUAGE plpgsql;
    """)
    for table in ("lab_critical_acks", "lab_order_invoices"):
        op.execute(f"REVOKE UPDATE ON {table} FROM hms_app;")
        op.execute(f"""CREATE TRIGGER trg_{table}_immutable BEFORE UPDATE OR DELETE
            ON {table} FOR EACH ROW EXECUTE FUNCTION forbid_lab_record_mutation();""")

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
    keys = [p for p, _ in PERMS]
    for stmt in ("DELETE FROM role_permissions WHERE permission_key IN :keys",
                 "DELETE FROM permissions WHERE key IN :keys"):
        conn.execute(sa.text(stmt).bindparams(sa.bindparam("keys", expanding=True)),
                     {"keys": keys})
    for table in reversed(NEW_TABLES):
        op.drop_table(table)
    op.execute("DROP FUNCTION IF EXISTS forbid_lab_record_mutation()")
