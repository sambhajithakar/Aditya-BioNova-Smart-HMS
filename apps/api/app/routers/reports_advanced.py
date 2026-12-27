"""M9.8 advanced reports (doctor performance, profit) and the OPD queue display.

Both reports are management summaries on a cash basis — not an audited profit
and loss statement; GST is not separated. The queue display shows token numbers,
the doctor and the patient's initials only (it is meant for a waiting-room TV).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Principal, require_permission
from ..models import (
    Branch, Encounter, Expense, Invoice, InvoiceItem, LedgerEntry, OpdQueueEntry, Patient,
    Prescription, StockBatch, User,
)
from ..schemas_portal import (
    DoctorPerfOut, DoctorPerfRow, ProfitOut, ProfitStream, QueueDisplayOut, QueueDisplayRow,
)
from ..timeutil import clinic_day_bounds, clinic_today

router = APIRouter(prefix="/reports", tags=["reports"])
display_router = APIRouter(prefix="/opd/queue-display", tags=["opd-queue"])

STREAMS = ("opd", "pharmacy", "lab", "ipd")


def _period(date_from: date | None, date_to: date | None) -> tuple[date, date, datetime, datetime]:
    date_to = date_to or clinic_today()
    date_from = date_from or (date_to - timedelta(days=30))
    if date_from > date_to:
        date_from, date_to = date_to, date_from
    if (date_to - date_from).days > 366:
        raise HTTPException(status_code=422, detail="Choose a period of at most one year")
    return date_from, date_to, clinic_day_bounds(date_from)[0], clinic_day_bounds(date_to)[1]


def _minutes(expr):
    return func.avg(func.extract("epoch", expr) / 60.0)


@router.get("/doctor-performance", response_model=DoctorPerfOut)
def doctor_performance(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    principal: Principal = Depends(require_permission("report.finance")),
    db: Session = Depends(get_db, scope="function"),
) -> DoctorPerfOut:
    org = principal.organization_id
    d1, d2, start, end = _period(date_from, date_to)
    enc = dict(((r[0]), (r[1], r[2])) for r in db.execute(
        select(Encounter.provider_user_id, func.count(), func.count(distinct(Encounter.patient_id)))
        .where(Encounter.organization_id == org, Encounter.started_at >= start,
               Encounter.started_at < end).group_by(Encounter.provider_user_id)).all())
    rx = dict(db.execute(
        select(Prescription.prescriber_user_id, func.count())
        .where(Prescription.organization_id == org, Prescription.signed_at >= start,
               Prescription.signed_at < end).group_by(Prescription.prescriber_user_id)).all())
    q = {r[0]: (r[1], r[2]) for r in db.execute(
        select(OpdQueueEntry.doctor_user_id,
               _minutes(OpdQueueEntry.started_at - OpdQueueEntry.created_at),
               _minutes(OpdQueueEntry.completed_at - OpdQueueEntry.started_at))
        .where(OpdQueueEntry.organization_id == org, OpdQueueEntry.started_at.is_not(None),
               OpdQueueEntry.created_at >= start, OpdQueueEntry.created_at < end)
        .group_by(OpdQueueEntry.doctor_user_id)).all()}
    # collections on OPD invoices, attributed to the doctor of the linked consultation
    signed = func.sum(case((LedgerEntry.entry_type == "payment", LedgerEntry.amount),
                                (LedgerEntry.entry_type == "refund", -LedgerEntry.amount),
                                else_=0))
    rev = dict(db.execute(
        select(Encounter.provider_user_id, signed)
        .select_from(LedgerEntry)
        .join(Invoice, Invoice.id == LedgerEntry.invoice_id)
        .join(Encounter, Encounter.id == Invoice.encounter_id)
        .where(LedgerEntry.organization_id == org, Invoice.invoice_kind == "opd",
               LedgerEntry.created_at >= start, LedgerEntry.created_at < end)
        .group_by(Encounter.provider_user_id)).all())
    ids = (set(enc) | set(rx) | set(q) | set(rev)) - {None}
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) \
        if ids else {}
    rows = []
    for uid in sorted(ids | ({None} if None in enc or None in rev else set()),
                      key=lambda i: names.get(i, "~")):
        c, pts = enc.get(uid, (0, 0))
        w, d = q.get(uid, (None, None))
        rows.append(DoctorPerfRow(
            user_id=uid, name=names.get(uid, "Unassigned") if uid else "Unassigned",
            consultations=c, patients=pts, prescriptions_signed=rx.get(uid, 0),
            avg_wait_minutes=round(float(w), 1) if w is not None else None,
            avg_consult_minutes=round(float(d), 1) if d is not None else None,
            revenue=round(float(rev.get(uid) or 0), 2)))
    rows.sort(key=lambda r: (-r.consultations, r.name))
    return DoctorPerfOut(date_from=d1, date_to=d2, rows=rows, note=(
        "Revenue is money collected on OPD bills linked to the doctor's consultation, "
        "less refunds, in the period. Wait = queue token to consultation start."))


@router.get("/profit", response_model=ProfitOut)
def profit(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    principal: Principal = Depends(require_permission("report.finance")),
    db: Session = Depends(get_db, scope="function"),
) -> ProfitOut:
    org = principal.organization_id
    d1, d2, start, end = _period(date_from, date_to)
    sums = {(k, t): float(v or 0) for k, t, v in db.execute(
        select(Invoice.invoice_kind, LedgerEntry.entry_type, func.sum(LedgerEntry.amount))
        .join(Invoice, Invoice.id == LedgerEntry.invoice_id)
        .where(LedgerEntry.organization_id == org,
               LedgerEntry.entry_type.in_(("payment", "refund")),
               LedgerEntry.created_at >= start, LedgerEntry.created_at < end)
        .group_by(Invoice.invoice_kind, LedgerEntry.entry_type)).all()}
    streams = []
    for s in STREAMS:
        got, back = sums.get((s, "payment"), 0.0), sums.get((s, "refund"), 0.0)
        streams.append(ProfitStream(stream=s, collected=round(got, 2), refunded=round(back, 2),
                                    net=round(got - back, 2)))
    revenue = round(sum(x.net for x in streams), 2)
    cogs = float(db.scalar(
        select(func.coalesce(func.sum(InvoiceItem.quantity * StockBatch.unit_cost), 0))
        .select_from(InvoiceItem)
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .join(StockBatch, StockBatch.id == InvoiceItem.batch_id)
        .where(InvoiceItem.organization_id == org, Invoice.invoice_kind == "pharmacy",
               Invoice.status.in_(("issued", "paid")),
               Invoice.issued_at >= start, Invoice.issued_at < end)) or 0)
    exp_rows = db.execute(
        select(Expense.category, func.sum(Expense.amount))
        .where(Expense.organization_id == org, Expense.status == "recorded",
               Expense.expense_date >= d1, Expense.expense_date <= d2)
        .group_by(Expense.category).order_by(func.sum(Expense.amount).desc())).all()
    expenses = round(sum(float(v or 0) for _, v in exp_rows), 2)
    gross = round(revenue - cogs, 2)
    return ProfitOut(
        date_from=d1, date_to=d2, streams=streams, revenue_net=revenue,
        pharmacy_cost_of_goods=round(cogs, 2), gross_profit=gross, expenses=expenses,
        expense_by_category=[{"category": c, "total": round(float(v or 0), 2)}
                             for c, v in exp_rows],
        net_profit=round(gross - expenses, 2),
        basis=("Cash basis: money collected less refunds, by the date received; pharmacy "
               "cost of goods at batch purchase cost for medicines billed in the period "
               "(returns not deducted); expenses as recorded. A management summary, not an "
               "audited statement; GST is not separated."))


def _initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p]
    return "".join(p[0].upper() for p in parts[:2]) or "—"


@display_router.get("", response_model=QueueDisplayOut)
def queue_display(
    branch_id: uuid.UUID,
    principal: Principal = Depends(require_permission("queue.read")),
    db: Session = Depends(get_db, scope="function"),
) -> QueueDisplayOut:
    org = principal.organization_id
    b = db.get(Branch, branch_id)
    if b is None or b.organization_id != org:
        raise HTTPException(status_code=404, detail="Branch not found")
    today = clinic_today()
    rows = db.execute(
        select(OpdQueueEntry, Patient.full_name)
        .join(Patient, Patient.id == OpdQueueEntry.patient_id)
        .where(OpdQueueEntry.organization_id == org, OpdQueueEntry.branch_id == branch_id,
               OpdQueueEntry.service_date == today,
               OpdQueueEntry.status.in_(("waiting", "called", "in_consultation")))
        .order_by(OpdQueueEntry.token_number)).all()
    docs = {e.doctor_user_id for e, _ in rows if e.doctor_user_id}
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(docs))).all()) \
        if docs else {}

    def row(e: OpdQueueEntry, n: str) -> QueueDisplayRow:
        return QueueDisplayRow(token_number=e.token_number, status=e.status,
                               doctor_name=names.get(e.doctor_user_id, ""),
                               patient_initials=_initials(n))
    serving = [row(e, n) for e, n in rows if e.status in ("called", "in_consultation")]
    waiting = [row(e, n) for e, n in rows if e.status == "waiting"]
    return QueueDisplayOut(branch_name=b.name, service_date=today, now_serving=serving,
                           waiting=waiting[:12], waiting_count=len(waiting),
                           generated_at=datetime.now(timezone.utc))
