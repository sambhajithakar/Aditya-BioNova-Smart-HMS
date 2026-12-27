"""M9.9 paper-document OCR: local engine, gateway governance, mandatory review.
Synthetic rendered documents only (tests/fixtures/ocr, scripts/ocr_eval)."""
from __future__ import annotations

import base64
import shutil
import uuid
from pathlib import Path

import pytest

from app.ai import ocr
from tests.conftest import _auth
from tests.test_ai1_api import AI1, _clinic as _ai_clinic, _member, _register
from tests.test_m3_clinical_billing import _patient
from tests.test_m71_tenancy_saas import _sql

API = "/api/v1"
FIX = Path(__file__).parent / "fixtures" / "ocr"
pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None,
                                reason="Tesseract is not installed")


def _clinic(client, enable=True):
    org, h, br = _ai_clinic(client, enable=False)
    if enable:
        r = client.patch(f"{API}/ai/settings", json={"enabled_features": [*AI1, "ai_document"]},
                         headers=h)
        assert r.status_code == 200, r.text
    return org, h, br


def _b64(name: str) -> str:
    return base64.b64encode((FIX / f"{name}.png").read_bytes()).decode()


def test_engine_reads_english_and_marathi():
    en = ocr.extract((FIX / "en_lab_1.png").read_bytes(), ["en"])
    assert "Haemoglobin 13.2 g/dL" in en.text and en.mean_confidence > 80
    mr = ocr.extract((FIX / "mr_referral_1.png").read_bytes(), ["mr"])
    assert "संदर्भ पत्र" in mr.text
    assert set(ocr.available_languages()) >= {"en", "mr", "hi"}


def test_extract_review_accept_flow(client):
    org, h, _br = _clinic(client)
    p = _patient(client, h)
    body = {"patient_id": p["id"], "title": "Outside lab report", "languages": ["en"],
            "image_base64": _b64("en_lab_1")}
    r = client.post(f"{API}/ai/ocr", json=body, headers=h)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "pending_review" and d["reviewed_text"] is None
    assert "Fasting blood sugar 118" in d["draft_text"]
    assert len(d["image_sha256"]) == 64
    oid = d["id"]
    # the image is not stored anywhere: only hash and size
    cols = {c for (c,) in _sql("SELECT column_name FROM information_schema.columns "
                               "WHERE table_name = 'ocr_extractions'")}
    assert not {"image", "image_data", "image_base64"} & cols
    (sealed,) = _sql("SELECT draft_sealed FROM ocr_extractions WHERE id = %s", (oid,))[0]
    assert "Haemoglobin" not in sealed  # encrypted at rest
    # review is mandatory
    assert client.post(f"{API}/ai/ocr/{oid}/accept", headers=h, json={
        "reviewed_text": "x", "compared_with_original": False}).status_code == 422
    fixed = d["draft_text"].replace("118", "118 (high)")
    ok = client.post(f"{API}/ai/ocr/{oid}/accept", headers=h, json={
        "reviewed_text": fixed, "compared_with_original": True})
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "accepted" and ok.json()["reviewed_text"] == fixed
    assert 0 < ok.json()["edit_ratio"] < 0.1
    # one decision only; the database guard backs up the API
    assert client.post(f"{API}/ai/ocr/{oid}/discard", headers=h,
                       json={"reason": "changed mind"}).status_code == 409
    with pytest.raises(Exception, match="closed"):
        _sql("UPDATE ocr_extractions SET title = 'x' WHERE id = %s", (oid,))
    listed = client.get(f"{API}/ai/ocr?patient_id={p['id']}", headers=h).json()
    assert [x["id"] for x in listed] == [oid]
    acts = [a for (a,) in _sql("SELECT action FROM audit_events WHERE organization_id = %s "
                               "AND action LIKE 'ai.ocr.%%' ORDER BY id",
                               (org["organization"]["id"],))]
    assert acts == ["ai.ocr.extracted", "ai.ocr.accepted"]
    (req,) = _sql("SELECT provider, task, data_class, credits, status FROM ai_requests "
                  "WHERE organization_id = %s AND task = 'ocr.extract'",
                  (org["organization"]["id"],))
    assert req == ("tesseract", "ocr.extract", "C3", 0, "ok")


def test_discard_and_input_checks(client):
    _org, h, _br = _clinic(client)
    p = _patient(client, h)
    base = {"patient_id": p["id"], "title": "Referral", "languages": ["mr"]}
    r = client.post(f"{API}/ai/ocr", headers=h, json={**base, "image_base64": _b64(
        "mr_referral_1")})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    assert client.post(f"{API}/ai/ocr/{oid}/discard", headers=h,
                       json={"reason": "wrong patient's paper"}).json()["status"] == "discarded"
    bad = [({"image_base64": base64.b64encode(b"GIF89a" + b"0" * 20).decode()}, 422),
           ({"image_base64": "not base64!!"}, 422),
           ({"image_base64": _b64("en_lab_1"), "patient_id": str(uuid.uuid4())}, 404),
           ({"image_base64": _b64("en_lab_1"), "languages": ["fr"]}, 422)]
    for override, code in bad:
        assert client.post(f"{API}/ai/ocr", headers=h,
                           json={**base, **override}).status_code == code, override
    blank = base64.b64encode((FIX / "en_lab_1.png").read_bytes()[:0] + _blank_png()).decode()
    assert client.post(f"{API}/ai/ocr", headers=h,
                       json={**base, "image_base64": blank}).status_code == 422


def _blank_png() -> bytes:
    import struct
    import zlib

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    raw = b"".join(b"\x00" + b"\xff" * 64 for _ in range(64))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_governance_gates(client):
    _org, h, _br = _clinic(client, enable=False)  # plan has it, tenant has not opted in
    p = _patient(client, h)
    body = {"patient_id": p["id"], "title": "Report", "languages": ["en"],
            "image_base64": _b64("en_rx_1")}
    r = client.post(f"{API}/ai/ocr", headers=h, json=body)
    assert r.status_code == 403 and "ai_not_enabled" in r.text
    org2, h2, _ = _clinic(client)
    recep = _member(client, h2, "receptionist")
    p2 = _patient(client, h2)
    assert client.post(f"{API}/ai/ocr", headers=recep, json={**body, "patient_id": p2["id"]}
                       ).status_code == 403
    # another tenant cannot see the extraction
    r = client.post(f"{API}/ai/ocr", headers=h2, json={**body, "patient_id": p2["id"]})
    assert r.status_code == 201, r.text
    assert client.get(f"{API}/ai/ocr/{r.json()['id']}", headers=h).status_code == 404
    starter = _register(client, plan="clinic_starter")  # edition without document AI
    assert client.get(f"{API}/ai/ocr/info", headers=_auth(starter)).status_code == 403
