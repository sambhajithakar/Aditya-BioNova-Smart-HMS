"""M9.8 patient portal: phone one-time-code sign-in with its own sessions.

- ``portal_otps``: one-time codes (hashed), five-minute life, five attempts.
- ``portal_sessions``: opaque bearer tokens (hashed) bound to one organization
  and one phone number; 12-hour life; revocable (sign-out).
- ``portal_resolve_org(slug)``: SECURITY DEFINER lookup of an active organization
  by its slug, so the portal can set the tenant context before any patient is
  known. Returns only the id and display name.
- feature ``patient_portal``: added to the editions that carry advanced reports
  (owner-editable data; a tenant override can switch it on or off).

- permission ``report.finance`` (doctor performance and profit reports) for owner,
  admin, billing and auditor.

Patients reach only their own records: signed prescriptions, released lab
results, signed documents, issued invoices and their own appointments.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

GUC_ORG = "nullif(current_setting('app.current_org_id', true), '')::uuid"
FEATURE = "patient_portal"
TABLES = ("portal_otps", "portal_sessions")
PERM = ("report.finance", "View doctor performance and profit reports")
PERM_ROLES = ("owner", "admin", "billing", "auditor")


def _base():
    return [
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phone", sa.String(15), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "portal_otps", *_base(),
        sa.Column("code_hash", sa.String(128), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("attempts >= 0 AND attempts <= 10", name="ck_portal_otp_attempts"),
    )
    op.create_index("ix_portal_otps_phone", "portal_otps",
                    ["organization_id", "phone", "created_at"])
    op.create_table(
        "portal_sessions", *_base(),
        sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    for t in TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"""CREATE POLICY {t}_tenant ON {t}
            USING (organization_id = {GUC_ORG}) WITH CHECK (organization_id = {GUC_ORG});""")
        op.execute(f"REVOKE DELETE ON {t} FROM hms_app;")
    op.execute("""
        CREATE OR REPLACE FUNCTION portal_resolve_org(p_slug text)
        RETURNS TABLE (id uuid, name text)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
            SELECT o.id, o.name::text FROM organizations o
            WHERE o.slug = lower(p_slug) AND o.status = 'active'
        $$;
    """)
    op.execute("REVOKE ALL ON FUNCTION portal_resolve_org(text) FROM PUBLIC;")
    op.execute("GRANT EXECUTE ON FUNCTION portal_resolve_org(text) TO hms_app;")
    op.get_bind().execute(sa.text(
        "INSERT INTO plan_features (plan_id, feature_key) SELECT plan_id, :f "
        "FROM plan_features WHERE feature_key = 'reports_advanced' ON CONFLICT DO NOTHING"),
        {"f": FEATURE})
    conn = op.get_bind()
    conn.execute(sa.text("INSERT INTO permissions (key, description) VALUES (:k, :d)"),
                 {"k": PERM[0], "d": PERM[1]})
    conn.execute(sa.text("INSERT INTO role_permissions (role_id, permission_key) "
                         "SELECT id, :k FROM roles WHERE key IN :roles")
                 .bindparams(sa.bindparam("roles", expanding=True)),
                 {"k": PERM[0], "roles": list(PERM_ROLES)})


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM role_permissions WHERE permission_key = :k"), {"k": PERM[0]})
    conn.execute(sa.text("DELETE FROM permissions WHERE key = :k"), {"k": PERM[0]})
    op.get_bind().execute(sa.text("DELETE FROM plan_features WHERE feature_key = :f"),
                          {"f": FEATURE})
    op.execute("DROP FUNCTION IF EXISTS portal_resolve_org(text)")
    for t in reversed(TABLES):
        op.drop_table(t)
