"""M9.3 lab commercial: prices, panels, billing an order, reference ranges and
flags, critical acknowledgement, analytics and the analyzer interface."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models_lab import LabReferenceRange
from app.services.lab_commercial import age_years, flag_for, match_range, worse
from app.services.lab_interface import InterfaceError, parse_message
from tests.conftest import _auth, login, register_org

API = "/api/v1"
PW = "Str0ngPassphrase!"


def _member(client, oh, slug, role):
    email = f"{role}@{slug}.example.com"
    assert client.post(f"{API}/members", headers=oh, json={
        "email": email, "full_name": role.title(), "password": PW,
        "role_key": role}).status_code == 201
    return _auth(login(client, email=email, password=PW, slug=slug).json())


def _tid(client, h, code):
    return next(t["id"] for t in client.get(f"{API}/lab/tests", params={"q": code},
                                            headers=h).json() if t["code"] == code)


def _collected_order(client, h, patient, branch, tests):
    o = client.post(f"{API}/lab/orders", headers=h, json={
        "patient_id": patient, "branch_id": branch, "test_ids": tests})
    assert o.status_code == 201, o.text
    s = client.post(f"{API}/lab/orders/{o.json()['id']}/specimens", headers=h,
                    json={"specimen_type": "blood"})
    assert s.status_code == 201, s.text
    return o.json()["id"]


def test_lab_commercial_flow(client):
    slug = "lab-commercial"
    oh = _auth(register_org(client, slug=slug))
    br = client.post(f"{API}/branches", headers=oh, json={"name": "Main", "code": "MAIN"}).json()
    pat = client.post(f"{API}/patients", headers=oh, json={
        "full_name": "Lab Synthetic Female", "phone": "9822200001", "gender": "female",
        "date_of_birth": (date.today() - timedelta(days=365 * 40)).isoformat(),
        "allow_duplicates": True}).json()
    fbs, creat, tsh = (_tid(client, oh, c) for c in ("FBS", "CREAT", "TSH"))
    rec = _member(client, oh, slug, "receptionist")
    nurse = _member(client, oh, slug, "nurse")

    # --- prices: nothing built in; only the owner sets them -----------------------
    rows = {r["code"]: r for r in client.get(f"{API}/lab/prices", headers=oh).json()}
    assert rows["FBS"]["price"] is None and not rows["FBS"]["is_active"]
    assert client.put(f"{API}/lab/prices/{fbs}", headers=rec,
                      json={"price": 150}).status_code == 403
    order1 = _collected_order(client, oh, pat["id"], br["id"], [fbs, creat, tsh])
    unpriced = client.post(f"{API}/lab/orders/{order1}/invoice", headers=rec, json={})
    assert unpriced.status_code == 422 and "FBS" in unpriced.json()["detail"]
    for t, price in ((fbs, 150), (creat, 200), (tsh, 400)):
        r = client.put(f"{API}/lab/prices/{t}", headers=oh, json={"price": price})
        assert r.status_code == 200 and r.json()["price"] == price
    assert client.put(f"{API}/lab/prices/{tsh}", headers=oh,
                      json={"price": 400, "gst_rate": 7}).status_code == 422
    panel = client.post(f"{API}/lab/panels", headers=oh, json={
        "code": "rft", "name": "Sugar + kidney", "price": 300, "test_ids": [fbs, creat]})
    assert panel.status_code == 201 and panel.json()["code"] == "RFT"
    assert client.post(f"{API}/lab/panels", headers=oh, json={
        "code": "X", "name": "One", "price": 1, "test_ids": [fbs, fbs]}).status_code == 422

    # --- billing the order: panel line + priced test; once; idempotent ------------
    key = {"Idempotency-Key": f"labbill-{uuid.uuid4()}"}
    bill = client.post(f"{API}/lab/orders/{order1}/invoice", headers={**rec, **key},
                       json={"panel_ids": [panel.json()["id"]]})
    assert bill.status_code == 201, bill.text
    assert bill.json()["total"] == 700 and bill.json()["status"] == "issued"
    replay = client.post(f"{API}/lab/orders/{order1}/invoice", headers={**rec, **key},
                         json={"panel_ids": [panel.json()["id"]]})
    assert replay.json()["invoice_id"] == bill.json()["invoice_id"]
    assert client.post(f"{API}/lab/orders/{order1}/invoice", headers=rec,
                       json={}).status_code == 409
    inv = client.get(f"{API}/billing/invoices/{bill.json()['invoice_id']}", headers=oh).json()
    assert [i["description"] for i in inv["items"]] == ["Sugar + kidney (panel)",
                                                       "Thyroid Stimulating Hormone"]
    paid = client.post(f"{API}/billing/invoices/{inv['id']}/payments", headers=oh,
                       json={"amount": 700, "method": "upi"})
    assert paid.status_code in (200, 201), paid.text
    assert client.get(f"{API}/lab/orders/{order1}/invoice",
                      headers=oh).json()["status"] == "paid"

    # --- reference ranges and flags ---------------------------------------------
    r1 = client.post(f"{API}/lab/reference-ranges", headers=oh, json={
        "test_id": fbs, "low": 70, "high": 100, "critical_low": 40, "critical_high": 400})
    assert r1.status_code == 201, r1.text
    assert client.post(f"{API}/lab/reference-ranges", headers=oh, json={
        "test_id": fbs, "age_min_years": 18, "low": 60, "high": 90}).status_code == 409
    assert client.post(f"{API}/lab/reference-ranges", headers=oh, json={
        "test_id": creat, "sex": "female", "low": 0.5, "high": 1.1}).status_code == 201
    assert client.post(f"{API}/lab/reference-ranges", headers=oh, json={
        "test_id": creat, "sex": "male", "low": 0.7, "high": 1.3}).status_code == 201
    assert client.post(f"{API}/lab/reference-ranges", headers=oh, json={
        "test_id": tsh, "low": 5, "high": 1}).status_code == 422

    imp = client.post(f"{API}/lab/orders/{order1}/results", headers=oh, json={"results": [
        {"test_id": fbs, "value_numeric": 450},
        {"test_id": creat, "value_numeric": 1.2},
        {"test_id": tsh, "value_numeric": 2.1, "flag": "abnormal"}]})
    assert imp.status_code == 201, imp.text
    res = {r["test_id"]: r for r in imp.json()["results"]}
    assert res[fbs]["flag"] == "critical" and res[fbs]["reference_range"] == "70 - 100"
    assert res[creat]["flag"] == "high" and res[creat]["reference_range"] == "0.5 - 1.1"
    assert res[tsh]["flag"] == "abnormal" and res[tsh]["reference_range"] == "0.4-4.0"

    # --- critical results: listed until acknowledged ---------------------------------
    crit = client.get(f"{API}/lab/critical", headers=nurse).json()
    assert [c["test_code"] for c in crit] == ["FBS"]
    assert client.post(f"{API}/lab/results/{res[creat]['id']}/acknowledge", headers=nurse,
                       json={"communicated_to": "Dr On Call"}).status_code == 409
    assert client.post(f"{API}/lab/results/{res[fbs]['id']}/acknowledge", headers=rec,
                       json={"communicated_to": "Dr On Call"}).status_code == 403
    ack = client.post(f"{API}/lab/results/{res[fbs]['id']}/acknowledge", headers=nurse,
                      json={"communicated_to": "Dr On Call (phone)", "note": "read back"})
    assert ack.status_code == 201 and ack.json()["communicated_to"] == "Dr On Call (phone)"
    assert client.post(f"{API}/lab/results/{res[fbs]['id']}/acknowledge", headers=nurse,
                       json={"communicated_to": "x y"}).status_code == 409
    assert client.get(f"{API}/lab/critical", headers=nurse).json() == []
    assert len(client.get(f"{API}/lab/critical", params={"state": "all"},
                          headers=nurse).json()) == 1

    # --- analyzer interface: HL7 ORU^R01 and ASTM ---------------------------------
    order2 = _collected_order(client, oh, pat["id"], br["id"], [fbs, tsh])
    hl7 = "\r".join([
        "MSH|^~\\&|ANALYZER|LAB|HMS|CLINIC|20261227101500||ORU^R01|MSG0001|P|2.5.1",
        f"PID|1||{pat['uhid']}",
        f"OBR|1|{order2}||PANEL",
        "OBX|1|NM|FBS^Fasting Blood Sugar||35|mg/dL|70-100|LL|||F",
        "OBX|2|NM|TSH^TSH||3.2|mIU/L|0.4-4.0|N|||F",
        "OBX|3|NM|TSH^TSH||9.9|mIU/L|0.4-4.0|H|||D"])
    m = client.post(f"{API}/lab/interface/messages", headers={**oh,
                    "Content-Type": "text/plain"}, content=hl7)
    assert m.status_code == 201, m.text
    assert m.json()["imported"] == 2 and m.json()["message_control_id"] == "MSG0001"
    again = client.post(f"{API}/lab/interface/messages", headers={**oh,
                        "Content-Type": "text/plain"}, content=hl7)
    assert again.status_code == 201  # same control id: replay, no duplicate
    o2 = client.get(f"{API}/lab/orders/{order2}", headers=oh).json()
    assert {r["flag"] for r in o2["results"]} == {"critical", "normal"}
    for bad, why in (("hello", "unrecognised"),
                     (hl7.replace("FBS^", "NOPE^"), "unknown test code")):
        r = client.post(f"{API}/lab/interface/messages", headers={**oh,
                        "Content-Type": "text/plain"}, content=bad)
        assert r.status_code == 422 and why in r.json()["detail"]

    order3 = _collected_order(client, oh, pat["id"], br["id"], [creat])
    astm = "\n".join(["H|\\^&|ASTM001|||ANALYZER", "P|1", f"O|1|{order3}||^^^CREAT",
                      "R|1|^^^CREAT|0.9|mg/dL||N||F", "L|1|N"])
    a = client.post(f"{API}/lab/interface/messages", headers={**oh,
                    "Content-Type": "text/plain"}, content=astm)
    assert a.status_code == 201, a.text
    assert a.json()["imported"] == 1 and a.json()["order_status"] == "in_progress"

    # --- analytics ------------------------------------------------------------------
    today = date.today().isoformat()
    an = client.get(f"{API}/lab/reports/analytics", headers=oh,
                    params={"from": today, "to": today}).json()
    assert an["orders"] == 3 and an["lab_invoices"] == 1 and an["lab_revenue"] == 700
    assert an["critical_results"] == 2 and an["critical_unacknowledged"] == 1
    assert {(t["code"], t["count"]) for t in an["top_tests"]} == {
        ("FBS", 2), ("TSH", 2), ("CREAT", 2)}
    assert client.get(f"{API}/lab/reports/analytics", headers=rec,
                      params={"from": today, "to": today}).status_code == 403


def _rng(**kw):
    base = dict(sex="any", age_min_years=0, age_max_years=150, low=None, high=None,
                critical_low=None, critical_high=None, is_active=True, ref_text="")
    base.update(kw)
    return LabReferenceRange(**base)


def test_range_matching_and_flags():
    anyr = _rng(low=Decimal("70"), high=Decimal("100"))
    fem = _rng(sex="female", low=Decimal("60"), high=Decimal("90"))
    child = _rng(age_min_years=0, age_max_years=12, low=Decimal("50"), high=Decimal("80"))
    assert match_range([anyr, fem], "female", 30) is fem
    assert match_range([anyr, fem], "male", 30) is anyr
    assert match_range([anyr, child], "male", 8) is child
    assert match_range([child], "male", None) is None
    assert match_range([anyr], "male", None) is anyr
    crit = _rng(low=Decimal("70"), high=Decimal("100"), critical_high=Decimal("400"))
    assert [flag_for(v, crit) for v in (65, 85, 120, 401)] == ["low", "normal", "high",
                                                               "critical"]
    assert flag_for(None, crit) == "normal" and flag_for(50, None) == "normal"
    assert worse("abnormal", "normal") == "abnormal" and worse("high", "critical") == "critical"
    assert age_years(date(2000, 6, 15), date(2026, 6, 14)) == 25
    assert age_years(None, date.today()) is None


@pytest.mark.parametrize("text,err", [
    ("MSH|^~\\&|A|B|C|D|1||ADT^A01|X|P|2.5", r"only ORU\^R01"),
    ("MSH|^~\\&|A|B|C|D|1||ORU^R01|X|P|2.5\rOBX|1|NM|FBS||5", "OBX before OBR"),
    ("MSH|^~\\&|A|B|C|D|1||ORU^R01|X|P|2.5\rOBR|1|not-a-uuid", "not a lab order id"),
    (f"MSH|^~\\&|A|B|C|D|1||ORU^R01|X|P|2.5\rOBR|1|{uuid.uuid4()}", "no OBX"),
    (f"MSH|^~\\&|A|B|C|D|1||ORU^R01|X|P|2.5\rOBR|1|{uuid.uuid4()}\rOBX|1|NM|FBS||5||x|ZZ",
     "unknown abnormal flag"),
    ("H|\\^&|1\nR|1|^^^FBS|5", "R record before O"),
    (f"H|\\^&|1\nO|1|{uuid.uuid4()}", "no R records"),
])
def test_interface_rejects(text, err):
    with pytest.raises(InterfaceError, match=err):
        parse_message(text)


def test_interface_reads_text_values_and_frames():
    oid = uuid.uuid4()
    m = parse_message(f"1H|\\^&|C9\n2O|1|{oid}\n3R|1|^^^HIV|Non-reactive|||N||F")
    assert m.order_id == oid and m.control_id == "C9"
    assert m.results[0].value_text == "Non-reactive" and m.results[0].value_numeric is None
