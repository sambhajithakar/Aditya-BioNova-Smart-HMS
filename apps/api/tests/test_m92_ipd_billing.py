"""M9.2 IPD billing.

Proves:
- the bed-day engine under both owner rules (calendar day, 24-hour blocks
  with grace), transfers between room categories, exact discount allocation
- nothing is charged for beds until the owner saves a bed-day rule; no
  tariff is built in
- tariff, room categories, packages (covered categories are not billed
  again), manual / lab / pharmacy charges posted once, voids with a reason
- advances (idempotent receipts), discount request and approval by a
  second person within the owner's limit
- settlement into one frozen IPD invoice: advances applied, excess
  refunded, partial payment, later payment, credit note with refund; the
  ledger invariant holds
- DB guards (raw SQL), RBAC, tenant isolation, reports
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import psycopg2
import pytest

from app.services.ipd_billing import Segment, allocate, bed_days
from tests.conftest import PG_HOST, PG_PORT, PG_SUPERUSER, TEST_DB, _auth, register_org
from tests.test_m3_clinical_billing import _app_conn, _expect_blocked, _patient, _set_org
from tests.test_m5_pharmacy_lab import _dispense, _drug_id_exact, _lab_test_id, _lab_order, \
    _receive
from tests.test_m91_pharmacy_billing import _member

API = "/api/v1/ipd"
IST = ZoneInfo("Asia/Kolkata")
A, B = uuid.uuid4(), uuid.uuid4()


def _t(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 3, day, hour, minute, tzinfo=IST)


# --- pure engine -------------------------------------------------------------------------
def test_calendar_day_rule():
    stay = [Segment(A, _t(1, 22), _t(4, 10))]
    days = bed_days(stay, rule="calendar_day", grace_hours=0, count_discharge_day=False, tz=IST)
    assert [d.day for d, _ in days] == [1, 2, 3]  # the discharge day is not charged
    days = bed_days(stay, rule="calendar_day", grace_hours=0, count_discharge_day=True, tz=IST)
    assert [d.day for d, _ in days] == [1, 2, 3, 4]
    same_day = [Segment(A, _t(5, 9), _t(5, 17))]
    assert len(bed_days(same_day, rule="calendar_day", grace_hours=0,
                        count_discharge_day=False, tz=IST)) == 1  # a day-care stay is one day


def test_calendar_day_transfer_belongs_to_the_evening_ward():
    stay = [Segment(A, _t(1, 10), _t(2, 15)), Segment(B, _t(2, 15), _t(4, 9))]
    days = bed_days(stay, rule="calendar_day", grace_hours=0, count_discharge_day=False, tz=IST)
    assert [(d.day, w) for d, w in days] == [(1, A), (2, B), (3, B)]


def test_per_24h_rule_with_grace():
    def n(end, grace):
        return len(bed_days([Segment(A, _t(1, 10), end)], rule="per_24h", grace_hours=grace,
                            count_discharge_day=False, tz=IST))
    assert n(_t(1, 18), 0) == 1          # under a day is still one day
    assert n(_t(3, 10), 0) == 2          # exactly 48 h
    assert n(_t(3, 12), 0) == 3          # 50 h: a started block counts
    assert n(_t(3, 12), 4) == 2          # ...unless within the owner's grace hours
    assert n(_t(3, 15), 4) == 3
    stay = [Segment(A, _t(1, 10), _t(2, 20)), Segment(B, _t(2, 20), _t(4, 11))]
    wards = [w for _, w in bed_days(stay, rule="per_24h", grace_hours=0,
                                    count_discharge_day=False, tz=IST)]
    assert wards == [A, A, B, B]  # each block belongs to the ward at its start


def test_allocate_is_exact():
    parts = allocate(Decimal("100.00"), [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")])
    assert sum(parts) == Decimal("100.00")
    parts = allocate(Decimal("0.05"), [Decimal("1"), Decimal("1"), Decimal("1")])
    assert sum(parts) == Decimal("0.05") and max(parts) - min(parts) <= Decimal("0.01")
    assert allocate(Decimal("10"), [Decimal("0")]) == [Decimal("0")]


# --- API fixtures ------------------------------------------------------------------------
def _owner_conn():
    conn = psycopg2.connect(host=PG_HOST, port=PG_PORT, user=PG_SUPERUSER, dbname=TEST_DB)
    conn.autocommit = True
    return conn


def _backdate(admission_id: str, hours: float, transfers_hours: list[float] | None = None):
    """Move a stay into the past (test set-up only; the app never does this)."""
    with _owner_conn() as conn, conn.cursor() as cur:
        cur.execute("SET session_replication_role = replica")  # skip the freeze triggers
        cur.execute("UPDATE admissions SET admitted_at = now() - %s * interval '1 hour' "
                    "WHERE id = %s", (hours, admission_id))
        if transfers_hours:
            cur.execute("SELECT id FROM admission_transfers WHERE admission_id = %s "
                        "ORDER BY created_at", (admission_id,))
            for (tid,), h in zip(cur.fetchall(), transfers_hours):
                cur.execute("UPDATE admission_transfers SET created_at = now() - %s * "
                            "interval '1 hour' WHERE id = %s", (h, tid))
        cur.execute("SET session_replication_role = origin")
    conn.close()


@pytest.fixture(scope="module")
def hosp(client):
    slug = f"m92-{uuid.uuid4().hex[:8]}"
    org = register_org(client, slug=slug)
    h = _auth(org)
    br = client.post("/api/v1/branches", json={"name": "Main", "code": "MAIN"}, headers=h).json()

    def ward(name, wtype):
        r = client.post(f"{API}/wards", json={"branch_id": br["id"], "name": name,
                                               "code": name[:3].upper() + uuid.uuid4().hex[:3],
                                               "ward_type": wtype}, headers=h)
        assert r.status_code == 201, r.text
        return r.json()

    def tariff(code, name, category, rate, unit="each", gst=0, **kw):
        r = client.post(f"{API}/tariff", json={"code": code, "name": name, "category": category,
                                               "unit": unit, "rate": rate, "gst_rate": gst, **kw},
                        headers=h)
        assert r.status_code == 201, r.text
        return r.json()

    gen, icu = ward("General", "general"), ward("ICU", "icu")
    t = {"gen": tariff("RM-GEN", "General ward bed", "room", 1500, "day"),
         "icu": tariff("RM-ICU", "ICU bed", "room", 6000, "day"),
         "visit": tariff("DV-CON", "Consultant visit", "doctor_visit", 500, "visit"),
         "nurse": tariff("NS-DAY", "Nursing care", "nursing", 300, "day"),
         "dress": tariff("PR-DRS", "Dressing", "procedure", 250, gst=18, sac_code="999312")}
    for w, key in ((gen, "gen"), (icu, "icu")):
        r = client.put(f"{API}/wards/{w['id']}/room-tariff",
                       json={"room_tariff_id": t[key]["id"]}, headers=h)
        assert r.status_code == 200, r.text
    billing = _member(client, h, slug, "billing")
    nurse = _member(client, h, slug, "nurse")
    receptionist = _member(client, h, slug, "receptionist")
    auditor = _member(client, h, slug, "auditor")
    return {"slug": slug, "h": h, "org_id": org["organization"]["id"], "br": br, "gen": gen,
            "icu": icu, "t": t, "billing": billing, "nurse": nurse,
            "receptionist": receptionist, "auditor": auditor}


def _bed(client, h, ward_id):
    r = client.post(f"{API}/beds", json={"ward_id": ward_id, "label": f"B{uuid.uuid4().hex[:5]}"},
                    headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _stay(client, hosp, ward="gen"):
    h = hosp["h"]
    p = _patient(client, h)
    bed = _bed(client, h, hosp[ward]["id"])
    r = client.post(f"{API}/admissions", json={"patient_id": p["id"], "ward_id": hosp[ward]["id"],
                                               "bed_id": bed["id"], "reason": "Observation"},
                    headers=h)
    assert r.status_code == 201, r.text
    return p, r.json()


def _discharge(client, h, adm_id):
    r = client.post(f"{API}/admissions/{adm_id}/discharge", json={
        "outcome": "recovered", "summary": "Stable at discharge; review in one week."},
        headers=h)
    assert r.status_code == 200, r.text


def _bill(client, h, adm_id):
    r = client.get(f"{API}/admissions/{adm_id}/bill", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _settings(client, h, **kw):
    body = {"bed_day_rule": "calendar_day", "grace_hours": 0, "count_discharge_day": False,
            "max_discount_pct": 10, **kw}
    r = client.put(f"{API}/billing/settings", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _ledger_ok(client, h, inv):
    r = client.get(f"/api/v1/billing/invoices/{inv['id']}", headers=h)
    assert r.status_code == 200, r.text
    i = r.json()
    led = client.get(f"/api/v1/billing/invoices/{inv['id']}/ledger", headers=h).json()
    debit = sum(Decimal(str(e["amount"])) for e in led if e["direction"] == "debit")
    credit = sum(Decimal(str(e["amount"])) for e in led if e["direction"] == "credit")
    balance = (Decimal(str(i["total"])) - Decimal(str(i["credited_total"]))
               - Decimal(str(i["amount_paid"])))
    assert debit - credit == balance, (debit, credit, balance)
    return i


# --- API ---------------------------------------------------------------------------------
def test_no_bed_charges_until_the_owner_sets_the_rule(client, hosp):
    h = hosp["h"]
    assert client.get(f"{API}/billing/settings", headers=h).json()["configured"] is False
    _, adm = _stay(client, hosp)
    bill = _bill(client, h, adm["id"])
    assert bill["configured"] is False and bill["bed_days"] == 0
    assert [ln for ln in bill["lines"] if ln["category"] == "room"] == []
    _discharge(client, h, adm["id"])
    r = client.post(f"{API}/admissions/{adm['id']}/settle", json={}, headers=h)
    assert r.status_code == 409 and "bed-day rule" in r.text
    # discounts are off until the owner sets a limit
    _settings(client, h, max_discount_pct=0)
    _, adm2 = _stay(client, hosp)
    r = client.post(f"{API}/admissions/{adm2['id']}/discounts",
                    json={"amount": 10, "reason": "goodwill"}, headers=hosp["billing"])
    assert r.status_code == 422 and "discount" in r.text.lower()
    _settings(client, h)


def test_full_stay_charges_advance_discount_settlement(client, hosp):
    h, billing = hosp["h"], hosp["billing"]
    _settings(client, h)
    _, adm = _stay(client, hosp)
    aid = adm["id"]
    _backdate(aid, 24 * 2 + 5)  # three calendar days in most clocks; check bed_days below

    # advance, idempotent retry
    key = f"m92-{uuid.uuid4()}"
    d1 = client.post(f"{API}/admissions/{aid}/deposits", json={"amount": 2000, "method": "cash"},
                     headers={**billing, "Idempotency-Key": key})
    d2 = client.post(f"{API}/admissions/{aid}/deposits", json={"amount": 2000, "method": "cash"},
                     headers={**billing, "Idempotency-Key": key})
    assert d1.status_code == 201 and d1.json() == d2.json()
    assert d1.json()["receipt_number"].startswith("ADV-")
    client.post(f"{API}/admissions/{aid}/deposits", json={"amount": 1000, "method": "upi",
                                                          "reference": "UPI-REF-1"},
                headers=billing)

    # charges: nurse posts a visit (tariff rate applies) and a dressing; void one
    v = client.post(f"{API}/admissions/{aid}/charges",
                    json={"tariff_item_id": hosp["t"]["visit"]["id"], "quantity": 2},
                    headers=hosp["nurse"])
    assert v.status_code == 201, v.text
    assert v.json()["amount"] == 1000 and v.json()["unit_rate"] == 500
    dr = client.post(f"{API}/admissions/{aid}/charges",
                     json={"tariff_item_id": hosp["t"]["dress"]["id"]}, headers=hosp["nurse"])
    assert dr.json()["tax"] == 45.0  # 18% of 250
    oops = client.post(f"{API}/admissions/{aid}/charges", json={
        "category": "consumable", "description": "Wrong entry", "unit_rate": 999},
        headers=hosp["nurse"]).json()
    assert client.post(f"{API}/charges/{oops['id']}/void", json={"reason": "x"},
                       headers=hosp["nurse"]).status_code == 422  # a reason is required
    assert client.post(f"{API}/charges/{oops['id']}/void", json={"reason": "Posted in error"},
                       headers=hosp["nurse"]).status_code == 200
    # bed days cannot be posted by hand
    assert client.post(f"{API}/admissions/{aid}/charges",
                       json={"tariff_item_id": hosp["t"]["gen"]["id"]},
                       headers=hosp["nurse"]).status_code == 422

    bill = _bill(client, h, aid)
    beds = bill["bed_days"]
    assert beds in (2, 3)  # depends on the hour the test runs (IST calendar)
    room = sum(ln["amount"] for ln in bill["lines"] if ln["category"] == "room")
    assert room == 1500 * beds
    assert all("Wrong entry" not in ln["description"] for ln in bill["lines"])
    subtotal = 1500 * beds + 1000 + 250
    assert bill["subtotal"] == subtotal and bill["tax_total"] == 45.0
    assert bill["deposits"] == 3000

    # discount: over the 10 % limit refused; requester cannot approve their own
    too_much = client.post(f"{API}/admissions/{aid}/discounts",
                           json={"amount": subtotal, "reason": "staff"}, headers=billing)
    assert too_much.status_code == 422
    disc = client.post(f"{API}/admissions/{aid}/discounts",
                       json={"amount": 250, "reason": "Senior citizen courtesy"}, headers=billing)
    assert disc.status_code == 201, disc.text
    assert client.post(f"{API}/discounts/{disc.json()['id']}/decide", json={"approve": True},
                       headers=billing).status_code == 403  # no permission
    pend = client.get(f"{API}/discounts/pending", headers=h).json()
    assert any(p["id"] == disc.json()["id"] for p in pend)
    # settlement waits for the decision
    _discharge(client, h, aid)
    assert client.post(f"{API}/admissions/{aid}/settle", json={},
                       headers=billing).status_code == 409
    ok = client.post(f"{API}/discounts/{disc.json()['id']}/decide",
                     json={"approve": True, "note": "Approved by owner"}, headers=h)
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert client.post(f"{API}/discounts/{disc.json()['id']}/decide", json={"approve": False},
                       headers=h).status_code == 409

    bill = _bill(client, h, aid)
    assert bill["discount"] == 250
    # tax after discount: the dressing's share of the 250 discount reduces its GST base
    total = Decimal(str(bill["total"]))
    assert total == Decimal(subtotal - 250) + Decimal(str(bill["tax_total"]))

    # settle: advance 3000 applied; the rest paid by card now (partial allowed)
    due = total - 3000
    pay_now = (due / 2).quantize(Decimal("0.01"))
    over = client.post(f"{API}/admissions/{aid}/settle", json={
        "payments": [{"amount": float(due + 1), "method": "card"}]}, headers=billing)
    assert over.status_code == 422  # refused before anything is written
    assert _bill(client, h, aid)["settled"] is False
    key = f"m92-settle-{uuid.uuid4()}"
    s1 = client.post(f"{API}/admissions/{aid}/settle", json={
        "payments": [{"amount": float(pay_now), "method": "card"}]},
        headers={**billing, "Idempotency-Key": key})
    assert s1.status_code == 201, s1.text
    s2 = client.post(f"{API}/admissions/{aid}/settle", json={
        "payments": [{"amount": float(pay_now), "method": "card"}]},
        headers={**billing, "Idempotency-Key": key})
    assert s2.json()["id"] == s1.json()["id"]  # replay, not a second invoice
    inv = s1.json()
    assert inv["invoice_kind"] == "ipd" and inv["status"] == "issued"
    assert Decimal(str(inv["total"])) == total
    assert Decimal(str(inv["amount_paid"])) == 3000 + pay_now
    assert {p["method"] for p in inv["payments"]} == {"cash", "upi", "card"}
    _ledger_ok(client, h, inv)

    # frozen: no more charges, deposits, packages, second settlement
    for path, body in (("charges", {"tariff_item_id": hosp["t"]["visit"]["id"]}),
                       ("deposits", {"amount": 10, "method": "cash"}),
                       ("settle", {})):
        assert client.post(f"{API}/admissions/{aid}/{path}", json=body,
                           headers=h).status_code == 409, path
    bill = _bill(client, h, aid)
    assert bill["settled"] and bill["invoice_number"] == inv["invoice_number"]
    assert Decimal(str(bill["balance_due"])) == total - 3000 - pay_now

    # the rest is collected later through billing; then a credit note refunds
    rest = total - 3000 - pay_now
    r = client.post(f"/api/v1/billing/invoices/{inv['id']}/payments",
                    json={"amount": float(rest), "method": "cash"}, headers=h)
    assert r.status_code == 201, r.text
    paid = _ledger_ok(client, h, inv)
    assert paid["status"] == "paid"
    cn = client.post(f"{API}/admissions/{aid}/credit-notes",
                     json={"amount": 300, "reason": "Visit charged twice"}, headers=h)
    assert cn.status_code == 201, cn.text
    assert cn.json()["refunded_amount"] == 300 and cn.json()["refund_method"] == "cash"
    after = _ledger_ok(client, h, inv)
    assert after["credited_total"] == 300
    assert client.post(f"{API}/admissions/{aid}/credit-notes",
                       json={"amount": 10_000_000, "reason": "too much"},
                       headers=h).status_code == 422


def test_transfer_charges_each_room_category(client, hosp):
    h = hosp["h"]
    _settings(client, h, bed_day_rule="per_24h", grace_hours=2)
    _, adm = _stay(client, hosp, "gen")
    icu_bed = _bed(client, h, hosp["icu"]["id"])
    r = client.post(f"{API}/admissions/{adm['id']}/transfer",
                    json={"to_bed_id": icu_bed["id"], "reason": "Deteriorated"}, headers=h)
    assert r.status_code == 200, r.text
    # 73 h stay: 30 h in general, then ICU -> blocks start at 0, 24 (general), 48, 72 (ICU)
    _backdate(adm["id"], 73, transfers_hours=[43])
    bill = _bill(client, h, adm["id"])
    rooms = {ln["description"].split(" — ")[0]: ln for ln in bill["lines"]
             if ln["category"] == "room"}
    assert bill["bed_days"] == 3  # 73 h: 3 full days, 1 h is within the grace
    assert rooms["General ward bed"]["quantity"] == 2
    assert rooms["ICU bed"]["quantity"] == 1
    assert bill["subtotal"] == 2 * 1500 + 6000
    _settings(client, h)


def test_package_covers_its_categories(client, hosp):
    h = hosp["h"]
    _settings(client, h)
    pkg = client.post(f"{API}/packages", json={
        "code": "PKG-APPX", "name": "Appendectomy package", "price": 30000,
        "covered_categories": ["room", "nursing", "procedure"]}, headers=h)
    assert pkg.status_code == 201, pkg.text
    _, adm = _stay(client, hosp)
    aid = adm["id"]
    assert client.post(f"{API}/admissions/{aid}/package", json={"package_id": pkg.json()["id"]},
                       headers=hosp["billing"]).status_code == 201
    assert client.post(f"{API}/admissions/{aid}/package", json={"package_id": pkg.json()["id"]},
                       headers=hosp["billing"]).status_code == 409  # one per stay
    client.post(f"{API}/admissions/{aid}/charges",
                json={"tariff_item_id": hosp["t"]["nurse"]["id"]}, headers=hosp["nurse"])
    client.post(f"{API}/admissions/{aid}/charges",
                json={"tariff_item_id": hosp["t"]["visit"]["id"]}, headers=hosp["nurse"])
    bill = _bill(client, h, aid)
    inc = {ln["category"] for ln in bill["lines"] if ln["included_in_package"]}
    assert inc == {"room", "nursing"}
    assert bill["subtotal"] == 30000 + 500  # package + the visit it does not cover
    # a price change on the master does not touch the stay's frozen price
    body = {**pkg.json(), "price": 99999}
    for k in ("id",):
        body.pop(k)
    assert client.patch(f"{API}/packages/{pkg.json()['id']}", json=body,
                        headers=h).status_code == 200
    assert _bill(client, h, aid)["subtotal"] == 30500
    _discharge(client, h, aid)
    inv = client.post(f"{API}/admissions/{aid}/settle",
                      json={"payments": [{"amount": 30500, "method": "upi"}]}, headers=h)
    assert inv.status_code == 201, inv.text
    items = inv.json()["items"]
    assert any("included in package" in i["description"] and i["line_total"] == 0 for i in items)
    assert inv.json()["status"] == "paid"
    _ledger_ok(client, h, inv.json())


def test_lab_and_pharmacy_post_once(client, hosp):
    h = hosp["h"]
    _settings(client, h)
    p, adm = _stay(client, hosp)
    aid = adm["id"]
    cbc, lft = _lab_test_id(client, h, "CBC"), _lab_test_id(client, h, "LFT")
    order = _lab_order(client, h, p["id"], hosp["br"]["id"], [cbc])
    assert order.status_code == 201, order.text
    # no lab tariff yet: refused, nothing posted
    r = client.post(f"{API}/admissions/{aid}/charges/from-lab",
                    json={"lab_order_id": order.json()["id"]}, headers=hosp["nurse"])
    assert r.status_code == 422 and "No IPD lab tariff" in r.text
    t = client.post(f"{API}/tariff", json={"code": "LB-CBC", "name": "CBC (IPD)",
                                           "category": "lab", "rate": 350,
                                           "lab_test_id": cbc}, headers=h)
    assert t.status_code == 201, t.text
    assert client.post(f"{API}/tariff", json={"code": "LB-CBC2", "name": "CBC again",
                                              "category": "lab", "rate": 1,
                                              "lab_test_id": cbc},
                       headers=h).status_code == 409
    assert client.post(f"{API}/tariff", json={"code": "LB-X", "name": "Not lab",
                                              "category": "service", "rate": 1,
                                              "lab_test_id": lft},
                       headers=h).status_code == 422
    first = client.post(f"{API}/admissions/{aid}/charges/from-lab",
                        json={"lab_order_id": order.json()["id"]}, headers=hosp["nurse"])
    assert first.status_code == 200 and len(first.json()["posted"]) == 1
    again = client.post(f"{API}/admissions/{aid}/charges/from-lab",
                        json={"lab_order_id": order.json()["id"]}, headers=hosp["nurse"])
    assert again.json() == {"posted": [], "skipped": 1}

    # pharmacy: a ward dispense posts at the pharmacy's price; a counter sale cannot
    para = _drug_id_exact(client, h, "Paracetamol")
    client.put("/api/v1/pharmacy/products/" + para, json={"hsn_code": "3004", "gst_rate": 12,
                                                         "schedule": "otc"}, headers=h)
    client.put("/api/v1/pharmacy/settings", json={"default_margin_pct": 25}, headers=h)
    _receive(client, h, hosp["br"]["id"], para, f"M92-{uuid.uuid4().hex[:4]}", 100, cost=2.0)
    disp = _dispense(client, h, [(para, 10)], patient_id=p["id"], branch_id=hosp["br"]["id"])
    assert disp.status_code == 201, disp.text
    mine = client.get("/api/v1/pharmacy/dispenses", params={"patient_id": p["id"]}, headers=h)
    assert [d["id"] for d in mine.json()["items"]] == [disp.json()["id"]]
    ph = client.post(f"{API}/admissions/{aid}/charges/from-pharmacy",
                     json={"dispense_id": disp.json()["id"]}, headers=hosp["nurse"])
    assert ph.status_code == 200, ph.text
    line = ph.json()["posted"][0]
    # 2.00 × 1.25 × 1.12 = 2.80 per unit, GST-inclusive -> 28.00 gross for 10
    assert Decimal(str(line["amount"])) + Decimal(str(line["tax"])) == Decimal("28.00")
    assert client.post(f"{API}/admissions/{aid}/charges/from-pharmacy",
                       json={"dispense_id": disp.json()["id"]},
                       headers=hosp["nurse"]).json()["skipped"] == 1
    sale = client.post("/api/v1/pharmacy/sales", json={
        "branch_id": hosp["br"]["id"], "patient_id": p["id"],
        "items": [{"drug_id": para, "quantity": 2}],
        "payments": [{"amount": 5.6, "method": "cash"}]}, headers=h)
    assert sale.status_code == 201, sale.text
    r = client.post(f"{API}/admissions/{aid}/charges/from-pharmacy",
                    json={"dispense_id": sale.json()["invoice"]["dispense_id"]},
                    headers=hosp["nurse"])
    assert r.status_code == 409
    bill = _bill(client, h, aid)
    assert {ln["category"] for ln in bill["lines"]} >= {"lab", "pharmacy", "room"}


def test_excess_advance_is_refunded_at_settlement(client, hosp):
    h = hosp["h"]
    _settings(client, h)
    _, adm = _stay(client, hosp)
    aid = adm["id"]
    client.post(f"{API}/admissions/{aid}/deposits", json={"amount": 20000, "method": "card"},
                headers=h)
    client.post(f"{API}/admissions/{aid}/deposits", json={"amount": 1000, "method": "cash"},
                headers=h)
    # part of the advance handed back before discharge
    assert client.post(f"{API}/admissions/{aid}/deposits/refund",
                       json={"amount": 999999, "method": "cash"}, headers=h).status_code == 422
    rr = client.post(f"{API}/admissions/{aid}/deposits/refund",
                     json={"amount": 500, "method": "cash"}, headers=h)
    assert rr.status_code == 201 and rr.json()["receipt_number"].startswith("ADR-")
    _discharge(client, h, aid)
    inv = client.post(f"{API}/admissions/{aid}/settle", json={}, headers=h)
    assert inv.status_code == 201, inv.text
    assert inv.json()["status"] == "paid" and inv.json()["total"] == 1500  # one day
    bill = _bill(client, h, aid)
    refunds = [d for d in bill["deposits_list"] if d["kind"] == "refund"]
    # 20500 held, 1500 billed: 500 cash first, then 18500 from card
    assert sorted((d["method"], d["amount"]) for d in refunds) == [
        ("card", 18500.0), ("cash", 500.0), ("cash", 500.0)]
    _ledger_ok(client, h, inv.json())


def test_db_guards_raw_sql(client, hosp):
    h = hosp["h"]
    _settings(client, h)
    _, adm = _stay(client, hosp)
    c = client.post(f"{API}/admissions/{adm['id']}/charges",
                    json={"tariff_item_id": hosp["t"]["visit"]["id"]}, headers=h).json()
    d = client.post(f"{API}/admissions/{adm['id']}/deposits",
                    json={"amount": 100, "method": "cash"}, headers=h).json()
    conn = _app_conn()
    try:
        with conn.cursor() as cur:
            _set_org(cur, hosp["org_id"])
            _expect_blocked(cur, "DELETE FROM ipd_charges WHERE id = %s", (c["id"],),
                            ("permission denied", "never deleted"))
            _expect_blocked(cur, "UPDATE ipd_charges SET amount = 1 WHERE id = %s", (c["id"],),
                            "may only be voided")
            _expect_blocked(cur, "UPDATE ipd_charges SET status = 'void', void_reason = '' "
                            "WHERE id = %s", (c["id"],), "may only be voided")
            _expect_blocked(cur, "UPDATE ipd_deposits SET amount = 1 WHERE id = %s", (d["id"],),
                            ("permission denied", "immutable"))
            _expect_blocked(cur, "DELETE FROM ipd_deposits WHERE id = %s", (d["id"],),
                            ("permission denied", "immutable"))
            _expect_blocked(cur, "INSERT INTO ipd_charges (organization_id, admission_id, "
                            "category, description, quantity, service_date, source) VALUES "
                            "(%s, %s, 'room', 'x', 1, current_date, 'lab')",
                            (hosp["org_id"], adm["id"]), "ck_ipd_charge_ref")
        conn.rollback()
    finally:
        conn.close()


def test_rbac_tenant_isolation_and_reports(client, hosp, org_b):
    h = hosp["h"]
    _settings(client, h)
    _, adm = _stay(client, hosp)
    aid = adm["id"]
    rec, nurse, aud, billing = (hosp["receptionist"], hosp["nurse"], hosp["auditor"],
                                hosp["billing"])
    # tariff and settings: owner/admin only
    for who in (rec, nurse, billing):
        assert client.post(f"{API}/tariff", json={"code": "X1", "name": "X1",
                                                  "category": "service", "rate": 1},
                           headers=who).status_code == 403
        assert client.put(f"{API}/billing/settings", json={"bed_day_rule": "per_24h"},
                          headers=who).status_code == 403
    assert client.get(f"{API}/admissions/{aid}/bill", headers=rec).status_code == 200
    assert client.post(f"{API}/admissions/{aid}/charges",
                       json={"tariff_item_id": hosp["t"]["visit"]["id"]},
                       headers=rec).status_code == 403
    assert client.post(f"{API}/admissions/{aid}/settle", json={},
                       headers=nurse).status_code == 403
    assert client.get(f"{API}/reports/revenue", headers=nurse).status_code == 403
    # the other tenant sees nothing
    hb = _auth(org_b["auth"])
    assert client.get(f"{API}/admissions/{aid}/bill", headers=hb).status_code == 404
    assert client.post(f"{API}/admissions/{aid}/deposits", json={"amount": 1, "method": "cash"},
                       headers=hb).status_code == 404
    assert all(t["code"] not in ("RM-GEN",) for t in
               client.get(f"{API}/tariff", headers=hb).json())

    rev = client.get(f"{API}/reports/revenue", headers=aud)
    assert rev.status_code == 200, rev.text
    body = rev.json()
    assert body["invoices"] >= 2 and body["billed"] > 0
    assert Decimal(str(body["outstanding"])) == (Decimal(str(body["billed"]))
                                                 - Decimal(str(body["credited"]))
                                                 - Decimal(str(body["collected"])))
    assert {c["category"] for c in body["by_category"]} >= {"room"}
    out = client.get(f"{API}/reports/outstanding", headers=aud)
    assert out.status_code == 200
    assert any(r["admission_id"] == aid for r in out.json()["open_stays"])
    work = client.get(f"{API}/billing/admissions", params={"status": "admitted"},
                      headers=billing)
    assert work.status_code == 200 and any(r["admission_id"] == aid for r in work.json())
    assert client.get(f"{API}/billing/room-tariffs", headers=billing).status_code == 200
