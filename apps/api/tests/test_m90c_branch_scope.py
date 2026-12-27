"""M9.0c: staff with a home branch see and write only that branch.

Owners, admins and auditors keep the whole organization. Document numbers
(invoices, OPD tokens) stay unique across branches even though a scoped user
cannot see the other branch's rows.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.deps import UNSCOPED_ROLES
from tests.conftest import _auth, login, register_org

API = "/api/v1"
PW = "Str0ngPassphrase!"


def _member(client, owner_h, slug, key, role, branch_id):
    email = f"{key}@{slug}.example.com"
    r = client.post(f"{API}/members", headers=owner_h, json={
        "email": email, "full_name": f"Staff {key}", "password": PW,
        "role_key": role, "branch_id": branch_id})
    assert r.status_code == 201, r.text
    lg = login(client, email=email, password=PW, slug=slug)
    assert lg.status_code == 200, lg.text
    return _auth(lg.json())


def test_branch_scoped_staff(client):
    slug = "scope-clinic"
    org = register_org(client, slug=slug)
    oh = _auth(org)
    main = client.post(f"{API}/branches", headers=oh, json={"name": "Main", "code": "MAIN"}).json()
    east = client.post(f"{API}/branches", headers=oh, json={"name": "East", "code": "EAST"}).json()
    pat = client.post(f"{API}/patients", headers=oh, json={
        "full_name": "Scope Patient", "phone": "9811100001", "gender": "female",
        "date_of_birth": "1990-01-01", "allow_duplicates": True}).json()
    pat2 = client.post(f"{API}/patients", headers=oh, json={
        "full_name": "Scope Patient Two", "phone": "9811100002", "gender": "male",
        "date_of_birth": "1991-01-01", "allow_duplicates": True}).json()

    start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(microsecond=0)

    def appt(h, branch, minutes=0):
        s = start + timedelta(minutes=minutes)
        return client.post(f"{API}/appointments", headers=h, json={
            "patient_id": pat["id"], "branch_id": branch["id"],
            "starts_at": s.isoformat(), "ends_at": (s + timedelta(minutes=15)).isoformat()})

    a_main = appt(oh, main, 0)
    a_east = appt(oh, east, 30)
    assert a_main.status_code == a_east.status_code == 201, a_east.text
    w_east = client.post(f"{API}/ipd/wards", headers=oh, json={
        "branch_id": east["id"], "name": "East Ward", "code": "EW", "ward_type": "general"})
    assert w_east.status_code == 201, w_east.text
    # owner puts a patient in the EAST queue first: token 1
    q1 = client.post(f"{API}/opd/queue", headers=oh, json={
        "patient_id": pat2["id"], "branch_id": east["id"]})
    assert q1.status_code == 201, q1.text
    inv_east = client.post(f"{API}/billing/invoices", headers=oh, json={
        "patient_id": pat["id"], "branch_id": east["id"],
        "items": [{"item_type": "consultation", "description": "Consult", "unit_price": 300}]})
    assert inv_east.status_code == 201, inv_east.text

    rec = _member(client, oh, slug, "reception", "receptionist", main["id"])
    me = client.get(f"{API}/auth/me", headers=rec).json()
    assert me["branch_id"] == main["id"]
    # branch pickers in the apps show only the home branch
    assert [b["id"] for b in client.get(f"{API}/branches", headers=rec).json()] == [main["id"]]
    assert len(client.get(f"{API}/branches", headers=oh).json()) == 2

    # reads: only MAIN rows
    ids = {a["id"] for a in client.get(f"{API}/appointments", headers=rec).json()["items"]}
    assert a_main.json()["id"] in ids and a_east.json()["id"] not in ids
    assert client.get(f"{API}/appointments/{a_east.json()['id']}", headers=rec).status_code == 404
    wards = client.get(f"{API}/ipd/wards", headers=rec).json()
    wards = wards["items"] if isinstance(wards, dict) else wards
    assert all(w["branch_id"] == main["id"] for w in wards)

    # writes into another branch are refused; own branch works
    assert appt(rec, east, 60).status_code == 403
    assert appt(rec, main, 90).status_code == 201

    # OPD token continues across branches (no duplicate token 1)
    q2 = client.post(f"{API}/opd/queue", headers=rec, json={
        "patient_id": pat["id"], "branch_id": main["id"]})
    assert q2.status_code == 201, q2.text
    assert q2.json()["token_number"] == q1.json()["token_number"] + 1
    queue = client.get(f"{API}/opd/queue", headers=rec).json()["items"]
    assert {e["id"] for e in queue} == {q2.json()["id"]}

    # invoice numbering stays unique across branches
    bill = _member(client, oh, slug, "billing", "billing", main["id"])
    inv_main = client.post(f"{API}/billing/invoices", headers=bill, json={
        "patient_id": pat["id"], "branch_id": main["id"],
        "items": [{"item_type": "consultation", "description": "Consult", "unit_price": 300}]})
    assert inv_main.status_code == 201, inv_main.text
    assert inv_main.json()["invoice_number"] != inv_east.json()["invoice_number"]
    listed = client.get(f"{API}/billing/invoices", headers=bill).json()["items"]
    assert {i["id"] for i in listed} == {inv_main.json()["id"]}

    # owner and admin still see every branch; staff without a branch too.
    # (auditor is also unscoped, but holds no billing.read to show it here)
    assert "auditor" in UNSCOPED_ROLES
    for h in (oh, _member(client, oh, slug, "admin2", "admin", main["id"]),
              _member(client, oh, slug, "floater", "billing", None)):
        r = client.get(f"{API}/billing/invoices", headers=h)
        assert r.status_code == 200, r.text
        seen = {i["id"] for i in r.json()["items"]}
        assert {inv_main.json()["id"], inv_east.json()["id"]} <= seen
