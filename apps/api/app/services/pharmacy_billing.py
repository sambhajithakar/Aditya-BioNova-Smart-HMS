"""M9.1 pharmacy billing: pricing, GST-inclusive totals, numbering.

Indian retail pharmacy prices are GST-inclusive (MRP includes tax), so a sale
line is priced inclusive and the taxable value is backed out of it. Per line:

    gross    = quantity × unit_price          (inclusive)
    net      = gross − its share of the bill discount
    taxable  = round(net × 100 / (100 + rate))
    tax      = net − taxable                  (split equally into CGST and SGST)

The invoice stores ``total = Σ net``, ``tax_total = Σ tax``, ``discount``, and
``subtotal = total − tax_total + discount``. So the existing identity
``total = subtotal − discount + tax_total`` and every ledger rule still hold.

Price of a batch, in order:
1. the batch's selling price (set at goods receipt), or
2. cost × (1 + margin) × (1 + GST), where the margin is the product's or the
   organization's default, or
3. the MRP.

The result is never above the MRP. No price is invented: a batch with none of
these is refused.
"""
from __future__ import annotations

import uuid
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..db import org_wide
from ..models import StockBatch
from ..models_pharmacy import PharmacyProduct, PharmacySettings

CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def settings_for(db: Session, organization_id: uuid.UUID) -> PharmacySettings:
    """The saved policy, or an unsaved neutral default (margin 0, no discount)."""
    row = db.scalar(select(PharmacySettings).where(
        PharmacySettings.organization_id == organization_id))
    return row or PharmacySettings(organization_id=organization_id, default_margin_pct=0,
                                   max_discount_pct=0, round_to_rupee=False,
                                   require_rx_for_scheduled=True)


def products_for(db: Session, organization_id: uuid.UUID,
                 drug_ids: list[uuid.UUID]) -> dict[uuid.UUID, PharmacyProduct]:
    rows = db.scalars(select(PharmacyProduct).where(
        PharmacyProduct.organization_id == organization_id,
        PharmacyProduct.drug_id.in_(drug_ids))).all()
    return {r.drug_id: r for r in rows}


def unit_price(batch: StockBatch, product: PharmacyProduct | None,
               settings: PharmacySettings) -> Decimal | None:
    """GST-inclusive selling price per unit for this batch, or None."""
    mrp = money(batch.mrp or 0)
    if money(batch.selling_price or 0) > 0:
        price = money(batch.selling_price)
    else:
        margin = None
        if product is not None and product.margin_pct is not None:
            margin = Decimal(str(product.margin_pct))
        elif Decimal(str(settings.default_margin_pct or 0)) > 0:
            margin = Decimal(str(settings.default_margin_pct))
        cost = Decimal(str(batch.unit_cost or 0))
        gst = Decimal(str(product.gst_rate if product else 0))
        if margin is not None and cost > 0:
            price = money(cost * (1 + margin / 100) * (1 + gst / 100))
        elif mrp > 0:
            price = mrp
        else:
            return None
    if mrp > 0 and price > mrp:
        price = mrp  # the MRP is a legal ceiling
    return price


def inclusive_totals(lines: list[tuple[int, Decimal, Decimal]], discount: Decimal):
    """``lines = [(quantity, unit_price_incl, gst_rate)]`` →
    ``(gross_total, discount, taxable[], tax[], net[])``.

    The discount is shared across the lines by largest remainder, so the
    lines add up to the exact paisa."""
    gross = [money(Decimal(q) * money(p)) for q, p, _ in lines]
    gross_total = money(sum(gross, Decimal("0")))
    disc = money(discount)
    if disc > gross_total:
        raise HTTPException(status_code=422, detail="Discount exceeds the bill amount")
    shares = [Decimal("0.00")] * len(gross)
    if disc > 0 and gross_total > 0:
        exact = [disc * g / gross_total for g in gross]
        shares = [e.quantize(CENT, rounding=ROUND_DOWN) for e in exact]
        leftover = disc - sum(shares, Decimal("0"))
        order = sorted(range(len(gross)), key=lambda i: (-(exact[i] - shares[i]), -gross[i], i))
        while leftover > 0:
            for i in order:
                if leftover <= 0:
                    break
                if shares[i] + CENT <= gross[i]:
                    shares[i] += CENT
                    leftover -= CENT
    taxable, tax, net = [], [], []
    for (_, _, rate), g, share in zip(lines, gross, shares):
        n = money(g - share)
        t_able = (n * 100 / (100 + Decimal(str(rate)))).quantize(CENT, rounding=ROUND_HALF_UP)
        taxable.append(t_able)
        tax.append(money(n - t_able))
        net.append(n)
    return gross_total, disc, taxable, tax, net


def split_gst(tax: Decimal) -> tuple[Decimal, Decimal]:
    """Intra-state supply: CGST + SGST, halves (odd paisa to CGST)."""
    sgst = (money(tax) / 2).quantize(CENT, rounding=ROUND_DOWN)
    return money(tax) - sgst, sgst


def next_number(db: Session, organization_id: uuid.UUID, *, prefix: str, table: str,
                column: str) -> str:
    """PO-000001 / GRN-000001 / CN-000001 per organization (advisory lock)."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
               {"k": f"{prefix}:{organization_id}"})
    with org_wide(db):
        last = db.execute(
            text(f"SELECT max({column}) FROM {table} WHERE organization_id = :org"),  # noqa: S608
            {"org": organization_id}).scalar()
    seq = int(last.split("-")[-1]) + 1 if last else 1
    return f"{prefix}-{seq:06d}"


def on_hand_by_drug(db: Session, organization_id: uuid.UUID,
                    branch_id: uuid.UUID | None = None) -> dict[uuid.UUID, int]:
    q = select(StockBatch.drug_id, func.sum(StockBatch.quantity_on_hand)).where(
        StockBatch.organization_id == organization_id,
        StockBatch.status.in_(("active", "depleted")))
    if branch_id is not None:
        q = q.where(StockBatch.branch_id == branch_id)
    return {d: int(n or 0) for d, n in db.execute(q.group_by(StockBatch.drug_id)).all()}
