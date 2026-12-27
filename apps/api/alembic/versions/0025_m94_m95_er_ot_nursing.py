"""M9.4 emergency and operation theatre; M9.5 nursing (MAR, intake/output, care plans).

- ``er_visits``: emergency arrivals (identified or not), triage level 1–5,
  vitals at triage, medico-legal case (MLC) details, disposition. Once marked
  MLC a visit stays MLC; a disposed visit is closed. ``er_events`` is the
  append-only timeline.
- ``ot_rooms`` / ``ot_bookings``: theatre schedule (no double booking of a room,
  enforced by the API under a room lock); ``ot_checklists``: WHO surgical
  safety checklist phases (sign in, time out, sign out), immutable;
  ``ot_notes``: operative / anaesthesia / post-op notes, immutable.
- ``mar_orders`` (prescribed by a doctor; only stopped afterwards) and
  ``mar_administrations`` (immutable record of given / held / refused / missed).
- ``io_entries``: intake and output in ml; corrected only by void with reason.
- ``care_plans``: nursing problems, goals, interventions and evaluation.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

GUC_ORG = "nullif(current_setting('app.current_org_id', true), '')::uuid"
BRANCH_COND = (
    "(coalesce(current_setting('app.current_branch_id', true), '') = '' "
    "OR branch_id IS NULL "
    "OR branch_id = nullif(current_setting('app.current_branch_id', true), '')::uuid)"
)
PERMS = [
    ("er.read", "View the emergency board and visits"),
    ("er.register", "Register emergency arrivals"),
    ("er.manage", "Triage, treat, mark medico-legal cases and dispose emergency visits"),
    ("ot.read", "View the operation theatre schedule and records"),
    ("ot.manage", "Book theatres, complete safety checklists and write OT notes"),
    ("mar.prescribe", "Write and stop inpatient medication orders"),
    ("mar.administer", "Record medication administration"),
]
ROLE_GRANTS = {
    "owner": [p for p, _ in PERMS],
    "admin": [p for p, _ in PERMS],
    "doctor": ["er.read", "er.register", "er.manage", "ot.read", "ot.manage",
               "mar.prescribe", "mar.administer"],
    "nurse": ["er.read", "er.register", "er.manage", "ot.read", "ot.manage", "mar.administer"],
    "receptionist": ["er.read", "er.register", "ot.read"],
    "pharmacist": ["ot.read"],
}
TABLES = ("er_visits", "er_events", "ot_rooms", "ot_bookings", "ot_checklists", "ot_notes",
          "mar_orders", "mar_administrations", "io_entries", "care_plans")
IMMUTABLE = ("er_events", "ot_checklists", "ot_notes", "mar_administrations")
BRANCHED = ("er_visits", "ot_rooms", "ot_bookings")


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


def upgrade() -> None:
    # --- emergency ----------------------------------------------------------------
    op.create_table(
        "er_visits", _pk(), _org(), _fk("branch_id", "branches"),
        _fk("patient_id", "patients", nullable=True),
        sa.Column("er_number", sa.String(20), nullable=False),
        _s("unidentified_label", 120), _s("arrival_mode", 20, "walk_in"),
        _ts("arrived_at"),
        sa.Column("triage_level", sa.SmallInteger, nullable=True),
        _user("triaged_by"), _ts("triaged_at", nullable=True),
        _s("chief_complaint", 300),
        sa.Column("vitals", JSONB, nullable=False, server_default="{}"),
        sa.Column("is_mlc", sa.Boolean, nullable=False, server_default="false"),
        _s("mlc_number", 40), _s("police_station", 120), _s("mlc_details", 1000),
        _s("status", 20, "waiting"), _ts("disposition_at", nullable=True),
        _s("disposition_note", 1000), _fk("admission_id", "admissions", nullable=True),
        _user("attending_user_id"), _user("created_by"), _ts(), _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "er_number", name="uq_er_number"),
        sa.CheckConstraint("arrival_mode IN ('walk_in','ambulance','referred','police','other')",
                           name="ck_er_arrival"),
        sa.CheckConstraint("triage_level IS NULL OR triage_level BETWEEN 1 AND 5",
                           name="ck_er_triage"),
        sa.CheckConstraint("status IN ('waiting','in_treatment','observation','admitted',"
                           "'discharged','referred','lama','expired')", name="ck_er_status"),
        sa.CheckConstraint("patient_id IS NOT NULL OR length(trim(unidentified_label)) > 0",
                           name="ck_er_identity"),
        sa.CheckConstraint("NOT is_mlc OR length(trim(mlc_details)) > 0", name="ck_er_mlc"),
    )
    op.create_index("ix_er_open", "er_visits", ["organization_id", "status"])
    op.create_table(
        "er_events", _pk(), _org(), _fk("visit_id", "er_visits"),
        sa.Column("kind", sa.String(20), nullable=False), _s("text", 2000),
        _user("created_by"), _ts(),
        sa.CheckConstraint("kind IN ('note','triage','status','mlc','link')",
                           name="ck_er_event_kind"),
    )
    # an MLC stays an MLC; a disposed visit is closed (only its patient link may be set)
    op.execute("""
        CREATE OR REPLACE FUNCTION er_visit_guard() RETURNS trigger AS $$
        BEGIN
            IF OLD.is_mlc AND NOT NEW.is_mlc THEN
                RAISE EXCEPTION 'a medico-legal case cannot be un-marked';
            END IF;
            IF OLD.status IN ('admitted','discharged','referred','lama','expired')
               AND (NEW.status <> OLD.status OR NEW.disposition_note <> OLD.disposition_note
                    OR NEW.triage_level IS DISTINCT FROM OLD.triage_level
                    OR NEW.is_mlc <> OLD.is_mlc) THEN
                RAISE EXCEPTION 'emergency visit % is closed', OLD.er_number;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""CREATE TRIGGER trg_er_visit_guard BEFORE UPDATE ON er_visits
        FOR EACH ROW EXECUTE FUNCTION er_visit_guard();""")

    # --- operation theatre ------------------------------------------------------------
    op.create_table(
        "ot_rooms", _pk(), _org(), _fk("branch_id", "branches"),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"), _ts(),
        sa.UniqueConstraint("organization_id", "code", name="uq_ot_room_code"),
    )
    op.create_table(
        "ot_bookings", _pk(), _org(), _fk("branch_id", "branches"), _fk("room_id", "ot_rooms"),
        _fk("patient_id", "patients"), _fk("admission_id", "admissions", nullable=True),
        sa.Column("procedure_name", sa.String(200), nullable=False),
        _user("surgeon_user_id"), _s("surgeon_name", 120), _s("anaesthetist_name", 120),
        _s("anaesthesia_type", 20, "general"),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=False),
        _ts("actual_start", nullable=True), _ts("actual_end", nullable=True),
        _s("status", 20, "scheduled"), _s("cancel_reason", 300), _s("notes", 500),
        _user("created_by"), _ts(), _ts("updated_at"),
        sa.CheckConstraint("scheduled_end > scheduled_start", name="ck_ot_times"),
        sa.CheckConstraint("anaesthesia_type IN ('general','spinal','epidural','regional',"
                           "'local','sedation','none')", name="ck_ot_anaesthesia"),
        sa.CheckConstraint("status IN ('scheduled','in_progress','completed','cancelled')",
                           name="ck_ot_status"),
        sa.CheckConstraint("status <> 'cancelled' OR length(trim(cancel_reason)) >= 3",
                           name="ck_ot_cancel_reason"),
    )
    op.create_index("ix_ot_room_time", "ot_bookings", ["room_id", "scheduled_start"])
    op.create_table(
        "ot_checklists", _pk(), _org(), _fk("booking_id", "ot_bookings"),
        sa.Column("phase", sa.String(10), nullable=False),
        sa.Column("items", JSONB, nullable=False), _s("note", 500),
        _user("completed_by"), _ts("completed_at"),
        sa.UniqueConstraint("booking_id", "phase", name="uq_ot_checklist_phase"),
        sa.CheckConstraint("phase IN ('sign_in','time_out','sign_out')", name="ck_ot_phase"),
    )
    op.create_table(
        "ot_notes", _pk(), _org(), _fk("booking_id", "ot_bookings"),
        sa.Column("note_type", sa.String(20), nullable=False),
        sa.Column("text", sa.String(8000), nullable=False), _user("created_by"), _ts(),
        sa.CheckConstraint("note_type IN ('operative','anaesthesia','post_op','other')",
                           name="ck_ot_note_type"),
    )

    # --- nursing: MAR, intake/output, care plans ----------------------------------------
    op.create_table(
        "mar_orders", _pk(), _org(), _fk("admission_id", "admissions"),
        _fk("drug_id", "drug_catalog", nullable=True),
        sa.Column("drug_name", sa.String(200), nullable=False),
        sa.Column("dose", sa.String(60), nullable=False),
        sa.Column("route", sa.String(20), nullable=False),
        sa.Column("frequency", sa.String(40), nullable=False),
        sa.Column("prn", sa.Boolean, nullable=False, server_default="false"),
        _s("instructions", 500), _ts("start_at"), _ts("stop_at", nullable=True),
        _s("status", 10, "active"), _s("stop_reason", 300),
        _user("prescribed_by"), _user("stopped_by"), _ts(),
        sa.CheckConstraint("route IN ('oral','iv','im','sc','sl','topical','inhalation','pr',"
                           "'ng','other')", name="ck_mar_route"),
        sa.CheckConstraint("status IN ('active','stopped')", name="ck_mar_status"),
        sa.CheckConstraint("(status = 'stopped') = (stop_at IS NOT NULL)",
                           name="ck_mar_stopped"),
    )
    op.execute("""
        CREATE OR REPLACE FUNCTION mar_order_stop_only() RETURNS trigger AS $$
        BEGIN
            IF OLD.status <> 'active' OR NEW.status <> 'stopped'
               OR length(trim(NEW.stop_reason)) < 3
               OR (to_jsonb(NEW) - ARRAY['status','stop_reason','stop_at','stopped_by'])
                  IS DISTINCT FROM
                  (to_jsonb(OLD) - ARRAY['status','stop_reason','stop_at','stopped_by'])
            THEN
                RAISE EXCEPTION 'a medication order is only stopped (with a reason)';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""CREATE TRIGGER trg_mar_orders_stop_only BEFORE UPDATE ON mar_orders
        FOR EACH ROW EXECUTE FUNCTION mar_order_stop_only();""")
    op.create_table(
        "mar_administrations", _pk(), _org(), _fk("order_id", "mar_orders"),
        _fk("admission_id", "admissions"),
        sa.Column("status", sa.String(10), nullable=False), _s("dose_given", 60),
        _ts("administered_at"), _s("note", 500), _user("administered_by"), _ts(),
        sa.CheckConstraint("status IN ('given','held','refused','missed')",
                           name="ck_mar_admin_status"),
        sa.CheckConstraint("status = 'given' OR length(trim(note)) >= 3",
                           name="ck_mar_admin_reason"),
    )
    op.create_index("ix_mar_admin_order", "mar_administrations", ["order_id", "administered_at"])
    op.create_table(
        "io_entries", _pk(), _org(), _fk("admission_id", "admissions"),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("route", sa.String(20), nullable=False),
        sa.Column("volume_ml", sa.Integer, nullable=False),
        _ts("recorded_at"), _s("note", 300), _user("recorded_by"),
        _s("status", 10, "active"), _s("void_reason", 300), _user("voided_by"),
        _ts("voided_at", nullable=True), _ts(),
        sa.CheckConstraint("kind IN ('intake','output')", name="ck_io_kind"),
        sa.CheckConstraint("route IN ('oral','iv','ng','blood','urine','drain','vomit',"
                           "'stool','ng_aspirate','other')", name="ck_io_route"),
        sa.CheckConstraint("volume_ml BETWEEN 1 AND 10000", name="ck_io_volume"),
        sa.CheckConstraint("status IN ('active','void')", name="ck_io_status"),
    )
    op.create_index("ix_io_admission", "io_entries", ["admission_id", "recorded_at"])
    op.execute("""CREATE TRIGGER trg_io_entries_void_only BEFORE UPDATE OR DELETE
        ON io_entries FOR EACH ROW EXECUTE FUNCTION ipd_void_only();""")
    op.create_table(
        "care_plans", _pk(), _org(), _fk("admission_id", "admissions"),
        sa.Column("problem", sa.String(300), nullable=False),
        sa.Column("goal", sa.String(500), nullable=False),
        sa.Column("interventions", sa.String(2000), nullable=False),
        _s("evaluation", 2000), _s("status", 10, "active"),
        _user("created_by"), _user("updated_by"), _ts(), _ts("updated_at"),
        _ts("resolved_at", nullable=True),
        sa.CheckConstraint("status IN ('active','resolved')", name="ck_care_plan_status"),
    )

    # --- security ---------------------------------------------------------------------
    for t in TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"""CREATE POLICY {t}_tenant ON {t}
            USING (organization_id = {GUC_ORG}) WITH CHECK (organization_id = {GUC_ORG});""")
        op.execute(f"REVOKE DELETE ON {t} FROM hms_app;")
    for t in BRANCHED:
        op.execute(f"CREATE POLICY {t}_branch_scope ON {t} AS RESTRICTIVE FOR ALL "
                   f"USING {BRANCH_COND} WITH CHECK {BRANCH_COND}")
    op.execute("""
        CREATE OR REPLACE FUNCTION forbid_clinical_record_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is an immutable clinical record (blocked %)', TG_TABLE_NAME, TG_OP;
        END;
        $$ LANGUAGE plpgsql;
    """)
    for t in IMMUTABLE:
        op.execute(f"REVOKE UPDATE ON {t} FROM hms_app;")
        op.execute(f"""CREATE TRIGGER trg_{t}_immutable BEFORE UPDATE OR DELETE ON {t}
            FOR EACH ROW EXECUTE FUNCTION forbid_clinical_record_mutation();""")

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
    for fn in ("er_visit_guard", "mar_order_stop_only", "forbid_clinical_record_mutation"):
        op.execute(f"DROP FUNCTION IF EXISTS {fn}()")
