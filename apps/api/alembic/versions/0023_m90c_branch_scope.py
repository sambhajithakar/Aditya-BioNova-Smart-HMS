"""M9.0c branch-scoped access.

Staff with a home branch (any role except owner, admin and auditor) see and
write only that branch's rows. The API sets ``app.current_branch_id`` for
such members; this migration adds a RESTRICTIVE policy to every table that
carries ``branch_id`` so the limit holds in the database for reads and writes,
whatever endpoint runs the query. Rows without a branch stay visible
(org-wide records). When the GUC is empty (owners, admins, auditors,
background jobs) nothing changes.
"""
from __future__ import annotations

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

TABLES = (
    "appointments", "opd_queue", "encounters", "invoices", "stock_batches", "dispenses",
    "lab_orders", "wards", "admissions", "inventory_items", "expenses", "follow_ups",
    "medical_devices", "purchase_orders", "goods_receipts", "credit_notes",
)

COND = (
    "(coalesce(current_setting('app.current_branch_id', true), '') = '' "
    "OR branch_id IS NULL "
    "OR branch_id = nullif(current_setting('app.current_branch_id', true), '')::uuid)"
)


def upgrade() -> None:
    for t in TABLES:
        op.execute(f"CREATE POLICY {t}_branch_scope ON {t} AS RESTRICTIVE FOR ALL "
                   f"USING {COND} WITH CHECK {COND}")


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"DROP POLICY IF EXISTS {t}_branch_scope ON {t}")
