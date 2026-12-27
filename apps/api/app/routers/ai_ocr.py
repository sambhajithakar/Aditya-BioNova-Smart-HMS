"""M9.9 paper-document OCR under the AI gateway, with mandatory clinician review.

Plan feature ``ai_document``, tenant opt-in and ``ai.scribe.use`` (clinical
documentation permission). The engine runs on this server (no external provider).

1. ``POST /ai/ocr`` — a photo or scan (PNG/JPEG, base64, ≤ 6 MB) becomes draft
   text. The image is not stored. Words the engine was unsure of are listed.
2. ``POST /ai/ocr/{id}/accept`` — the clinician confirms they compared the text
   with the paper and corrected it; only the reviewed text joins the record.
3. ``POST /ai/ocr/{id}/discard`` — with a reason. Rows are never deleted.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import uuid
from datetime import datetime, timezone
from difflib import SequenceMatcher

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import ocr
from ..ai.common import audit, require_opt_in, require_perm
from ..ai.gateway import AIRequest, dispatch
from ..ai.models_ai1 import OcrExtraction
from ..db import get_db
from ..deps import Principal, get_correlation_id, require_permission
from ..models import Encounter, Patient
from ..schemas_ai1 import OcrAcceptIn, OcrDiscardIn, OcrExtractionOut, OcrIn
from ..security import decrypt_field, encrypt_field

router = APIRouter(prefix="/ai/ocr", tags=["ai-ocr"])
FEATURE = "ai_document"
PERM = "ai.scribe.use"


def _seal(obj, org) -> str:
    return encrypt_field(json.dumps(obj, ensure_ascii=False), context=f"ocr:{org}")


def _unseal(value: str | None, org):
    return json.loads(decrypt_field(value, context=f"ocr:{org}")) if value else None


def _get(db: Session, principal: Principal, oid: uuid.UUID, *, lock: bool = False
         ) -> OcrExtraction:
    q = select(OcrExtraction).where(OcrExtraction.id == oid,
                                    OcrExtraction.organization_id == principal.organization_id)
    row = db.scalar(q.with_for_update() if lock else q)
    if row is None:
        raise HTTPException(404, detail="OCR extraction not found")
    return row


def _out(principal: Principal, r: OcrExtraction) -> OcrExtractionOut:
    org = principal.organization_id
    draft = _unseal(r.draft_sealed, org) or {}
    return OcrExtractionOut(
        id=r.id, patient_id=r.patient_id, encounter_id=r.encounter_id, title=r.title,
        languages=r.languages, status=r.status, engine=r.engine,
        mean_confidence=float(r.mean_confidence) if r.mean_confidence is not None else None,
        word_count=r.word_count, draft_text=draft.get("text", ""),
        low_confidence_words=draft.get("low_confidence_words", []),
        reviewed_text=_unseal(r.reviewed_sealed, org), image_sha256=r.image_sha256,
        image_bytes=r.image_bytes, edit_ratio=float(r.edit_ratio) if r.edit_ratio is not None
        else None, discard_reason=r.discard_reason, created_by=r.created_by,
        reviewed_by=r.reviewed_by, reviewed_at=r.reviewed_at, created_at=r.created_at)


@router.get("/info")
def info(principal: Principal = Depends(require_permission(PERM))) -> dict:
    return {"engine": "tesseract", "runs_on": "this server", "image_stored": False,
            "languages": ocr.available_languages(), "max_image_bytes": ocr.MAX_IMAGE_BYTES}


@router.post("", response_model=OcrExtractionOut, status_code=201)
def extract(payload: OcrIn, request: Request,
            principal: Principal = Depends(require_permission(PERM)),
            db: Session = Depends(get_db, scope="function")) -> OcrExtractionOut:
    require_perm(principal, "patient.read")
    require_opt_in(db, principal, FEATURE)
    p = db.get(Patient, payload.patient_id)
    if p is None or p.organization_id != principal.organization_id:
        raise HTTPException(404, detail="Patient not found")
    if payload.encounter_id is not None:
        enc = db.get(Encounter, payload.encounter_id)
        if enc is None or enc.organization_id != principal.organization_id \
                or enc.patient_id != p.id:
            raise HTTPException(404, detail="Encounter not found for this patient")
    try:
        image = base64.b64decode(payload.image_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, detail="The image is not valid base64") from None
    if len(image) > ocr.MAX_IMAGE_BYTES:
        raise HTTPException(413, detail="The image is larger than 6 MB; use a smaller photo")
    kind = ocr.image_kind(image)
    if kind is None:
        raise HTTPException(422, detail="Only PNG or JPEG images can be read")
    langs = sorted(set(payload.languages), key=list(ocr.LANGS).index)
    missing = [lang for lang in langs if lang not in ocr.available_languages()]
    if missing:
        raise HTTPException(503, detail="OCR is not available on this server for: "
                                        + ", ".join(missing))
    digest = hashlib.sha256(image).hexdigest()
    req = AIRequest(feature=FEATURE, task="ocr.extract", data_class="C3",
                    messages=[{"languages": ",".join(langs), "image_sha256": digest,
                               "image_bytes": str(len(image))}],
                    timeout_s=ocr.TIMEOUT_S)
    result, request_id = dispatch(
        db, principal, req, ocr.TesseractProvider(image),
        validate=lambda o: isinstance(o, dict) and isinstance(o.get("text"), str),
        correlation_id=get_correlation_id(request))
    if result.status != "ok":
        raise HTTPException(422 if result.status == "failed" else 503,
                            detail=result.error or f"OCR not available ({result.status})")
    out = result.output
    if not out["text"].strip():
        raise HTTPException(422, detail="No text was found in the image; try a clearer, "
                                        "straight, well-lit photo")
    row = OcrExtraction(
        organization_id=principal.organization_id, patient_id=p.id,
        encounter_id=payload.encounter_id, title=payload.title.strip(), languages=langs,
        image_sha256=digest, image_bytes=len(image), image_kind=kind, engine="tesseract-5",
        mean_confidence=out["mean_confidence"], word_count=out["word_count"],
        draft_sealed=_seal({"text": out["text"],
                            "low_confidence_words": out["low_confidence_words"]},
                           principal.organization_id),
        status="pending_review", discard_reason="", ai_request_id=request_id,
        created_by=principal.user_id)
    db.add(row)
    db.flush()
    audit(db, request, principal, "ai.ocr.extracted", "ocr_extraction", str(row.id),
          {"patient_id": str(p.id), "languages": langs, "words": out["word_count"],
           "mean_confidence": out["mean_confidence"], "image_sha256": digest})
    db.refresh(row)
    return _out(principal, row)


@router.get("", response_model=list[OcrExtractionOut])
def list_for_patient(patient_id: uuid.UUID,
                     principal: Principal = Depends(require_permission(PERM)),
                     db: Session = Depends(get_db, scope="function")) -> list[OcrExtractionOut]:
    require_perm(principal, "patient.read")
    rows = db.scalars(select(OcrExtraction).where(
        OcrExtraction.organization_id == principal.organization_id,
        OcrExtraction.patient_id == patient_id).order_by(OcrExtraction.created_at.desc())
        .limit(100)).all()
    return [_out(principal, r) for r in rows]


@router.get("/{oid}", response_model=OcrExtractionOut)
def get_one(oid: uuid.UUID, principal: Principal = Depends(require_permission(PERM)),
            db: Session = Depends(get_db, scope="function")) -> OcrExtractionOut:
    require_perm(principal, "patient.read")
    return _out(principal, _get(db, principal, oid))


@router.post("/{oid}/accept", response_model=OcrExtractionOut)
def accept(oid: uuid.UUID, payload: OcrAcceptIn, request: Request,
           principal: Principal = Depends(require_permission(PERM)),
           db: Session = Depends(get_db, scope="function")) -> OcrExtractionOut:
    require_perm(principal, "patient.read", "encounter.write")
    if not payload.compared_with_original:
        raise HTTPException(422, detail="Confirm that you compared the text with the paper "
                                        "document and corrected it")
    row = _get(db, principal, oid, lock=True)
    if row.status != "pending_review":
        raise HTTPException(409, detail=f"This extraction is {row.status}")
    text_ = payload.reviewed_text.strip()
    if not text_:
        raise HTTPException(422, detail="The reviewed text is empty")
    draft = (_unseal(row.draft_sealed, principal.organization_id) or {}).get("text", "")
    now = datetime.now(timezone.utc)
    row.reviewed_sealed = _seal(text_, principal.organization_id)
    row.status, row.reviewed_by, row.reviewed_at, row.updated_at = (
        "accepted", principal.user_id, now, now)
    row.edit_ratio = round(1 - SequenceMatcher(None, draft, text_).ratio(), 4)
    db.flush()
    audit(db, request, principal, "ai.ocr.accepted", "ocr_extraction", str(row.id),
          {"patient_id": str(row.patient_id), "edit_ratio": float(row.edit_ratio)})
    return _out(principal, row)


@router.post("/{oid}/discard", response_model=OcrExtractionOut)
def discard(oid: uuid.UUID, payload: OcrDiscardIn, request: Request,
            principal: Principal = Depends(require_permission(PERM)),
            db: Session = Depends(get_db, scope="function")) -> OcrExtractionOut:
    require_perm(principal, "patient.read")
    row = _get(db, principal, oid, lock=True)
    if row.status != "pending_review":
        raise HTTPException(409, detail=f"This extraction is {row.status}")
    now = datetime.now(timezone.utc)
    row.status, row.discard_reason = "discarded", payload.reason.strip()
    row.reviewed_by, row.reviewed_at, row.updated_at = principal.user_id, now, now
    db.flush()
    audit(db, request, principal, "ai.ocr.discarded", "ocr_extraction", str(row.id),
          {"patient_id": str(row.patient_id)})
    return _out(principal, row)
