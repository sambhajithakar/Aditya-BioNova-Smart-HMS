"""M9.3 laboratory commercial API.

Prices, panels and reference ranges belong to the organization (nothing is
built in). An order is billed once, from the organization's prices. Critical
results are listed until someone records who was told. Analyzer messages
(HL7 ORU^R01 / ASTM) enter the normal import → verify → release workflow.
"""
from __future__ import annotations

import statistics
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auditing import record_event
from ..db import get_db
from ..deps import Principal, get_client_ip, get_correlation_id, require_permission
from ..models import Invoice, InvoiceItem, LabOrder, LabOrderItem, LabResult, LabTestCatalog, \
    Patient
from ..models_lab import LabCriticalAck, LabOrderInvoice, LabPanel, LabPrice, LabReferenceRange
from ..schemas import ImportResultsIn, LabResultValueIn
from ..schemas_lab import CriticalAckIn, CriticalRow, Hl7ImportOut, LabAnalyticsOut, \
    LabInvoiceIn, LabInvoiceOut, LabPanelIn, LabPanelOut, LabPanelPatch, LabPriceIn, \
    LabPriceRow, LabRangeIn, LabRangeOut, LabRangePatch, TestCount
from ..services.billing import compute_invoice_totals, money, next_invoice_number, post_ledger
from ..services.clinical import idempotent_replay, idempotent_store
from ..services.lab_interface import InterfaceError, parse_message
from . import lab as lab_router

router = APIRouter(prefix="/lab", tags=["lab-commercial"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(db, request, principal, action, rtype, rid, meta=None):
    record_event(db, action=action, organization_id=str(principal.organization_id),
                 actor_user_id=str(principal.user_id), resource_type=rtype,
                 resource_id=str(rid), metadata=meta or {},
                 correlation_id=get_correlation_id(request), ip_address=get_client_ip(request))


def _test(db: Session, test_id: uuid.UUID) -> LabTestCatalog:
    t = db.get(LabTestCatalog, test_id)
    if t is None:
        raise HTTPException(status_code=404, detail="Lab test not found")
    return t


# --- prices ---------------------------------------------------------------------------

@router.get("/prices", response_model=list[LabPriceRow])
def list_prices(principal: Principal = Depends(require_permission("lab.read")),
                db: Session = Depends(get_db, scope="function")) -> list[LabPriceRow]:
    prices = {p.test_id: p for p in db.scalars(select(LabPrice).where(
        LabPrice.organization_id == principal.organization_id)).all()}
    out = []
    for t in db.scalars(select(LabTestCatalog).where(LabTestCatalog.is_active.is_(True))
                        .order_by(LabTestCatalog.name)).all():
        p = prices.get(t.id)
        out.append(LabPriceRow(
            test_id=t.id, code=t.code, name=t.name, specimen_type=t.specimen_type,
            unit=t.unit, price=float(p.price) if p else None,
            gst_rate=float(p.gst_rate) if p else 0, sac_code=p.sac_code if p else "",
            is_active=bool(p and p.is_active)))
    return out


@router.put("/prices/{test_id}", response_model=LabPriceRow)
def set_price(test_id: uuid.UUID, payload: LabPriceIn, request: Request,
              principal: Principal = Depends(require_permission("lab.price")),
              db: Session = Depends(get_db, scope="function")) -> LabPriceRow:
    t = _test(db, test_id)
    row = db.scalar(select(LabPrice).where(LabPrice.organization_id == principal.organization_id,
                                           LabPrice.test_id == test_id).with_for_update())
    if row is None:
        row = LabPrice(organization_id=principal.organization_id, test_id=test_id,
                       price=0)
        db.add(row)
    row.price = money(payload.price)
    row.gst_rate = Decimal(str(payload.gst_rate))
    row.sac_code = payload.sac_code
    row.is_active = payload.is_active
    row.updated_by = principal.user_id
    row.updated_at = _now()
    db.flush()
    _audit(db, request, principal, "lab.price_set", "lab_test", test_id,
           {"price": str(row.price), "active": payload.is_active})
    return LabPriceRow(test_id=t.id, code=t.code, name=t.name, specimen_type=t.specimen_type,
                       unit=t.unit, price=float(row.price), gst_rate=float(row.gst_rate),
                       sac_code=row.sac_code, is_active=row.is_active)


# --- panels ---------------------------------------------------------------------------

@router.get("/panels", response_model=list[LabPanelOut])
def list_panels(principal: Principal = Depends(require_permission("lab.read")),
                db: Session = Depends(get_db, scope="function")) -> list[LabPanelOut]:
    return [LabPanelOut.model_validate(p) for p in db.scalars(select(LabPanel).where(
        LabPanel.organization_id == principal.organization_id).order_by(LabPanel.code)).all()]


@router.post("/panels", response_model=LabPanelOut, status_code=status.HTTP_201_CREATED)
def create_panel(payload: LabPanelIn, request: Request,
                 principal: Principal = Depends(require_permission("lab.price")),
                 db: Session = Depends(get_db, scope="function")) -> LabPanelOut:
    ids = list(dict.fromkeys(payload.test_ids))
    if len(ids) < 2:
        raise HTTPException(status_code=422, detail="A panel needs at least two different tests")
    for tid in ids:
        _test(db, tid)
    p = LabPanel(organization_id=principal.organization_id, code=payload.code.strip().upper(),
                 name=payload.name.strip(), price=money(payload.price),
                 gst_rate=Decimal(str(payload.gst_rate)), test_ids=ids)
    db.add(p)
    db.flush()
    _audit(db, request, principal, "lab.panel_created", "lab_panel", p.id,
           {"code": p.code, "price": str(p.price)})
    return LabPanelOut.model_validate(p)


@router.patch("/panels/{panel_id}", response_model=LabPanelOut)
def update_panel(panel_id: uuid.UUID, payload: LabPanelPatch, request: Request,
                 principal: Principal = Depends(require_permission("lab.price")),
                 db: Session = Depends(get_db, scope="function")) -> LabPanelOut:
    p = db.scalar(select(LabPanel).where(LabPanel.id == panel_id,
                                         LabPanel.organization_id == principal.organization_id))
    if p is None:
        raise HTTPException(status_code=404, detail="Panel not found")
    if payload.name is not None:
        p.name = payload.name.strip()
    if payload.price is not None:
        p.price = money(payload.price)
    if payload.is_active is not None:
        p.is_active = payload.is_active
    p.updated_at = _now()
    db.flush()
    _audit(db, request, principal, "lab.panel_updated", "lab_panel", p.id,
           payload.model_dump(exclude_none=True))
    return LabPanelOut.model_validate(p)


# --- reference ranges -----------------------------------------------------------------

@router.get("/reference-ranges", response_model=list[LabRangeOut])
def list_ranges(test_id: uuid.UUID | None = None,
                principal: Principal = Depends(require_permission("lab.read")),
                db: Session = Depends(get_db, scope="function")) -> list[LabRangeOut]:
    q = select(LabReferenceRange).where(
        LabReferenceRange.organization_id == principal.organization_id)
    if test_id:
        q = q.where(LabReferenceRange.test_id == test_id)
    return [LabRangeOut.model_validate(r) for r in db.scalars(
        q.order_by(LabReferenceRange.test_id, LabReferenceRange.sex,
                   LabReferenceRange.age_min_years)).all()]


@router.post("/reference-ranges", response_model=LabRangeOut,
             status_code=status.HTTP_201_CREATED)
def create_range(payload: LabRangeIn, request: Request,
                 principal: Principal = Depends(require_permission("lab.price")),
                 db: Session = Depends(get_db, scope="function")) -> LabRangeOut:
    _test(db, payload.test_id)
    clash = db.scalar(select(LabReferenceRange.id).where(
        LabReferenceRange.organization_id == principal.organization_id,
        LabReferenceRange.test_id == payload.test_id,
        LabReferenceRange.sex == payload.sex, LabReferenceRange.is_active.is_(True),
        LabReferenceRange.age_min_years <= payload.age_max_years,
        LabReferenceRange.age_max_years >= payload.age_min_years))
    if clash:
        raise HTTPException(status_code=409,
                            detail="An active range for this test, sex and age band overlaps; "
                                   "deactivate it first")
    def dec(v: float | None) -> Decimal | None:
        return None if v is None else Decimal(str(v))

    r = LabReferenceRange(
        organization_id=principal.organization_id, test_id=payload.test_id, sex=payload.sex,
        age_min_years=payload.age_min_years, age_max_years=payload.age_max_years,
        low=dec(payload.low), high=dec(payload.high), critical_low=dec(payload.critical_low),
        critical_high=dec(payload.critical_high), ref_text=payload.ref_text,
        updated_by=principal.user_id)
    db.add(r)
    db.flush()
    _audit(db, request, principal, "lab.range_created", "lab_reference_range", r.id,
           {"test_id": str(payload.test_id), "sex": payload.sex})
    return LabRangeOut.model_validate(r)


@router.patch("/reference-ranges/{range_id}", response_model=LabRangeOut)
def update_range(range_id: uuid.UUID, payload: LabRangePatch, request: Request,
                 principal: Principal = Depends(require_permission("lab.price")),
                 db: Session = Depends(get_db, scope="function")) -> LabRangeOut:
    r = db.scalar(select(LabReferenceRange).where(
        LabReferenceRange.id == range_id,
        LabReferenceRange.organization_id == principal.organization_id))
    if r is None:
        raise HTTPException(status_code=404, detail="Reference range not found")
    r.is_active = payload.is_active
    r.updated_by = principal.user_id
    r.updated_at = _now()
    db.flush()
    _audit(db, request, principal, "lab.range_updated", "lab_reference_range", r.id,
           {"is_active": payload.is_active})
    return LabRangeOut.model_validate(r)


# --- billing --------------------------------------------------------------------------

def _order(db: Session, principal: Principal, order_id: uuid.UUID, lock=False) -> LabOrder:
    q = select(LabOrder).where(LabOrder.id == order_id,
                               LabOrder.organization_id == principal.organization_id)
    o = db.scalar(q.with_for_update() if lock else q)
    if o is None:
        raise HTTPException(status_code=404, detail="Lab order not found")
    return o


def _link_out(db: Session, link: LabOrderInvoice) -> LabInvoiceOut:
    inv = db.get(Invoice, link.invoice_id)
    return LabInvoiceOut(order_id=link.order_id, invoice_id=inv.id,
                         invoice_number=inv.invoice_number, total=float(inv.total),
                         status=inv.status)


@router.get("/orders/{order_id}/invoice", response_model=LabInvoiceOut)
def get_order_invoice(order_id: uuid.UUID,
                      principal: Principal = Depends(require_permission("lab.read")),
                      db: Session = Depends(get_db, scope="function")) -> LabInvoiceOut:
    _order(db, principal, order_id)
    link = db.scalar(select(LabOrderInvoice).where(LabOrderInvoice.order_id == order_id))
    if link is None:
        raise HTTPException(status_code=404, detail="This order has not been billed")
    return _link_out(db, link)


@router.post("/orders/{order_id}/invoice", response_model=LabInvoiceOut,
             status_code=status.HTTP_201_CREATED)
def bill_order(order_id: uuid.UUID, payload: LabInvoiceIn, request: Request,
               idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
               principal: Principal = Depends(require_permission("lab.bill")),
               db: Session = Depends(get_db, scope="function")) -> LabInvoiceOut:
    """Issue the lab invoice for an order from the organization's prices.
    Panels bill their tests as one line; every other ordered test needs an
    active price. Payment is taken on the invoice (billing payments)."""
    body = {**payload.model_dump(mode="json"), "order_id": str(order_id)}
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint="POST /lab/orders/{id}/invoice",
                               payload=body)
    if replay:
        return LabInvoiceOut.model_validate(replay["body"])
    order = _order(db, principal, order_id, lock=True)
    if order.status == "cancelled":
        raise HTTPException(status_code=409, detail="A cancelled order cannot be billed")
    if db.scalar(select(LabOrderInvoice.id).where(LabOrderInvoice.order_id == order.id)):
        raise HTTPException(status_code=409, detail="This order is already billed")
    test_ids = list(db.scalars(select(LabOrderItem.test_id).where(
        LabOrderItem.order_id == order.id, LabOrderItem.status != "cancelled")).all())
    if not test_ids:
        raise HTTPException(status_code=409, detail="No tests left to bill on this order")
    tests = {t.id: t for t in db.scalars(select(LabTestCatalog).where(
        LabTestCatalog.id.in_(test_ids))).all()}

    lines: list[tuple[str, int, Decimal, Decimal]] = []  # description, qty, price, gst
    covered: set[uuid.UUID] = set()
    for pid in dict.fromkeys(payload.panel_ids):
        panel = db.scalar(select(LabPanel).where(
            LabPanel.id == pid, LabPanel.organization_id == principal.organization_id))
        if panel is None or not panel.is_active:
            raise HTTPException(status_code=404, detail="Panel not found or inactive")
        missing = [t for t in panel.test_ids if t not in test_ids]
        if missing:
            raise HTTPException(status_code=422,
                                detail=f"Panel {panel.code} has tests that are not on this order")
        if covered & set(panel.test_ids):
            raise HTTPException(status_code=422, detail="Two panels cover the same test")
        covered |= set(panel.test_ids)
        lines.append((f"{panel.name} (panel)", 1, Decimal(panel.price), Decimal(panel.gst_rate)))
    prices = {p.test_id: p for p in db.scalars(select(LabPrice).where(
        LabPrice.organization_id == principal.organization_id,
        LabPrice.test_id.in_(test_ids), LabPrice.is_active.is_(True))).all()}
    unpriced = [tests[t].code for t in test_ids if t not in covered and t not in prices]
    if unpriced:
        raise HTTPException(status_code=422,
                            detail="No price set for: " + ", ".join(sorted(unpriced)))
    for t in test_ids:
        if t not in covered:
            p = prices[t]
            lines.append((tests[t].name, 1, Decimal(p.price), Decimal(p.gst_rate)))

    subtotal, discount, tax_total, total, line_totals = compute_invoice_totals(
        [(q, float(pr), float(g)) for _, q, pr, g in lines], payload.discount)
    if money(total) <= 0:
        raise HTTPException(status_code=422, detail="Cannot issue a zero invoice")
    inv = Invoice(organization_id=principal.organization_id, branch_id=order.branch_id,
                  patient_id=order.patient_id, encounter_id=order.encounter_id,
                  invoice_number=next_invoice_number(db, principal.organization_id),
                  invoice_kind="lab", status="draft", subtotal=subtotal, discount=discount,
                  tax_total=tax_total, total=total, amount_paid=0,
                  notes=f"Lab order {str(order.id)[:8]}", created_by=principal.user_id)
    db.add(inv)
    db.flush()
    for seq, ((desc, q, pr, g), lt) in enumerate(zip(lines, line_totals)):
        db.add(InvoiceItem(organization_id=principal.organization_id, invoice_id=inv.id,
                           item_type="lab", description=desc[:300], quantity=q,
                           unit_price=pr, tax_rate=g, line_total=lt, seq=seq))
    db.flush()
    inv.status = "issued"
    inv.issued_at = _now()
    post_ledger(db, organization_id=principal.organization_id, invoice_id=inv.id,
                entry_type="charge", direction="debit", amount=Decimal(str(inv.total)),
                description=f"Invoice {inv.invoice_number} issued",
                actor_user_id=principal.user_id)
    link = LabOrderInvoice(organization_id=principal.organization_id, order_id=order.id,
                           invoice_id=inv.id)
    db.add(link)
    db.flush()
    _audit(db, request, principal, "lab.order_billed", "lab_order", order.id,
           {"invoice_number": inv.invoice_number, "total": str(inv.total)})
    out = _link_out(db, link)
    idempotent_store(db, organization_id=principal.organization_id, key=idempotency_key,
                     endpoint="POST /lab/orders/{id}/invoice", payload=body, status=201,
                     body=out.model_dump(mode="json"))
    return out


# --- critical results -----------------------------------------------------------------

@router.get("/critical", response_model=list[CriticalRow])
def list_critical(state: str = Query(default="open", pattern="^(open|all)$"),
                  principal: Principal = Depends(require_permission("lab.read")),
                  db: Session = Depends(get_db, scope="function")) -> list[CriticalRow]:
    q = (select(LabResult, LabOrder, Patient, LabTestCatalog, LabCriticalAck)
         .join(LabOrder, LabOrder.id == LabResult.order_id)
         .join(Patient, Patient.id == LabOrder.patient_id)
         .join(LabTestCatalog, LabTestCatalog.id == LabResult.test_id)
         .outerjoin(LabCriticalAck, LabCriticalAck.result_id == LabResult.id)
         .where(LabResult.organization_id == principal.organization_id,
                LabResult.flag == "critical", LabResult.status != "superseded"))
    if state == "open":
        q = q.where(LabCriticalAck.id.is_(None))
    rows = db.execute(q.order_by(LabResult.created_at.desc()).limit(200)).all()
    return [CriticalRow(
        result_id=r.id, order_id=o.id, patient_id=p.id, patient_name=p.full_name, uhid=p.uhid,
        test_code=t.code, test_name=t.name, value_text=r.value_text,
        value_numeric=float(r.value_numeric) if r.value_numeric is not None else None,
        unit=r.unit, reference_range=r.reference_range, status=r.status,
        created_at=r.created_at, acknowledged_at=a.acknowledged_at if a else None,
        acknowledged_by=a.acknowledged_by if a else None,
        communicated_to=a.communicated_to if a else "") for r, o, p, t, a in rows]


@router.post("/results/{result_id}/acknowledge", response_model=CriticalRow,
             status_code=status.HTTP_201_CREATED)
def acknowledge_critical(result_id: uuid.UUID, payload: CriticalAckIn, request: Request,
                         principal: Principal = Depends(require_permission("lab.critical_ack")),
                         db: Session = Depends(get_db, scope="function")) -> CriticalRow:
    r = db.scalar(select(LabResult).where(LabResult.id == result_id,
                                          LabResult.organization_id == principal.organization_id))
    if r is None:
        raise HTTPException(status_code=404, detail="Result not found")
    if r.flag != "critical":
        raise HTTPException(status_code=409, detail="Only critical results are acknowledged")
    if db.scalar(select(LabCriticalAck.id).where(LabCriticalAck.result_id == r.id)):
        raise HTTPException(status_code=409, detail="Already acknowledged")
    db.add(LabCriticalAck(organization_id=principal.organization_id, result_id=r.id,
                          communicated_to=payload.communicated_to.strip(),
                          note=payload.note.strip(), acknowledged_by=principal.user_id))
    db.flush()
    _audit(db, request, principal, "lab.critical_acknowledged", "lab_result", r.id,
           {"communicated_to": payload.communicated_to.strip()})
    return next(c for c in list_critical("all", principal, db) if c.result_id == r.id)


# --- analytics ------------------------------------------------------------------------

@router.get("/reports/analytics", response_model=LabAnalyticsOut)
def analytics(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
              principal: Principal = Depends(require_permission("lab.reports")),
              db: Session = Depends(get_db, scope="function")) -> LabAnalyticsOut:
    if date_to < date_from or (date_to - date_from).days > 366:
        raise HTTPException(status_code=422, detail="Choose a range of at most one year")
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
    end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
    org = principal.organization_id
    in_range = (LabOrder.organization_id == org, LabOrder.created_at >= start,
                LabOrder.created_at < end)
    by_status = {s: n for s, n in db.execute(select(LabOrder.status, func.count())
                                             .where(*in_range).group_by(LabOrder.status)).all()}
    top = db.execute(
        select(LabTestCatalog.code, LabTestCatalog.name, func.count())
        .join(LabOrderItem, LabOrderItem.test_id == LabTestCatalog.id)
        .join(LabOrder, LabOrder.id == LabOrderItem.order_id)
        .where(*in_range, LabOrderItem.status != "cancelled")
        .group_by(LabTestCatalog.code, LabTestCatalog.name)
        .order_by(func.count().desc(), LabTestCatalog.code).limit(10)).all()
    released = db.execute(
        select(LabOrder.created_at, LabResult.released_at)
        .join(LabOrder, LabOrder.id == LabResult.order_id)
        .where(*in_range, LabResult.status == "released",
               LabResult.released_at.is_not(None))).all()
    tats = [(rel - created).total_seconds() / 3600 for created, rel in released]
    crit = db.execute(
        select(LabResult.id, LabCriticalAck.id)
        .join(LabOrder, LabOrder.id == LabResult.order_id)
        .outerjoin(LabCriticalAck, LabCriticalAck.result_id == LabResult.id)
        .where(*in_range, LabResult.flag == "critical",
               LabResult.status != "superseded")).all()
    inv = db.execute(
        select(func.count(), func.coalesce(func.sum(Invoice.total - Invoice.credited_total), 0))
        .where(Invoice.organization_id == org, Invoice.invoice_kind == "lab",
               Invoice.status.in_(("issued", "paid")),
               Invoice.issued_at >= start, Invoice.issued_at < end)).one()
    return LabAnalyticsOut(
        date_from=date_from.isoformat(), date_to=date_to.isoformat(),
        orders=sum(by_status.values()), orders_by_status=by_status,
        top_tests=[TestCount(code=c, name=n, count=k) for c, n, k in top],
        released_results=len(tats),
        median_tat_hours=round(statistics.median(tats), 2) if tats else None,
        critical_results=len(crit), critical_unacknowledged=sum(1 for _, a in crit if a is None),
        lab_invoices=int(inv[0]), lab_revenue=float(inv[1]))


# --- analyzer interface ---------------------------------------------------------------

@router.post("/interface/messages", response_model=Hl7ImportOut,
             status_code=status.HTTP_201_CREATED)
def import_message(request: Request,
                   message: str = Body(media_type="text/plain", max_length=200_000),
                   principal: Principal = Depends(require_permission("lab.import")),
                   db: Session = Depends(get_db, scope="function")) -> Hl7ImportOut:
    """Accept one HL7 ORU^R01 or ASTM result message (plain text). The
    message control id makes a re-sent message replay instead of duplicating."""
    try:
        msg = parse_message(message)
    except InterfaceError as e:
        raise HTTPException(status_code=422, detail=f"Message rejected: {e}")
    codes = {r.code for r in msg.results}
    by_code = {t.code: t.id for t in db.scalars(select(LabTestCatalog).where(
        LabTestCatalog.code.in_(codes))).all()}
    unknown = sorted(codes - set(by_code))
    if unknown:
        raise HTTPException(status_code=422,
                            detail="Message rejected: unknown test code(s): " + ", ".join(unknown))
    payload = ImportResultsIn(results=[
        LabResultValueIn(test_id=by_code[r.code], value_text=r.value_text,
                         value_numeric=r.value_numeric, flag=r.flag) for r in msg.results])
    key = f"lab-msg:{msg.order_id}:{msg.control_id}" if msg.control_id else None
    detail = lab_router.post_import_results(msg.order_id, payload, request, key, principal, db)
    return Hl7ImportOut(order_id=msg.order_id, imported=len(msg.results),
                        message_control_id=msg.control_id, order_status=detail.status)
