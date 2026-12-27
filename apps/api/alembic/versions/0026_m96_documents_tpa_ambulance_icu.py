"""M9.6 clinical documents, insurance / TPA claims, ambulance trips, ICU flowsheet.

- ``clinical_documents``: discharge summary, sick-leave and fitness certificates,
  referral letter. Draft (editable by its author's team) → signed by a doctor
  (then frozen) → void with a reason. Numbered DOC-000001 per organization.
- ``tpa_payers`` / ``insurance_policies`` / ``insurance_claims`` / ``claim_events``:
  manual tracking of pre-authorisation and claims. No insurer or TPA portal is
  connected; staff record what the payer decided. Claim events are append-only.
- ``ambulances`` / ``ambulance_trips``: fleet and trip log
  (requested → dispatched → arrived → completed, or cancelled with a reason).
- ``icu_observations``: hourly flowsheet rows (vitals, ventilator, infusions,
  GCS); immutable once written — a wrong row is struck through with a reason.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

GUC_ORG = "nullif(current_setting('app.current_org_id', true), '')::uuid"
BRANCH_COND = (
    "(coalesce(current_setting('app.current_branch_id', true), '') = '' "
    "OR branch_id IS NULL "
    "OR branch_id = nullif(current_setting('app.current_branch_id', true), '')::uuid)"
)
PERMS = [
    ("document.read", "Read clinical documents (summaries, certificates, referrals)"),
    ("document.write", "Draft clinical documents"),
    ("document.sign", "Sign or void clinical documents"),
    ("tpa.read", "View insurance policies and claims"),
    ("tpa.manage", "Record insurance payers, policies, pre-authorisations and claims"),
    ("ambulance.read", "View the ambulance fleet and trips"),
    ("ambulance.manage", "Manage ambulances and record trips"),
    ("icu.chart", "Write ICU flowsheet observations"),
]
ROLE_GRANTS = {
    "owner": [p for p, _ in PERMS],
    "admin": [p for p, _ in PERMS],
    "doctor": ["document.read", "document.write", "document.sign", "tpa.read",
               "ambulance.read", "icu.chart"],
    "nurse": ["document.read", "document.write", "ambulance.read", "ambulance.manage",
              "icu.chart"],
    "receptionist": ["tpa.read", "tpa.manage", "ambulance.read", "ambulance.manage"],
    "billing": ["tpa.read", "tpa.manage"],
    "auditor": ["tpa.read"],
}
TABLES = ("clinical_documents", "tpa_payers", "insurance_policies", "insurance_claims",
          "claim_events", "ambulances", "ambulance_trips", "icu_observations")
BRANCHED = ("ambulances", "ambulance_trips")


def _pk():
    return sa.Column("id", UUID(as_uuid=True), primary_key=True,
                     server_default=sa.text("gen_random_uuid()"))


def _org():
    return sa.Column("organization_id", UUID(as_uuid=True),
                     sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)


def _fk(name, table, nullable=False, ondelete="RESTRICT"):
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey(f"{table}.id", ondelete=ondelete),
                     nullable=nullable)


def _user(name):
    return _fk(name, "users", nullable=True, ondelete="SET NULL")


def _ts(name="created_at", nullable=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable,
                     server_default=None if nullable else sa.text("now()"))


def _s(name, n, default=""):
    return sa.Column(name, sa.String(n), nullable=False, server_default=default)


def _money(name):
    return sa.Column(name, sa.Numeric(12, 2), nullable=True)


def upgrade() -> None:
    op.create_table(
        "clinical_documents", _pk(), _org(), _fk("patient_id", "patients"),
        _fk("admission_id", "admissions", nullable=True),
        sa.Column("doc_number", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("content", JSONB, nullable=False, server_default="{}"),
        _s("status", 10, "draft"), _user("created_by"), _user("updated_by"),
        _user("signed_by"), _ts("signed_at", nullable=True), _s("signer_name", 200),
        _s("signer_registration", 60), _s("void_reason", 300), _user("voided_by"),
        _ts("voided_at", nullable=True), _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "doc_number", name="uq_clinical_doc_number"),
        sa.CheckConstraint("kind IN ('discharge_summary','sick_leave_certificate',"
                           "'fitness_certificate','referral_letter')", name="ck_doc_kind"),
        sa.CheckConstraint("status IN ('draft','signed','void')", name="ck_doc_status"),
        sa.CheckConstraint("status = 'draft' OR signed_at IS NOT NULL OR "
                           "(status = 'void' AND signed_at IS NULL)", name="ck_doc_signed"),
    )
    op.create_index("ix_clinical_docs_patient", "clinical_documents",
                    ["organization_id", "patient_id", "created_at"])
    # a signed document is frozen: the only change is signed -> void with a reason
    op.execute("""
        CREATE OR REPLACE FUNCTION clinical_document_guard() RETURNS trigger AS $$
        BEGIN
            IF OLD.status = 'void' THEN
                RAISE EXCEPTION 'document % is void', OLD.doc_number;
            END IF;
            IF OLD.status = 'signed' AND (NEW.status <> 'void'
               OR length(trim(NEW.void_reason)) < 3
               OR (to_jsonb(NEW) - ARRAY['status','void_reason','voided_by','voided_at',
                                         'updated_at'])
                  IS DISTINCT FROM
                  (to_jsonb(OLD) - ARRAY['status','void_reason','voided_by','voided_at',
                                         'updated_at'])) THEN
                RAISE EXCEPTION 'signed document % can only be voided (with a reason)',
                    OLD.doc_number;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""CREATE TRIGGER trg_clinical_document_guard BEFORE UPDATE ON clinical_documents
        FOR EACH ROW EXECUTE FUNCTION clinical_document_guard();""")

    op.create_table(
        "tpa_payers", _pk(), _org(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        _s("contact", 300),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"), _ts(),
        sa.UniqueConstraint("organization_id", "name", name="uq_tpa_payer_name"),
        sa.CheckConstraint("kind IN ('insurer','tpa','government_scheme','corporate')",
                           name="ck_tpa_payer_kind"),
    )
    op.create_table(
        "insurance_policies", _pk(), _org(), _fk("patient_id", "patients"),
        _fk("payer_id", "tpa_payers"),
        sa.Column("policy_number", sa.String(60), nullable=False),
        _s("member_id", 60), _s("holder_name", 200),
        sa.Column("valid_from", sa.Date, nullable=True),
        sa.Column("valid_to", sa.Date, nullable=True),
        _money("sum_insured"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        _user("created_by"), _ts(),
        sa.UniqueConstraint("organization_id", "payer_id", "policy_number", "patient_id",
                            name="uq_insurance_policy"),
        sa.CheckConstraint("valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from",
                           name="ck_policy_dates"),
    )
    op.create_table(
        "insurance_claims", _pk(), _org(), _fk("admission_id", "admissions"),
        _fk("policy_id", "insurance_policies"),
        sa.Column("claim_number", sa.String(20), nullable=False),
        _s("payer_reference", 60), _s("status", 30, "draft"),
        _money("estimated_amount"), _money("preauth_approved_amount"),
        _money("claimed_amount"), _money("settled_amount"), _money("deduction_amount"),
        _s("diagnosis", 500), _s("procedure", 500),
        _user("created_by"), _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "claim_number", name="uq_claim_number"),
        sa.CheckConstraint("status IN ('draft','preauth_requested','preauth_approved',"
                           "'preauth_rejected','query','claim_submitted','settled',"
                           "'claim_rejected','cancelled')", name="ck_claim_status"),
    )
    op.create_table(
        "claim_events", _pk(), _org(), _fk("claim_id", "insurance_claims"),
        sa.Column("from_status", sa.String(30), nullable=False),
        sa.Column("to_status", sa.String(30), nullable=False),
        _money("amount"), _s("note", 1000), _user("created_by"), _ts(),
    )

    op.create_table(
        "ambulances", _pk(), _org(), _fk("branch_id", "branches"),
        sa.Column("vehicle_number", sa.String(20), nullable=False),
        _s("label", 120), _s("vehicle_type", 10, "bls"), _s("status", 20, "available"),
        _s("driver_name", 120), _s("driver_phone", 20), _ts(),
        sa.UniqueConstraint("organization_id", "vehicle_number", name="uq_ambulance_vehicle"),
        sa.CheckConstraint("vehicle_type IN ('bls','als','transport')",
                           name="ck_ambulance_type"),
        sa.CheckConstraint("status IN ('available','on_trip','maintenance','retired')",
                           name="ck_ambulance_status"),
    )
    op.create_table(
        "ambulance_trips", _pk(), _org(), _fk("branch_id", "branches"),
        _fk("ambulance_id", "ambulances", nullable=True),
        _fk("patient_id", "patients", nullable=True),
        _fk("er_visit_id", "er_visits", nullable=True),
        sa.Column("trip_number", sa.String(20), nullable=False),
        _s("trip_type", 20, "pickup"), _s("caller_name", 120), _s("caller_phone", 20),
        sa.Column("pickup_location", sa.String(300), nullable=False),
        _s("destination", 300), _s("patient_description", 300),
        _s("status", 20, "requested"), _ts("requested_at"),
        _ts("dispatched_at", nullable=True), _ts("arrived_at", nullable=True),
        _ts("completed_at", nullable=True), _s("cancel_reason", 300),
        sa.Column("odometer_start", sa.Integer, nullable=True),
        sa.Column("odometer_end", sa.Integer, nullable=True),
        _s("notes", 1000), _user("created_by"), _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "trip_number", name="uq_ambulance_trip_number"),
        sa.CheckConstraint("trip_type IN ('pickup','transfer_out','transfer_in','drop')",
                           name="ck_trip_type"),
        sa.CheckConstraint("status IN ('requested','dispatched','arrived','completed',"
                           "'cancelled')", name="ck_trip_status"),
        sa.CheckConstraint("odometer_end IS NULL OR odometer_start IS NULL OR "
                           "odometer_end >= odometer_start", name="ck_trip_odometer"),
    )

    op.create_table(
        "icu_observations", _pk(), _org(), _fk("admission_id", "admissions"),
        _ts("observed_at"),
        sa.Column("vitals", JSONB, nullable=False, server_default="{}"),
        sa.Column("ventilator", JSONB, nullable=False, server_default="{}"),
        sa.Column("infusions", JSONB, nullable=False, server_default="[]"),
        _s("note", 1000), _user("recorded_by"),
        _s("status", 10, "active"), _s("void_reason", 300), _user("voided_by"),
        _ts("voided_at", nullable=True), _ts(),
        sa.CheckConstraint("status IN ('active','void')", name="ck_icu_obs_status"),
    )
    op.create_index("ix_icu_obs_admission", "icu_observations", ["admission_id", "observed_at"])
    op.execute("""CREATE TRIGGER trg_icu_observations_void_only BEFORE UPDATE OR DELETE
        ON icu_observations FOR EACH ROW EXECUTE FUNCTION ipd_void_only();""")

    for t in TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"""CREATE POLICY {t}_tenant ON {t}
            USING (organization_id = {GUC_ORG}) WITH CHECK (organization_id = {GUC_ORG});""")
        op.execute(f"REVOKE DELETE ON {t} FROM hms_app;")
    for t in BRANCHED:
        op.execute(f"CREATE POLICY {t}_branch_scope ON {t} AS RESTRICTIVE FOR ALL "
                   f"USING {BRANCH_COND} WITH CHECK {BRANCH_COND}")
    op.execute("REVOKE UPDATE ON claim_events FROM hms_app;")
    op.execute("""CREATE TRIGGER trg_claim_events_immutable BEFORE UPDATE OR DELETE
        ON claim_events FOR EACH ROW EXECUTE FUNCTION forbid_clinical_record_mutation();""")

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
    for t in reversed(TABLES):
        op.drop_table(t)
    op.execute("DROP FUNCTION IF EXISTS clinical_document_guard()")
