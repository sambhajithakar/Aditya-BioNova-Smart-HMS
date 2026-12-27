"""M9.2 IPD billing engine: bed days, the running bill, discount allocation.

Pure functions where possible (unit-testable without a database):
- ``bed_days``: which ward each billable day belongs to, under the OWNER's
  bed-day rule:
  - calendar_day: every calendar date of the stay, in the organization's
    time zone. The discharge date counts only if the owner says so, but a
    same-day stay is always one day. A transfer day belongs to the ward
    occupied at the end of that day (or at discharge).
  - per_24h: one day per started 24-hour block, where a final part-block
    counts only beyond the owner's grace hours. A stay is at least one day.
    Each block belongs to the ward occupied when the block starts.
- ``allocate``: shares a discount over lines by largest remainder (paise),
  so the parts always add up exactly.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Admission, AdmissionTransfer, Bed, Organization, Ward
from ..models_ipd import IpdAdmissionPackage, IpdBillingSettings, IpdCharge, IpdDeposit, \
    IpdDiscount, IpdTariffItem

CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def tax_of(amount: Decimal, rate) -> Decimal:
    return money(amount * Decimal(str(rate or 0)) / 100)


# --- bed days ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Segment:
    ward_id: uuid.UUID
    start: datetime
    end: datetime


def ward_at(segments: list[Segment], moment: datetime) -> uuid.UUID:
    """The ward occupied at ``moment`` (clamped to the stay)."""
    for seg in segments:
        if seg.start <= moment < seg.end:
            return seg.ward_id
    return segments[-1].ward_id if moment >= segments[-1].end else segments[0].ward_id


def bed_days(segments: list[Segment], *, rule: str, grace_hours: int,
             count_discharge_day: bool, tz: ZoneInfo) -> list[tuple[date, uuid.UUID]]:
    """[(day label, ward)] for every billable day of the stay."""
    if not segments:
        return []
    start, end = segments[0].start, segments[-1].end
    if end <= start:
        end = start + timedelta(seconds=1)
    if rule == "per_24h":
        hours = (end - start).total_seconds() / 3600
        full, part = int(hours // 24), hours - 24 * int(hours // 24)
        n = max(1, full + (1 if part > grace_hours else 0))
        return [((start + timedelta(days=i)).astimezone(tz).date(),
                 ward_at(segments, start + timedelta(days=i))) for i in range(n)]
    # calendar_day
    first, last = start.astimezone(tz).date(), end.astimezone(tz).date()
    days: list[date] = []
    d = first
    while d <= last:
        days.append(d)
        d += timedelta(days=1)
    if len(days) > 1 and not count_discharge_day:
        days = days[:-1]
    out = []
    for d in days:
        day_end = datetime.combine(d + timedelta(days=1), datetime.min.time(), tz) \
            - timedelta(microseconds=1)
        out.append((d, ward_at(segments, min(day_end, end - timedelta(microseconds=1)))))
    return out


def stay_segments(db: Session, adm: Admission, until: datetime) -> list[Segment]:
    """Ward history of a stay from the append-only transfer ledger."""
    transfers = db.scalars(select(AdmissionTransfer).where(
        AdmissionTransfer.admission_id == adm.id).order_by(AdmissionTransfer.created_at,
                                                           AdmissionTransfer.id)).all()
    bed_ward = {b.id: b.ward_id for b in db.scalars(select(Bed).where(Bed.id.in_(
        {adm.bed_id} | {t.from_bed_id for t in transfers} | {t.to_bed_id for t in transfers})))}
    end = adm.discharged_at or until
    segs: list[Segment] = []
    cursor = adm.admitted_at
    ward = bed_ward.get(transfers[0].from_bed_id, adm.ward_id) if transfers else adm.ward_id
    for t in transfers:
        if t.created_at > cursor:
            segs.append(Segment(ward, cursor, min(t.created_at, end)))
        cursor = max(cursor, t.created_at)
        ward = bed_ward.get(t.to_bed_id, ward)
    segs.append(Segment(ward, cursor, max(end, cursor)))
    return [s for s in segs if s.end > s.start] or [Segment(ward, adm.admitted_at, end)]


# --- discount allocation ------------------------------------------------------------------
def allocate(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Split ``total`` over ``weights`` in paise; the parts add up exactly."""
    base = sum(weights, Decimal("0"))
    if total <= 0 or base <= 0:
        return [Decimal("0.00")] * len(weights)
    paise = int((money(total) * 100).to_integral_value())
    raw = [Decimal(paise) * w / base for w in weights]
    parts = [int(r) for r in raw]
    order = sorted(range(len(weights)), key=lambda i: (raw[i] - parts[i]), reverse=True)
    for i in order[: paise - sum(parts)]:
        parts[i] += 1
    return [Decimal(p) / 100 for p in parts]


# --- the running bill ---------------------------------------------------------------------
@dataclass
class Line:
    key: str
    category: str
    description: str
    quantity: Decimal
    unit_rate: Decimal
    gst_rate: Decimal
    amount: Decimal
    tax: Decimal
    included_in_package: bool = False
    sac_code: str = ""
    charge_id: uuid.UUID | None = None


@dataclass
class Bill:
    configured: bool
    bed_days: int
    unpriced_wards: list[str]
    lines: list[Line]
    subtotal: Decimal
    discount: Decimal
    tax_total: Decimal
    total: Decimal
    deposits: Decimal
    pending_discounts: Decimal
    package: str | None
    # per billable line, after the discount: (line, discount share, tax)
    billable: list[tuple[Line, Decimal, Decimal]] = field(default_factory=list)


def settings_for(db: Session, org: uuid.UUID) -> IpdBillingSettings | None:
    return db.scalar(select(IpdBillingSettings).where(IpdBillingSettings.organization_id == org))


def org_tz(db: Session, org: uuid.UUID) -> ZoneInfo:
    name = db.scalar(select(Organization.timezone).where(Organization.id == org))
    try:
        return ZoneInfo(name or "Asia/Kolkata")
    except Exception:  # an unknown zone name must not break billing
        return ZoneInfo("Asia/Kolkata")


def net_deposits(db: Session, adm_id: uuid.UUID) -> Decimal:
    rows = db.execute(select(IpdDeposit.kind, func.sum(IpdDeposit.amount)).where(
        IpdDeposit.admission_id == adm_id).group_by(IpdDeposit.kind)).all()
    got = {k: money(v) for k, v in rows}
    return money(got.get("deposit", 0) - got.get("refund", 0))


def compute_bill(db: Session, adm: Admission, *, now: datetime | None = None) -> Bill:
    org = adm.organization_id
    now = now or datetime.now(timezone.utc)
    settings = settings_for(db, org)
    lines: list[Line] = []
    unpriced: list[str] = []
    n_days = 0

    # 1. bed days (only under the owner's rule)
    if settings is not None:
        days = bed_days(stay_segments(db, adm, now), rule=settings.bed_day_rule,
                        grace_hours=settings.grace_hours,
                        count_discharge_day=settings.count_discharge_day, tz=org_tz(db, org))
        n_days = len(days)
        wards = {w.id: w for w in db.scalars(select(Ward).where(
            Ward.id.in_({w for _, w in days})))}
        tariffs = {t.id: t for t in db.scalars(select(IpdTariffItem).where(IpdTariffItem.id.in_(
            {w.room_tariff_id for w in wards.values() if w.room_tariff_id})))}
        run: list[tuple[uuid.UUID, list[date]]] = []  # consecutive days per ward
        for d, ward_id in days:
            if run and run[-1][0] == ward_id:
                run[-1][1].append(d)
            else:
                run.append((ward_id, [d]))
        for ward_id, ds in run:
            ward = wards[ward_id]
            tariff = tariffs.get(ward.room_tariff_id) if ward.room_tariff_id else None
            if tariff is None:
                if ward.name not in unpriced:
                    unpriced.append(ward.name)
                continue
            qty = Decimal(len(ds))
            amount = money(qty * money(tariff.rate))
            lines.append(Line(
                key=f"bed:{tariff.id}:{ds[0].isoformat()}", category="room",
                description=(f"{tariff.name} — {ward.name}, {ds[0].strftime('%d %b')}"
                             f"{'' if len(ds) == 1 else ' to ' + ds[-1].strftime('%d %b')}"),
                quantity=qty, unit_rate=money(tariff.rate), gst_rate=Decimal(str(tariff.gst_rate)),
                amount=amount, tax=tax_of(amount, tariff.gst_rate), sac_code=tariff.sac_code))

    # 2. posted charges
    for c in db.scalars(select(IpdCharge).where(
            IpdCharge.admission_id == adm.id, IpdCharge.status == "active").order_by(
            IpdCharge.service_date, IpdCharge.created_at)).all():
        sac = ""
        if c.tariff_item_id:
            sac = db.scalar(select(IpdTariffItem.sac_code).where(
                IpdTariffItem.id == c.tariff_item_id)) or ""
        lines.append(Line(key=f"charge:{c.id}", category=c.category, description=c.description,
                          quantity=Decimal(str(c.quantity)), unit_rate=money(c.unit_rate),
                          gst_rate=Decimal(str(c.gst_rate)), amount=money(c.amount),
                          tax=money(c.tax), sac_code=sac, charge_id=c.id))

    # 3. package: covered categories are shown but not billed again
    pkg = db.scalar(select(IpdAdmissionPackage).where(
        IpdAdmissionPackage.admission_id == adm.id, IpdAdmissionPackage.status == "active"))
    if pkg is not None:
        covered = set(pkg.covered_categories or [])
        for ln in lines:
            if ln.category in covered:
                ln.included_in_package = True
        price = money(pkg.price)
        lines.append(Line(key=f"package:{pkg.id}", category="other",
                          description=f"Package: {pkg.name}", quantity=Decimal(1),
                          unit_rate=price, gst_rate=Decimal(str(pkg.gst_rate)), amount=price,
                          tax=tax_of(price, pkg.gst_rate)))

    # 4. discounts (approved only) over billable lines, then tax on what is left
    billable = [ln for ln in lines if not ln.included_in_package]
    subtotal = money(sum((ln.amount for ln in billable), Decimal("0")))
    approved = money(db.scalar(select(func.coalesce(func.sum(IpdDiscount.amount), 0)).where(
        IpdDiscount.admission_id == adm.id, IpdDiscount.status == "approved")))
    pending = money(db.scalar(select(func.coalesce(func.sum(IpdDiscount.amount), 0)).where(
        IpdDiscount.admission_id == adm.id, IpdDiscount.status == "pending")))
    discount = min(approved, subtotal)
    shares = allocate(discount, [ln.amount for ln in billable])
    # a line without a discount share keeps its own tax (pharmacy lines carry the exact
    # tax inside their GST-inclusive price); otherwise tax the discounted base
    rows = [(ln, s, ln.tax if s == 0 else tax_of(ln.amount - s, ln.gst_rate))
            for ln, s in zip(billable, shares)]
    tax_total = money(sum((t for _, _, t in rows), Decimal("0")))
    return Bill(configured=settings is not None, bed_days=n_days, unpriced_wards=unpriced,
                lines=lines, subtotal=subtotal, discount=discount, tax_total=tax_total,
                total=money(subtotal - discount + tax_total), deposits=net_deposits(db, adm.id),
                pending_discounts=pending, package=pkg.name if pkg else None, billable=rows)
