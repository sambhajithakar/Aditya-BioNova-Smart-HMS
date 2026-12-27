"""M9.10 FHIR R4 export permission; glucometer, thermometer and weighing-scale profiles.

- permission ``fhir.read`` (owner, admin, doctor): read the FHIR R4 export of a
  patient's record (feature ``fhir_api``).
- device kinds glucometer / thermometer / weighing_scale and reading kinds
  glucose / temperature / weight from the standard Bluetooth SIG characteristics
  0x2A18, 0x2A1C, 0x2A9D (still clinician-reviewed before entering the record).
- ``encounter_vitals.blood_glucose_mg_dl`` (20–800) for an accepted glucose reading
  or a manual entry.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

PERM = ("fhir.read", "Read the HL7 FHIR export of patient records")
PERM_ROLES = ("owner", "admin", "doctor")
OLD = {
    ("medical_devices", "ck_meddev_kind"): "kind IN ('bp_monitor','pulse_oximeter')",
    ("device_readings", "ck_devread_kind"): "kind IN ('blood_pressure','spo2')",
    ("device_readings", "ck_devread_char"): "characteristic IN ('2a35','2a5e','2a5f')",
}
NEW = {
    ("medical_devices", "ck_meddev_kind"):
        "kind IN ('bp_monitor','pulse_oximeter','glucometer','thermometer','weighing_scale')",
    ("device_readings", "ck_devread_kind"):
        "kind IN ('blood_pressure','spo2','glucose','temperature','weight')",
    ("device_readings", "ck_devread_char"):
        "characteristic IN ('2a35','2a5e','2a5f','2a18','2a1c','2a9d')",
}


def _constraints(rules: dict, *, not_valid: bool = False) -> None:
    for (table, name), cond in rules.items():
        op.drop_constraint(name, table, type_="check")
        # downgrade: rows of the new kinds may exist (readings are never deleted)
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({cond})"
                   + (" NOT VALID" if not_valid else ""))


def upgrade() -> None:
    _constraints(NEW)
    op.add_column("encounter_vitals", sa.Column("blood_glucose_mg_dl", sa.Integer, nullable=True))
    op.create_check_constraint(
        "ck_vitals_glucose", "encounter_vitals",
        "blood_glucose_mg_dl IS NULL OR blood_glucose_mg_dl BETWEEN 20 AND 800")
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
    op.drop_constraint("ck_vitals_glucose", "encounter_vitals", type_="check")
    op.drop_column("encounter_vitals", "blood_glucose_mg_dl")
    _constraints(OLD, not_valid=True)
