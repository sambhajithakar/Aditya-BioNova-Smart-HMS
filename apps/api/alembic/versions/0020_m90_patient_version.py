"""M9.0b: optimistic concurrency for patient edits.

``patients.version`` starts at 1 and the API increments it on every PATCH.
A client that sends ``If-Match: <version>`` (or the Android outbox's
``X-Base-Version``) gets 412 when the record changed since it read it, so
offline or concurrent edits can no longer silently overwrite each other.

Revision ID: 0020
Revises: 0019
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("patients", sa.Column("version", sa.Integer(), nullable=False,
                                        server_default="1"))
    op.create_check_constraint("ck_patient_version_positive", "patients", "version >= 1")


def downgrade() -> None:
    op.drop_constraint("ck_patient_version_positive", "patients", type_="check")
    op.drop_column("patients", "version")
