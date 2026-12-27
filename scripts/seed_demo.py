"""Seed SYNTHETIC demonstration tenants through the real API.

Every person, phone number and address below is invented. Never point this
at a database holding real patient data; it refuses to run unless
ENVIRONMENT is development or test.

Run from apps/api with the same DATABASE_URL / MIGRATION_DATABASE_URL /
JWT_SECRET as the API:
    python ../../scripts/seed_demo.py            # idempotent: skips seeded tenants

Creates, each on its own commercial edition:
  * Sunrise Demo Clinic        (clinic_plus_ai)    OPD, pharmacy, laboratory
  * BioNova Demo Hospital      (hospital_advanced) + wards, beds, admissions
  * Gram Arogya Rural Clinic   (rural_clinic)      offline-first single doctor
  * Aditya BioNova Platform    platform super-admin for the vendor console
    (the super-admin flag is set with the owner/migration DB role — it can
    never be granted through the API)
With the device simulator enabled (development default), each clinic also
gets two SIMULATED Bluetooth devices and two simulated readings waiting for
clinician review on an open consultation (M8.2).
Prints the demo credentials at the end.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

import psycopg2  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = os.environ.get("DEMO_PASSWORD", "Demo-Sunrise-2026!")
VECTORS = Path(__file__).resolve().parents[1] / "packages" / "contracts" / "device_vectors.json"
# M8.2 SIMULATED Bluetooth devices (never real hardware): kind, label, SIM- id
SIM_DEVICES = [("bp_monitor", "Simulated BP monitor (demo)", "SIM-0000B001"),
               ("pulse_oximeter", "Simulated pulse oximeter (demo)", "SIM-0000A001")]
# synthetic payloads from the shared parser vectors, waiting for review
SIM_READINGS = [("SIM-0000B001", "bp minimal mmHg"), ("SIM-0000A001", "spot minimal")]

TENANTS = [
    # slug, name, plan, domain (reserved example domains), staff roles, modules
    ("sunrise-demo", "Sunrise Demo Clinic", "clinic_plus_ai", "sunrise-demo.example.com",
     ["admin", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician", "billing",
      "auditor"], {"pharmacy", "laboratory"}),
    ("bionova-demo-hospital", "BioNova Demo Hospital", "hospital_advanced",
     "demo-hospital.example.com",
     ["admin", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician", "billing"],
     {"pharmacy", "laboratory", "ipd", "hospital"}),
    ("gram-arogya-rural", "Gram Arogya Rural Clinic", "rural_clinic",
     "rural-demo.example.com", ["doctor"], set()),
]
PLATFORM = ("aditya-bionova-platform", "Aditya BioNova Platform",
            "platform@aditya-bionova.example.com")

PATIENTS = [  # synthetic names / numbers in the reserved 90000xxxxx range
    ("Ganesh Patil", "male", "1972-03-14"),
    ("Savita Jadhav", "female", "1985-07-02"),
    ("Aarav Deshpande", "male", "2016-11-20"),
    ("Lata Gaikwad", "female", "1958-01-09"),
    ("Imran Shaikh", "male", "1990-05-30"),
    ("Priya Nair", "female", "1994-09-17"),
    ("Baburao Kale", "male", "1949-12-25"),
    ("Fatima Sayyed", "female", "1979-04-04"),
]


def ok(resp, code: int, what: str):
    if resp.status_code != code:
        sys.exit(f"seed_demo: {what} -> HTTP {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def _register(c: TestClient, slug: str, name: str, plan: str, email: str, owner: str):
    return ok(c.post("/api/v1/auth/register", json={
        "organization_name": name, "organization_slug": slug, "full_name": owner,
        "email": email, "password": PASSWORD, "plan_code": plan,
    }), 201, f"register {slug}")


def seed_tenant(c: TestClient, idx: int, slug: str, name: str, plan: str, domain: str,
                roles: list[str], modules: set[str]) -> None:
    reg = _register(c, slug, name, plan, f"owner@{domain}", "Dr. Sameer Owner (demo)")
    h = {"Authorization": f"Bearer {reg['tokens']['access_token']}"}
    ok(c.patch("/api/v1/organization", json={
        "legal_name": f"{name} (synthetic demo)", "address_line1": "1 Synthetic Nagar",
        "city": "Pune", "state": "Maharashtra", "pincode": "411038",
        "phone": "+91 20 0000 0000", "default_language": "mr" if "rural" in slug else "en",
    }, headers=h), 200, "organization profile")
    b = ok(c.post("/api/v1/branches", json={"name": "Main OPD", "code": "MAIN"}, headers=h),
           201, "branch")["id"]
    # OPD hours for slot booking (staff and the patient portal): Mon-Sat 09:00-17:00
    ok(c.put(f"/api/v1/setup/branches/{b}/working-hours", json={"sessions": [
        {"weekday": d, "opens_at": "09:00", "closes_at": "17:00",
         "break_starts_at": "13:00", "break_ends_at": "14:00"} for d in range(6)]},
        headers=h), 200, "working hours")

    doctor_id = None
    for role in roles:
        m = ok(c.post("/api/v1/members", json={
            "email": f"{role.replace('_', '')}@{domain}", "full_name": f"{role.title()} (demo)",
            "password": PASSWORD, "role_key": role, "branch_id": b,
        }, headers=h), 201, f"member {role}")
        if role == "doctor":
            doctor_id = m["user_id"]
            ok(c.patch(f"/api/v1/members/{m['membership_id']}",
                       json={"registration_number": f"MMC-DEMO-{1000 + idx}"}, headers=h),
               200, "doctor registration number")

    patients = []
    for i, (pname, gender, dob) in enumerate(PATIENTS):
        patients.append(ok(c.post("/api/v1/patients", json={
            "full_name": pname, "phone": f"9000{idx}{i:05d}", "gender": gender,
            "date_of_birth": dob, "address": "Synthetic Nagar, Pune (demo)",
            "allergies": "Penicillin" if i == 1 else "", "allow_duplicates": True,
        }, headers=h), 201, f"patient {pname}"))

    tomorrow = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) \
        + timedelta(days=1)
    for k, p in enumerate(patients[:3]):
        start = tomorrow + timedelta(hours=k)
        ok(c.post("/api/v1/appointments", json={
            "patient_id": p["id"], "branch_id": b, "provider_user_id": doctor_id,
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(minutes=15)).isoformat(),
            "reason": "Follow-up (demo)",
        }, headers=h), 201, "appointment")
    for p in patients[3:6]:
        ok(c.post("/api/v1/opd/queue", json={"patient_id": p["id"], "branch_id": b},
                  headers=h), 201, "queue")

    if get_settings().device_simulator:
        seed_simulated_devices(c, h, b, patients[3]["id"])

    if "ipd" in modules:
        ward = ok(c.post("/api/v1/ipd/wards", json={"branch_id": b, "name": "General Ward",
                                                    "code": "GW1"}, headers=h), 201, "ward")
        icu = ok(c.post("/api/v1/ipd/wards", json={"branch_id": b, "name": "ICU",
                                                   "code": "ICU", "ward_type": "icu"},
                        headers=h), 201, "icu")
        beds = [ok(c.post("/api/v1/ipd/beds", json={"ward_id": ward["id"],
                                                    "label": f"GW1-{n}"}, headers=h),
                   201, "bed") for n in range(1, 9)]
        for n in range(1, 4):
            ok(c.post("/api/v1/ipd/beds", json={"ward_id": icu["id"], "label": f"ICU-{n}"},
                      headers=h), 201, "icu bed")
        adm = ok(c.post("/api/v1/ipd/admissions", json={
            "patient_id": patients[6]["id"], "ward_id": ward["id"], "bed_id": beds[0]["id"],
            "reason": "Community-acquired pneumonia — observation (demo)",
            "attending_user_id": doctor_id,
        }, headers=h), 201, "admission")
        # synthetic IPD tariff (demo rates only; a real hospital enters its own)
        ok(c.put("/api/v1/ipd/billing/settings", json={
            "bed_day_rule": "calendar_day", "grace_hours": 0, "count_discharge_day": False,
            "max_discount_pct": 10}, headers=h), 200, "ipd settings")
        tariff = {}
        for code, name, cat, unit, rate in (
                ("RM-GEN", "General ward bed (demo rate)", "room", "day", 1200),
                ("RM-ICU", "ICU bed (demo rate)", "room", "day", 4500),
                ("DV-CON", "Consultant visit (demo rate)", "doctor_visit", "visit", 500),
                ("NS-DAY", "Nursing care (demo rate)", "nursing", "day", 300),
                ("PR-DRS", "Wound dressing (demo rate)", "procedure", "each", 250)):
            tariff[code] = ok(c.post("/api/v1/ipd/tariff", json={
                "code": code, "name": name, "category": cat, "unit": unit, "rate": rate},
                headers=h), 201, "ipd tariff")
        for w, code in ((ward, "RM-GEN"), (icu, "RM-ICU")):
            ok(c.put(f"/api/v1/ipd/wards/{w['id']}/room-tariff",
                     json={"room_tariff_id": tariff[code]["id"]}, headers=h), 200, "room tariff")

    if "hospital" in modules:  # synthetic emergency, theatre and nursing chart entries
        er = ok(c.post("/api/v1/er/visits", json={
            "branch_id": b, "unidentified_label": "Unknown male, about 30 years (demo)",
            "arrival_mode": "ambulance", "chief_complaint": "Road traffic accident (demo)"},
            headers=h), 201, "er visit")
        ok(c.post(f"/api/v1/er/visits/{er['id']}/triage", json={
            "level": 2, "vitals": {"bp_systolic": 98, "bp_diastolic": 60, "pulse": 112,
                                   "spo2": 95}, "note": "synthetic demo triage"},
            headers=h), 200, "triage")
        ok(c.post("/api/v1/er/visits", json={
            "branch_id": b, "patient_id": patients[5]["id"], "arrival_mode": "walk_in",
            "chief_complaint": "Fever and vomiting (demo)"}, headers=h), 201, "er visit 2")
        room = ok(c.post("/api/v1/ot/rooms", json={"branch_id": b, "code": "OT1",
                                                   "name": "Main theatre (demo)"},
                         headers=h), 201, "ot room")
        start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(
            hour=4, minute=0, second=0, microsecond=0)  # 09:30 IST tomorrow
        ok(c.post("/api/v1/ot/bookings", json={
            "room_id": room["id"], "patient_id": patients[6]["id"], "admission_id": adm["id"],
            "procedure_name": "Diagnostic bronchoscopy (demo)", "surgeon_name": "Demo Surgeon",
            "anaesthesia_type": "sedation", "scheduled_start": start.isoformat(),
            "scheduled_end": (start + timedelta(hours=1)).isoformat()}, headers=h),
           201, "ot booking")
        order = ok(c.post(f"/api/v1/ipd/admissions/{adm['id']}/mar", json={
            "drug_name": "Paracetamol 650 mg (demo)", "dose": "650 mg", "route": "oral",
            "frequency": "every 8 hours"}, headers=h), 201, "mar order")
        ok(c.post(f"/api/v1/ipd/mar/{order['id']}/administer", json={}, headers=h),
           201, "mar dose")
        for kind, route, ml in (("intake", "oral", 800), ("intake", "iv", 500),
                                ("output", "urine", 900)):
            ok(c.post(f"/api/v1/ipd/admissions/{adm['id']}/io", json={
                "kind": kind, "route": route, "volume_ml": ml}, headers=h), 201, "io")
        ok(c.post(f"/api/v1/ipd/admissions/{adm['id']}/care-plans", json={
            "problem": "Impaired gas exchange (demo)", "goal": "SpO2 at or above 94% on room air",
            "interventions": "Positioning, breathing exercises, oxygen as prescribed"},
            headers=h), 201, "care plan")
        ok(c.post(f"/api/v1/ipd/admissions/{adm['id']}/icu-observations", json={
            "vitals": {"bp_systolic": 104, "bp_diastolic": 66, "pulse": 102, "spo2": 94},
            "note": "synthetic demo row"}, headers=h), 201, "icu row")
        ok(c.post("/api/v1/documents", json={
            "patient_id": patients[6]["id"], "admission_id": adm["id"],
            "kind": "discharge_summary", "content": {
                "diagnosis": "Community-acquired pneumonia (demo)",
                "course_in_hospital": "Demo draft; a doctor completes and signs"}},
            headers=h), 201, "discharge summary draft")
        payer = ok(c.post("/api/v1/tpa/payers", json={
            "name": "Demo Health TPA (synthetic)", "kind": "tpa"}, headers=h), 201, "payer")
        pol = ok(c.post("/api/v1/tpa/policies", json={
            "patient_id": patients[6]["id"], "payer_id": payer["id"],
            "policy_number": "DEMO-POL-0001", "sum_insured": 300000}, headers=h), 201, "policy")
        claim = ok(c.post("/api/v1/tpa/claims", json={
            "admission_id": adm["id"], "policy_id": pol["id"], "diagnosis": "Pneumonia (demo)",
            "estimated_amount": 45000}, headers=h), 201, "claim")
        ok(c.post(f"/api/v1/tpa/claims/{claim['id']}/transition", json={
            "to_status": "preauth_requested"}, headers=h), 200, "preauth")
        ok(c.post("/api/v1/ambulance/vehicles", json={
            "branch_id": b, "vehicle_number": "MH00DEMO01", "vehicle_type": "bls",
            "driver_name": "Demo Driver"}, headers=h), 201, "ambulance")

    if "pharmacy" in modules:
        drugs = ok(c.get("/api/v1/prescriptions/drugs?limit=5", headers=h), 200, "drugs")
        # synthetic pricing: selling price = cost + margin (demo values only)
        ok(c.put("/api/v1/pharmacy/settings", json={
            "default_margin_pct": 20, "max_discount_pct": 10, "round_to_rupee": False,
            "require_rx_for_scheduled": True}, headers=h), 200, "pharmacy settings")
        for d in drugs[:3]:
            ok(c.put(f"/api/v1/pharmacy/products/{d['id']}", json={
                "gst_rate": 12, "margin_pct": 25, "reorder_level": 20, "schedule": "otc"},
                headers=h), 200, "product")
        for n, d in enumerate(drugs[:3]):
            ok(c.post("/api/v1/pharmacy/stock/batches", json={
                "branch_id": b, "drug_id": d["id"], "batch_number": f"DEMO-{n + 1:03d}",
                "expiry_date": (date.today() + timedelta(days=300 + 30 * n)).isoformat(),
                "quantity": 200, "unit_cost": 1.5 + n, "supplier": "Synthetic Pharma (demo)",
            }, headers=h), 201, "stock")
        ok(c.post("/api/v1/inventory/items", json={
            "branch_id": b, "name": "Surgical gloves (box)", "sku": "GLV-M", "unit": "box",
            "reorder_level": 10, "unit_cost": 350,
        }, headers=h), 201, "inventory item")

    if "laboratory" in modules:
        tests = ok(c.get("/api/v1/lab/tests", headers=h), 200, "lab tests")
        # synthetic lab prices and one reference range (demo values only)
        for t, price in zip(tests[:6], (350, 450, 120, 120, 400, 200)):
            ok(c.put(f"/api/v1/lab/prices/{t['id']}", json={"price": price}, headers=h),
               200, "lab price")
        fbs = next((t for t in tests if t["code"] == "FBS"), None)
        if fbs:
            ok(c.post("/api/v1/lab/reference-ranges", json={
                "test_id": fbs["id"], "low": 70, "high": 100, "critical_low": 40,
                "critical_high": 400}, headers=h), 201, "lab range")
        ok(c.post("/api/v1/lab/orders", json={
            "patient_id": patients[4]["id"], "branch_id": b,
            "test_ids": [t["id"] for t in tests[:2]], "clinical_notes": "Routine check (demo)",
        }, headers=h), 201, "lab order")

    # synthetic OPD billing: a few paid consultations (feeds reports & Copilot)
    for k, p in enumerate(patients[:4]):
        fee = 300 + 100 * k
        inv = ok(c.post("/api/v1/billing/invoices", json={
            "patient_id": p["id"], "branch_id": b,
            "items": [{"item_type": "consultation", "description": "OPD consultation (demo)",
                       "quantity": 1, "unit_price": fee, "tax_rate": 0}],
        }, headers=h), 201, "invoice")
        ok(c.post(f"/api/v1/billing/invoices/{inv['id']}/issue", headers=h), 200, "issue")
        ok(c.post(f"/api/v1/billing/invoices/{inv['id']}/payments",
                  json={"amount": fee, "method": "upi" if k % 2 else "cash"}, headers=h),
           201, "payment")
    if "pharmacy" in modules:  # editions with the expenses module
        for cat, amt in (("supplies", 1200), ("utilities", 2500)):
            ok(c.post("/api/v1/expenses", json={
                "branch_id": b, "category": cat, "amount": amt,
                "expense_date": date.today().isoformat(),
                "description": f"{cat.title()} (synthetic demo)"}, headers=h), 201, "expense")

    ok(c.post("/api/v1/support/tickets", json={
        "subject": "How do I print an A5 receipt? (demo)", "category": "technical",
        "body": "Synthetic demo ticket — no patient data."}, headers=h), 201, "ticket")
    print(f"seed_demo: seeded '{slug}' ({plan}) — {len(roles) + 1} accounts, "
          f"{len(patients)} synthetic patients")


def seed_simulated_devices(c: TestClient, h: dict, branch_id: str, patient_id: str) -> None:
    """Register the two SIMULATED devices and leave two simulated readings
    pending clinician review on an open consultation. Nothing is accepted
    automatically: a clinician accepts or rejects them in the demo."""
    vectors = {v["name"]: v for v in json.loads(VECTORS.read_text())["vectors"]}
    ids = {}
    for kind, label, address in SIM_DEVICES:
        ids[address] = ok(c.post("/api/v1/devices", json={
            "kind": kind, "label": label, "ble_address": address, "is_simulator": True,
        }, headers=h), 201, f"simulated device {address}")["id"]
    enc = ok(c.post("/api/v1/encounters", json={
        "patient_id": patient_id, "branch_id": branch_id,
        "chief_complaint": "Giddiness since morning (demo)",
    }, headers=h), 201, "encounter")
    for address, name in SIM_READINGS:
        v = vectors[name]
        ok(c.post("/api/v1/device-readings", json={
            "capture_id": str(uuid.uuid4()), "device_id": ids[address], "ble_address": address,
            "encounter_id": enc["id"], "characteristic": v["characteristic"],
            "raw_hex": v["hex"], "source": "simulator",
            "captured_at": datetime.now(timezone.utc).isoformat(), "app_version": "seed_demo",
        }, headers=h), 201, f"simulated reading {name}")


def seed_platform(c: TestClient) -> None:
    slug, name, email = PLATFORM
    _register(c, slug, name, "hospital_advanced", email, "Platform Operator (demo)")
    dsn = get_settings().migration_database_url.replace("postgresql+psycopg2://",
                                                         "postgresql://")
    with psycopg2.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute("UPDATE users SET is_superadmin = true WHERE email = %s", (email,))
    print(f"seed_demo: platform super-admin {email} "
          f"(MFA {'required' if get_settings().platform_mfa_required else 'NOT required — demo'})")


def main() -> None:
    if not get_settings().is_dev:
        sys.exit("seed_demo: refusing to run outside ENVIRONMENT=development|test")
    c = TestClient(app)
    for idx, (slug, name, plan, domain, roles, modules) in enumerate(TENANTS, start=1):
        if c.post("/api/v1/auth/login", json={"email": f"owner@{domain}",
                                              "password": PASSWORD}).status_code == 200:
            print(f"seed_demo: '{slug}' already seeded")
            continue
        seed_tenant(c, idx, slug, name, plan, domain, roles, modules)
    if c.post("/api/v1/auth/login", json={"email": PLATFORM[2],
                                          "password": PASSWORD}).status_code == 200:
        print("seed_demo: platform admin already seeded")
    else:
        seed_platform(c)
    print_credentials()


def print_credentials() -> None:
    # The password itself is not printed: it is the DEMO_PASSWORD value, or
    # the documented demo default (docs/DEMO.md).
    print("\nDemo accounts (synthetic; one shared password: DEMO_PASSWORD, "
          "default in docs/DEMO.md)")
    print(f"  platform console  {PLATFORM[2]}")
    for idx, (slug, name, plan, domain, roles, _m) in enumerate(TENANTS, start=1):
        print(f"  {name} [{plan}]  patient portal: /portal/{slug} "
              f"(phone 9000{idx}00000, code from /api/v1/dev/outbox; editions with "
              "advanced reports only)")
        for role in ["owner", *roles]:
            print(f"    {role:<15} {role.replace('_', '')}@{domain}")


if __name__ == "__main__":
    main()
