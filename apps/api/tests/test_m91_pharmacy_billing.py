"""M9.1 pharmacy commercial module.

Proves the acceptance criteria in MODULE_COMPLETION_MATRIX.md §7:
- masters: suppliers, product tax data, settings
- purchasing: purchase order → GRN creates priced batches
- sales: GST-inclusive pricing with the MRP cap, one transaction from stock to
  invoice to payments, walk-in and patient sales, split payments
- safety: no negative stock, no second bill per dispense, idempotent retries,
  discount limits with approval, scheduled drugs need a prescription,
  prescription quantity caps
- returns: credit notes, restock or damaged, refunds; the ledger invariant
  ``balance = total − credited − paid`` holds after every step
- reports: sales, HSN, purchases, profit, stock alerts, draft schedule register
- RBAC and tenant isolation
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from tests.conftest import _auth, login, register_org
from tests.test_m3_clinical_billing import _app_conn, _expect_blocked, _patient, _set_org
from tests.test_m5_pharmacy_lab import _drug_id_exact

API = "/api/v1/pharmacy"


def _key() -> str:
    return f"m91-{uuid.uuid4()}"


def _exp(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _member(client, owner_h, slug, role):
    email = f"{role}.{uuid.uuid4().hex[:6]}@{slug}.example.com"
    r = client.post("/api/v1/members", json={
        "email": email, "full_name": role.title(), "password": "Str0ngPassphrase!",
        "role_key": role}, headers=owner_h)
    assert r.status_code == 201, r.text
    resp = login(client, email=email, password="Str0ngPassphrase!", slug=slug)
    assert resp.status_code == 200, resp.text
    return _auth(resp.json())


@pytest.fixture(scope="module")
def ph(client):
    """A fresh clinic with a branch, products, a supplier and received stock."""
    slug = f"m91-{uuid.uuid4().hex[:8]}"
    org = register_org(client, slug=slug)
    h = _auth(org)
    br = client.post("/api/v1/branches", json={"name": "Main", "code": "MAIN"}, headers=h).json()
    br2 = client.post("/api/v1/branches", json={"name": "Second", "code": "SEC"},
                      headers=h).json()
    drugs = {n: _drug_id_exact(client, h, n)
             for n in ("Paracetamol", "Amoxicillin", "Ibuprofen", "Cetirizine", "Azithromycin")}
    for name, (hsn, gst, sched) in {
        "Paracetamol": ("3004", 12, "otc"), "Amoxicillin": ("30041010", 12, "h"),
        "Ibuprofen": ("3004", 12, "otc"), "Cetirizine": ("3004", 5, "otc"),
        "Azithromycin": ("3004", 12, "h1"),
    }.items():
        r = client.put(f"{API}/products/{drugs[name]}", json={
            "hsn_code": hsn, "gst_rate": gst, "schedule": sched, "reorder_level": 10}, headers=h)
        assert r.status_code == 200, r.text
    sup = client.post(f"{API}/suppliers", json={
        "name": "Synthetic Pharma Distributors", "gstin": "27AAAPL1234C1Z5",
        "drug_licence_no": "MH-DEMO-0001"}, headers=h)
    assert sup.status_code == 201, sup.text
    return {"slug": slug, "h": h, "org_id": org["organization"]["id"], "br": br, "br2": br2,
            "drugs": drugs, "supplier": sup.json()}


def _grn(client, ph, lines, *, branch=None, po=None, key=None):
    body = {"branch_id": (branch or ph["br"])["id"], "supplier_id": ph["supplier"]["id"],
            "supplier_invoice_no": "SUP-INV-1", "items": lines}
    if po:
        body["purchase_order_id"] = po
    headers = {**ph["h"], **({"Idempotency-Key": key} if key else {})}
    return client.post(f"{API}/grns", json=body, headers=headers)


def _line(drug, batch, qty, *, rate=8.0, mrp=0.0, sp=0.0, gst=12, days=200, free=0,
          barcode="", poi=None):
    d = {"drug_id": drug, "batch_number": batch, "expiry_date": _exp(days), "quantity": qty,
         "free_quantity": free, "purchase_rate": rate, "gst_rate": gst, "mrp": mrp,
         "selling_price": sp, "barcode": barcode}
    if poi:
        d["purchase_order_item_id"] = poi
    return d


def _sale(client, ph, items, *, headers=None, **kw):
    body = {"branch_id": ph["br"]["id"],
            "items": [{"drug_id": d, "quantity": q, **({"batch_id": b} if b else {})}
                      for d, q, b in items]}
    body.update(kw)
    return client.post(f"{API}/sales", json=body, headers=headers or ph["h"])


def _batch(client, h, batch_id):
    rows = client.get("/api/v1/pharmacy/stock/batches", params={"limit": 200}, headers=h).json()
    return next(b for b in rows["items"] if b["id"] == batch_id)


def _ledger_ok(client, h, invoice_id):
    inv = client.get(f"/api/v1/billing/invoices/{invoice_id}", headers=h).json()
    ledger = client.get(f"/api/v1/billing/invoices/{invoice_id}/ledger", headers=h).json()
    bal = round(sum(e["amount"] if e["direction"] == "debit" else -e["amount"]
                    for e in ledger), 2)
    expected = round(inv["total"] - inv["credited_total"] - inv["amount_paid"], 2)
    assert bal == expected, (bal, expected, ledger)
    return inv


# --- masters -----------------------------------------------------------------------------
def test_settings_defaults_then_saved(client, ph):
    h = ph["h"]
    s = client.get(f"{API}/settings", headers=h).json()
    assert s["configured"] is False and s["default_margin_pct"] == 0 and s["max_discount_pct"] == 0
    r = client.put(f"{API}/settings", json={"default_margin_pct": 20, "max_discount_pct": 10,
                                            "round_to_rupee": False,
                                            "require_rx_for_scheduled": True}, headers=h)
    assert r.status_code == 200 and r.json()["configured"] is True
    assert client.put(f"{API}/settings", json={"max_discount_pct": 150}, headers=h
                      ).status_code == 422


def test_product_validation(client, ph):
    d = ph["drugs"]["Paracetamol"]
    for bad in ({"gst_rate": 7}, {"hsn_code": "30A4"}, {"schedule": "q"}):
        assert client.put(f"{API}/products/{d}", json={**{"gst_rate": 12}, **bad},
                          headers=ph["h"]).status_code == 422
    assert client.put(f"{API}/products/{uuid.uuid4()}", json={}, headers=ph["h"]
                      ).status_code == 404


def test_supplier_rules(client, ph):
    h = ph["h"]
    dup = client.post(f"{API}/suppliers", json={"name": "synthetic pharma distributors"},
                      headers=h)
    assert dup.status_code == 409
    assert client.post(f"{API}/suppliers", json={"name": "Bad GST", "gstin": "27XYZ"},
                       headers=h).status_code == 422
    s2 = client.post(f"{API}/suppliers", json={"name": "Second Supplier"}, headers=h).json()
    off = client.patch(f"{API}/suppliers/{s2['id']}", json={"status": "inactive"}, headers=h)
    assert off.json()["status"] == "inactive"
    names = [s["name"] for s in client.get(f"{API}/suppliers", headers=h).json()]
    assert "Second Supplier" not in names


# --- purchasing --------------------------------------------------------------------------
def test_purchase_order_and_goods_receipt(client, ph):
    h, d = ph["h"], ph["drugs"]
    po = client.post(f"{API}/purchase-orders", json={
        "branch_id": ph["br"]["id"], "supplier_id": ph["supplier"]["id"],
        "items": [{"drug_id": d["Paracetamol"], "quantity": 100, "rate": 1.0, "gst_rate": 12},
                  {"drug_id": d["Cetirizine"], "quantity": 50, "rate": 2.0, "gst_rate": 5}]},
        headers=h)
    assert po.status_code == 201, po.text
    po = po.json()
    assert po["status"] == "draft" and po["po_number"].startswith("PO-")
    assert po["estimated_total"] == 112.0 + 105.0
    # a draft PO cannot be received
    early = _grn(client, ph, [_line(d["Paracetamol"], "PO-EARLY", 10)], po=po["id"])
    assert early.status_code == 409
    assert client.post(f"{API}/purchase-orders/{po['id']}/order", headers=h).json()[
        "status"] == "ordered"
    para_item = next(i for i in po["items"] if i["drug_id"] == d["Paracetamol"])
    cet_item = next(i for i in po["items"] if i["drug_id"] == d["Cetirizine"])
    g1 = _grn(client, ph, [_line(d["Paracetamol"], "PARA-A", 100, rate=1.0, mrp=2.24, sp=2.24,
                                 gst=12, days=400, barcode="8901234567890",
                                 poi=para_item["id"])], po=po["id"])
    assert g1.status_code == 201, g1.text
    assert client.get(f"{API}/purchase-orders/{po['id']}", headers=h).json()["status"] == "partial"
    g2 = _grn(client, ph, [_line(d["Cetirizine"], "CET-A", 50, rate=2.0, mrp=5.25, gst=5,
                                 free=10, days=30, poi=cet_item["id"])], po=po["id"])
    assert g2.status_code == 201, g2.text
    grn = g2.json()
    assert grn["taxable_total"] == 100.0 and grn["tax_total"] == 5.0 and grn["total"] == 105.0
    assert client.get(f"{API}/purchase-orders/{po['id']}", headers=h).json()["status"] == "received"
    cet = _batch(client, h, grn["items"][0]["batch_id"])
    assert cet["quantity_on_hand"] == 60  # 50 + 10 free
    assert float(cet["unit_cost"]) == round(100 / 60, 2)  # free goods lower the unit cost
    # guards
    assert _grn(client, ph, [_line(d["Ibuprofen"], "OLD-1", 5, days=-1)]).status_code == 422
    assert _grn(client, ph, [_line(d["Ibuprofen"], "MRPX", 5, mrp=10, sp=11)]).status_code == 422
    assert _grn(client, ph, [_line(d["Paracetamol"], "PARA-A", 5)]).status_code == 409  # dup
    # cannot cancel a received PO
    assert client.post(f"{API}/purchase-orders/{po['id']}/cancel", headers=h).status_code == 409


def test_grn_is_retry_safe_and_immutable(client, ph):
    key = _key()
    line = [_line(ph["drugs"]["Ibuprofen"], "IBU-A", 40, rate=3.0, mrp=6.72, gst=12)]
    first = _grn(client, ph, line, key=key)
    again = _grn(client, ph, line, key=key)
    assert first.status_code == 201 and again.json()["id"] == first.json()["id"]
    conn = _app_conn()
    try:
        cur = conn.cursor()
        _set_org(cur, ph["org_id"])
        _expect_blocked(cur, "UPDATE goods_receipts SET notes = 'x' WHERE id = %s",
                        (first.json()["id"],), ("permission denied", "immutable"))
    finally:
        conn.rollback()
        conn.close()


# --- sales -------------------------------------------------------------------------------
def test_walk_in_sale_gst_inclusive_and_transactional(client, ph):
    h, d = ph["h"], ph["drugs"]
    para = next(b for b in client.get("/api/v1/pharmacy/stock/batches",
                                      params={"drug_id": d["Paracetamol"]}, headers=h
                                      ).json()["items"] if b["batch_number"] == "PARA-A")
    before = para["quantity_on_hand"]
    key = _key()
    r = _sale(client, ph, [(d["Paracetamol"], 10, None)], customer_name="Walk-in Ramesh",
              payments=[{"method": "upi", "amount": 22.4}],
              headers={**h, "Idempotency-Key": key})
    assert r.status_code == 201, r.text
    sale = r.json()
    inv = sale["invoice"]
    # 10 × ₹2.24 (incl. 12% GST) = ₹22.40 → taxable ₹20.00 + GST ₹2.40
    assert inv["invoice_kind"] == "pharmacy" and inv["prices_include_tax"] is True
    assert inv["total"] == 22.4 and inv["tax_total"] == 2.4 and inv["status"] == "paid"
    assert inv["patient_id"] is None and inv["customer_name"] == "Walk-in Ramesh"
    line = sale["lines"][0]
    assert (line["taxable"], line["cgst"], line["sgst"], line["hsn_code"]) == (20.0, 1.2, 1.2,
                                                                               "3004")
    assert line["batch_number"] == "PARA-A" and line["mrp"] == 2.24
    assert sale["gst_summary"] == [{"rate": 12.0, "taxable": 20.0, "cgst": 1.2, "sgst": 1.2}]
    assert _batch(client, h, para["id"])["quantity_on_hand"] == before - 10
    _ledger_ok(client, h, inv["id"])
    # retry: same invoice, stock not taken twice
    again = _sale(client, ph, [(d["Paracetamol"], 10, None)], customer_name="Walk-in Ramesh",
                  payments=[{"method": "upi", "amount": 22.4}],
                  headers={**h, "Idempotency-Key": key})
    assert again.json()["invoice"]["id"] == inv["id"]
    assert _batch(client, h, para["id"])["quantity_on_hand"] == before - 10
    # the dispense can never be billed twice (DB unique index)
    conn = _app_conn()
    try:
        cur = conn.cursor()
        _set_org(cur, ph["org_id"])
        _expect_blocked(cur, (
            "INSERT INTO invoices (organization_id, branch_id, invoice_number, invoice_kind,"
            " customer_name, dispense_id) SELECT organization_id, branch_id, 'DUP-1', 'pharmacy',"
            " 'x', dispense_id FROM invoices WHERE id = %s"), (inv["id"],), "uq_inv_dispense")
    finally:
        conn.rollback()
        conn.close()


def test_walk_in_must_pay_in_full_patient_may_take_credit(client, ph):
    h, d = ph["h"], ph["drugs"]
    short = _sale(client, ph, [(d["Paracetamol"], 1, None)], customer_name="Walk-in",
                  payments=[{"method": "cash", "amount": 1.0}])
    assert short.status_code == 422
    over = _sale(client, ph, [(d["Paracetamol"], 1, None)], customer_name="Walk-in",
                 payments=[{"method": "cash", "amount": 5}])
    assert over.status_code == 422
    p = _patient(client, h, name="Credit Patient")
    credit = _sale(client, ph, [(d["Paracetamol"], 5, None)], patient_id=p["id"],
                   payments=[{"method": "cash", "amount": 5.0}, {"method": "card", "amount": 2}])
    assert credit.status_code == 201, credit.text
    inv = credit.json()["invoice"]
    assert inv["status"] == "issued" and inv["amount_paid"] == 7.0 and inv["total"] == 11.2
    assert credit.json()["balance_due"] == 4.2
    # the balance is collected later through ordinary billing
    pay = client.post(f"/api/v1/billing/invoices/{inv['id']}/payments",
                      json={"amount": 4.2, "method": "cash"}, headers=h)
    assert pay.status_code == 201
    assert client.post(f"/api/v1/billing/payments/{pay.json()['id']}/confirm",
                       headers=h).status_code in (200, 409)
    assert _ledger_ok(client, h, inv["id"])["status"] in ("paid", "issued")


def test_no_negative_stock_and_scanned_batch_rules(client, ph):
    h, d = ph["h"], ph["drugs"]
    # 'lookup' by barcode finds the batch and its price
    lk = client.get(f"{API}/lookup", params={"code": "8901234567890"}, headers=h)
    assert lk.status_code == 200, lk.text
    lk = lk.json()
    assert lk["product"]["generic_name"].startswith("Paracetamol")
    batch_id = lk["matched_batch_id"]
    assert next(b for b in lk["batches"] if b["batch_id"] == batch_id)["unit_price"] == 2.24
    assert client.get(f"{API}/lookup", params={"code": "nope"}, headers=h).status_code == 404
    on_hand = _batch(client, h, batch_id)["quantity_on_hand"]
    too_many = _sale(client, ph, [(d["Paracetamol"], on_hand + 1, batch_id)],
                     customer_name="X", payments=[{"method": "cash", "amount": 1}])
    assert too_many.status_code == 409
    assert _batch(client, h, batch_id)["quantity_on_hand"] == on_hand  # nothing taken
    wrong_branch = _sale(client, ph, [(d["Paracetamol"], 1, batch_id)], customer_name="X",
                         payments=[{"method": "cash", "amount": 2.24}],
                         branch_id=ph["br2"]["id"])
    assert wrong_branch.status_code == 422
    no_stock = _sale(client, ph, [(d["Paracetamol"], 1, None)], customer_name="X",
                     payments=[{"method": "cash", "amount": 2.24}], branch_id=ph["br2"]["id"])
    assert no_stock.status_code == 409


def test_pricing_mrp_cap_margin_and_unpriced(client, ph):
    h, d = ph["h"], ph["drugs"]
    # IBU-A: no selling price, cost ₹3, MRP ₹6.72; the clinic's 20% margin wins over
    # the MRP: 3 × 1.20 × 1.12 = ₹4.03 (below the MRP ceiling)
    p1 = _sale(client, ph, [(d["Ibuprofen"], 1, None)], customer_name="M",
               payments=[{"method": "cash", "amount": 4.03}])
    assert p1.status_code == 201, p1.text
    assert p1.json()["lines"][0]["unit_price"] == 4.03
    # a batch with cost only: margin 20% (settings) → 5 × 1.20 × 1.12 = 6.72
    g = _grn(client, ph, [_line(d["Ibuprofen"], "IBU-COST", 5, rate=5.0, mrp=0, gst=12)],
             branch=ph["br2"]).json()
    s = _sale(client, ph, [(d["Ibuprofen"], 1, g["items"][0]["batch_id"])], customer_name="M",
              branch_id=ph["br2"]["id"], payments=[{"method": "cash", "amount": 6.72}])
    assert s.status_code == 201, s.text
    # margin pushing above MRP is capped at the MRP
    g2 = _grn(client, ph, [_line(d["Ibuprofen"], "IBU-CAP", 5, rate=5.0, mrp=6.0, gst=12)],
              branch=ph["br2"]).json()
    s2 = _sale(client, ph, [(d["Ibuprofen"], 1, g2["items"][0]["batch_id"])], customer_name="M",
               branch_id=ph["br2"]["id"], payments=[{"method": "cash", "amount": 6.0}])
    assert s2.status_code == 201 and s2.json()["lines"][0]["unit_price"] == 6.0
    # no price source at all (margin 0, no MRP, no selling price) → refused, stock untouched
    client.put(f"{API}/settings", json={"default_margin_pct": 0, "max_discount_pct": 10},
               headers=h)
    g3 = _grn(client, ph, [_line(d["Ibuprofen"], "IBU-NOPRICE", 5, rate=5.0, mrp=0)],
              branch=ph["br2"]).json()
    bid = g3["items"][0]["batch_id"]
    s3 = _sale(client, ph, [(d["Ibuprofen"], 1, bid)], customer_name="M",
               branch_id=ph["br2"]["id"], payments=[{"method": "cash", "amount": 1}])
    assert s3.status_code == 422 and "No price" in s3.json()["detail"]
    assert _batch(client, h, bid)["quantity_on_hand"] == 5


def test_discount_limit_needs_approval(client, ph):
    h, d = ph["h"], ph["drugs"]
    pharmacist = _member(client, h, ph["slug"], "pharmacist")
    # limit 10%: ₹2.24 × 10 = ₹22.40; ₹4 off is 17.9% → refused for a pharmacist
    over = _sale(client, ph, [(d["Paracetamol"], 10, None)], customer_name="Disc",
                 discount=4, payments=[{"method": "cash", "amount": 18.4}], headers=pharmacist)
    assert over.status_code == 403
    ok = _sale(client, ph, [(d["Paracetamol"], 10, None)], customer_name="Disc",
               discount=2, payments=[{"method": "cash", "amount": 20.4}], headers=pharmacist)
    assert ok.status_code == 201, ok.text
    inv = ok.json()["invoice"]
    # discount comes off the inclusive amount; GST recomputed on what is left
    assert inv["total"] == 20.4 and inv["discount"] == 2.0 and inv["tax_total"] == 2.19
    assert inv["subtotal"] - inv["discount"] + inv["tax_total"] == pytest.approx(inv["total"])
    # the owner holds the discount approval permission
    owner = _sale(client, ph, [(d["Paracetamol"], 10, None)], customer_name="Disc",
                  discount=4, payments=[{"method": "cash", "amount": 18.4}])
    assert owner.status_code == 201


def test_scheduled_drugs_need_a_signed_prescription_with_caps(client, ph):
    h, d = ph["h"], ph["drugs"]
    _grn(client, ph, [_line(d["Amoxicillin"], "AMX-A", 50, rate=4, mrp=9.0, gst=12)])
    otc = _sale(client, ph, [(d["Amoxicillin"], 5, None)], customer_name="No Rx",
                payments=[{"method": "cash", "amount": 45}])
    assert otc.status_code == 422 and "prescription" in otc.json()["detail"]
    p = _patient(client, h, name="Rx Sale Patient")
    rx = client.post("/api/v1/prescriptions", json={
        "patient_id": p["id"], "diagnosis_text": "Tonsillitis",
        "items": [{"drug_id": d["Amoxicillin"], "dose": "500 mg", "route": "oral",
                   "frequency": "TDS", "duration_days": 5, "dispense_quantity": 15}]},
        headers=h).json()
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/sign",
                       json={"acknowledge_allergies": False}, headers=h).status_code == 200
    sale = _sale(client, ph, [(d["Amoxicillin"], 10, None)], prescription_id=rx["id"],
                 payments=[{"method": "cash", "amount": 90}])
    assert sale.status_code == 201, sale.text
    assert sale.json()["patient_name"] == "Rx Sale Patient"
    assert sale.json()["prescription_id"] == rx["id"]
    # 10 sold, cap 15: 6 more is over the prescription
    over = _sale(client, ph, [(d["Amoxicillin"], 6, None)], prescription_id=rx["id"],
                 payments=[{"method": "cash", "amount": 54}])
    assert over.status_code == 409
    off = _sale(client, ph, [(d["Paracetamol"], 1, None)], prescription_id=rx["id"],
                payments=[{"method": "cash", "amount": 2.24}])
    assert off.status_code == 422


# --- returns -----------------------------------------------------------------------------
def test_partial_returns_refunds_and_cancel(client, ph):
    h, d = ph["h"], ph["drugs"]
    p = _patient(client, h, name="Return Patient")
    sale = _sale(client, ph, [(d["Paracetamol"], 9, None), (d["Ibuprofen"], 2, None)],
                 patient_id=p["id"],
                 payments=[{"method": "cash", "amount": 10.0}, {"method": "upi", "amount": 23.6}])
    assert sale.status_code == 201, sale.text
    sale = sale.json()
    inv_id = sale["invoice"]["id"]
    assert sale["invoice"]["total"] == 33.6  # 9×2.24 + 2×6.72
    para_line = next(ln for ln in sale["lines"] if ln["generic_name"].startswith("Paracetamol"))
    ibu_line = next(ln for ln in sale["lines"] if ln["generic_name"].startswith("Ibuprofen"))
    stock_before = _batch(client, h, para_line["batch_id"])["quantity_on_hand"]
    key = _key()
    ret = client.post(f"{API}/sales/{inv_id}/returns", json={
        "items": [{"invoice_item_id": para_line["invoice_item_id"], "quantity": 4}],
        "reason": "Patient stopped course"}, headers={**h, "Idempotency-Key": key})
    assert ret.status_code == 201, ret.text
    out = ret.json()
    cn = out["credit_notes"][0]
    assert cn["cn_number"].startswith("CN-")
    assert cn["total"] == 8.96 and cn["refunded_amount"] == 8.96
    assert cn["refund_method"] == "cash"  # cash is refunded first
    assert out["invoice"]["credited_total"] == 8.96 and out["invoice"]["amount_paid"] == 24.64
    assert out["invoice"]["status"] == "paid"
    assert _batch(client, h, para_line["batch_id"])["quantity_on_hand"] == stock_before + 4
    _ledger_ok(client, h, inv_id)
    again = client.post(f"{API}/sales/{inv_id}/returns", json={
        "items": [{"invoice_item_id": para_line["invoice_item_id"], "quantity": 4}],
        "reason": "Patient stopped course"}, headers={**h, "Idempotency-Key": key})
    assert len(again.json()["credit_notes"]) == 1  # retry: no second credit note
    over = client.post(f"{API}/sales/{inv_id}/returns", json={
        "items": [{"invoice_item_id": para_line["invoice_item_id"], "quantity": 6}],
        "reason": "Too many"}, headers=h)
    assert over.status_code == 422
    # damaged return: credited, but the stock does not come back
    ibu_stock = _batch(client, h, ibu_line["batch_id"])["quantity_on_hand"]
    dmg = client.post(f"{API}/sales/{inv_id}/returns", json={
        "items": [{"invoice_item_id": ibu_line["invoice_item_id"], "quantity": 1,
                   "restock": False}], "reason": "Strip damaged"}, headers=h)
    assert dmg.status_code == 201
    assert dmg.json()["credit_notes"][-1]["items"][0]["restocked"] is False
    assert _batch(client, h, ibu_line["batch_id"])["quantity_on_hand"] == ibu_stock
    # cancel the rest: everything credited, everything refunded, exact to the paisa
    c = client.post(f"{API}/sales/{inv_id}/cancel", json={"reason": "Bill cancelled"},
                    headers=h)
    assert c.status_code == 200, c.text
    final = c.json()["invoice"]
    assert final["credited_total"] == final["total"] == 33.6
    assert final["amount_paid"] == 0
    assert sum(n["total"] for n in c.json()["credit_notes"]) == pytest.approx(33.6)
    _ledger_ok(client, h, inv_id)
    assert client.post(f"{API}/sales/{inv_id}/cancel", json={"reason": "Again"},
                       headers=h).status_code == 409


def test_paisa_exact_partial_returns(client, ph):
    """Three single-unit returns of a 3-unit line at ₹1.75 inclusive (5% GST):
    the credit notes add up to the line total exactly."""
    h, d = ph["h"], ph["drugs"]
    g = _grn(client, ph, [_line(d["Cetirizine"], "CET-PAISA", 10, rate=1.0, mrp=1.75, gst=5)]
             ).json()
    bid = g["items"][0]["batch_id"]
    sale = _sale(client, ph, [(d["Cetirizine"], 3, bid)], customer_name="Paisa",
                 discount=0.01, payments=[{"method": "cash", "amount": 5.24}]).json()
    line = sale["lines"][0]
    for _ in range(3):
        r = client.post(f"{API}/sales/{sale['invoice']['id']}/returns", json={
            "items": [{"invoice_item_id": line["invoice_item_id"], "quantity": 1}],
            "reason": "One at a time"}, headers=h)
        assert r.status_code == 201, r.text
    notes = r.json()["credit_notes"]
    assert round(sum(n["total"] for n in notes), 2) == line["line_total"] == 5.24
    assert round(sum(n["tax_total"] for n in notes), 2) == round(line["cgst"] + line["sgst"], 2)
    _ledger_ok(client, h, sale["invoice"]["id"])


# --- reports -----------------------------------------------------------------------------
def test_reports(client, ph):
    h = ph["h"]
    sales = client.get(f"{API}/reports/sales", headers=h)
    assert sales.status_code == 200, sales.text
    s = sales.json()
    assert s["totals"]["bills"] >= 5 and s["totals"]["returns"] >= 33.6
    assert round(s["totals"]["gross"] - s["totals"]["returns"], 2) == s["totals"]["net"]
    assert {m["method"] for m in s["payment_methods"]} >= {"cash", "upi"}
    assert all(abs(g["cgst"] + g["sgst"] - g["tax"]) < 0.011 for g in s["gst"])
    hsn = client.get(f"{API}/reports/hsn", headers=h).json()
    assert any(r["hsn_code"] == "3004" and r["quantity"] > 0 for r in hsn)
    profit = client.get(f"{API}/reports/profit", headers=h).json()
    para = next(ln for ln in profit["lines"] if ln["generic_name"].startswith("Paracetamol"))
    assert para["revenue"] > para["cost"] > 0
    purchases = client.get(f"{API}/reports/purchases", headers=h).json()
    assert purchases["suppliers"][0]["supplier"] == "Synthetic Pharma Distributors"
    alerts = client.get(f"{API}/reports/stock-alerts", params={"days": 60}, headers=h).json()
    assert any(a["batch_number"] == "CET-A" for a in alerts["expiring"])  # 30-day batch
    assert any(a["generic_name"].startswith("Azithromycin") for a in alerts["low_stock"])
    reg = client.get(f"{API}/reports/schedule-register", params={"schedule": "h"}, headers=h)
    assert reg.status_code == 200 and reg.json()["draft"] is True
    assert any(e["patient"] == "Rx Sale Patient" for e in reg.json()["entries"])
    assert client.get(f"{API}/reports/sales", params={"from_date": "2030-01-02",
                                                       "to_date": "2030-01-01"},
                      headers=h).status_code == 422


def test_sales_list_and_invoice_kind_filter(client, ph):
    h = ph["h"]
    lst = client.get(f"{API}/sales", headers=h).json()
    assert lst["total"] >= 5 and all("customer" in r for r in lst["items"])
    inv = client.get("/api/v1/billing/invoices", params={"kind": "pharmacy"}, headers=h).json()
    assert inv["total"] == lst["total"]
    assert client.get("/api/v1/billing/invoices", params={"kind": "x"}, headers=h
                      ).status_code == 422


# --- access ------------------------------------------------------------------------------
def test_rbac_and_tenant_isolation(client, ph, org_b):
    h, d = ph["h"], ph["drugs"]
    receptionist = _member(client, h, ph["slug"], "receptionist")
    auditor = _member(client, h, ph["slug"], "auditor")
    sale = _sale(client, ph, [(d["Paracetamol"], 1, None)], customer_name="R",
                 payments=[{"method": "cash", "amount": 2.24}]).json()
    for who in (receptionist, auditor):
        assert _sale(client, ph, [(d["Paracetamol"], 1, None)], customer_name="R",
                     payments=[{"method": "cash", "amount": 2.24}], headers=who
                     ).status_code == 403
        assert client.put(f"{API}/settings", json={}, headers=who).status_code == 403
        assert client.post(f"{API}/suppliers", json={"name": "Nope"}, headers=who
                           ).status_code == 403
    assert client.get(f"{API}/reports/sales", headers=auditor).status_code == 200
    assert client.get(f"{API}/reports/sales", headers=receptionist).status_code == 403
    other = _auth(org_b["auth"])
    assert client.get(f"{API}/sales/{sale['invoice']['id']}", headers=other).status_code == 404
    assert client.post(f"{API}/sales/{sale['invoice']['id']}/returns", json={
        "items": [{"invoice_item_id": sale["lines"][0]["invoice_item_id"], "quantity": 1}],
        "reason": "cross tenant"}, headers=other).status_code == 404
