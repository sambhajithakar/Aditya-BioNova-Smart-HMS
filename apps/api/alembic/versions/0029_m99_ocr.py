"""M9.9 local OCR of paper documents, with mandatory clinician review.

``ocr_extractions``: draft text read by the on-server OCR engine (Tesseract) from a
scanned or photographed document. The image is not stored (hash and size only);
draft and reviewed text are encrypted at the application layer. A row is closed
once accepted or discarded; its patient never changes; rows are never deleted.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def _user(name: str) -> sa.Column:
    return sa.Column(name, UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"),
                     nullable=True)


def upgrade() -> None:
    op.create_table(
        "ocr_extractions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID(as_uuid=True),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", UUID(as_uuid=True),
                  sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("encounter_id", UUID(as_uuid=True),
                  sa.ForeignKey("encounters.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("languages", ARRAY(sa.String(5)), nullable=False),
        sa.Column("image_sha256", sa.String(64), nullable=False),
        sa.Column("image_bytes", sa.Integer, nullable=False),
        sa.Column("image_kind", sa.String(8), nullable=False),
        sa.Column("engine", sa.String(40), nullable=False),
        sa.Column("mean_confidence", sa.Numeric(5, 1), nullable=True),
        sa.Column("word_count", sa.Integer, nullable=False),
        sa.Column("draft_sealed", sa.Text, nullable=True),
        sa.Column("reviewed_sealed", sa.Text, nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("edit_ratio", sa.Numeric(5, 4), nullable=True),
        sa.Column("discard_reason", sa.String(300), nullable=False),
        sa.Column("ai_request_id", UUID(as_uuid=True),
                  sa.ForeignKey("ai_requests.id", ondelete="SET NULL"), nullable=True),
        _user("created_by"), _user("reviewed_by"),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending_review','accepted','discarded')",
                           name="ck_ocr_status"),
        sa.CheckConstraint("image_kind IN ('png','jpeg')", name="ck_ocr_image_kind"),
    )
    op.create_index("ix_ocr_org_patient", "ocr_extractions",
                    ["organization_id", "patient_id", "created_at"])
    t = "ocr_extractions"
    op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;")
    op.execute(f"""CREATE POLICY {t}_tenant ON {t}
        USING (organization_id = nullif(current_setting('app.current_org_id', true), '')::uuid)
        WITH CHECK (organization_id = nullif(current_setting('app.current_org_id', true), '')::uuid);""")
    op.execute(f"REVOKE DELETE ON {t} FROM hms_app;")
    op.execute("""
        CREATE OR REPLACE FUNCTION guard_ocr_extraction() RETURNS trigger AS $$
        BEGIN
            IF OLD.status IN ('accepted','discarded') THEN
                RAISE EXCEPTION 'OCR extraction is closed (%)', OLD.status;
            END IF;
            IF NEW.patient_id <> OLD.patient_id OR NEW.organization_id <> OLD.organization_id
               OR NEW.image_sha256 <> OLD.image_sha256
               OR NEW.draft_sealed IS DISTINCT FROM OLD.draft_sealed THEN
                RAISE EXCEPTION 'OCR extraction subject and draft are immutable';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""CREATE TRIGGER trg_ocr_extractions_guard BEFORE UPDATE ON ocr_extractions
        FOR EACH ROW EXECUTE FUNCTION guard_ocr_extraction();""")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_ocr_extractions_guard ON ocr_extractions;")
    op.execute("DROP FUNCTION IF EXISTS guard_ocr_extraction();")
    op.drop_table("ocr_extractions")
