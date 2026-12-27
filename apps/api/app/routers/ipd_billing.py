"""M9.2 IPD billing: tariff, room categories, packages, charges, advances,
discounts with approval, the running bill, settlement, credit notes, reports.

Rules:
- Every price and the bed-day rule are the hospital owner's data. Without
  saved settings the bill shows no bed charges and settlement is refused.
- Charges are never deleted, only voided with a reason.
- A stay is settled once, into one IPD invoice. After that the bill is
  frozen; corrections are credit notes.
- Advances are immutable receipts. At settlement they are applied as
  payments on the invoice; any excess is refunded on a receipt.
- A discount needs approval by a holder of ``ipd.discount_approve`` other
  than the requester, within the owner's limit.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session

from ..auditing import record_event
from ..db import get_db
from ..deps import Principal, get_client_ip, get_correlation_id, require_permission
from ..models import (
    Admission,
    Bed,
    Dispense,
    DispenseItem,
    DrugCatalog,
    Invoice,
    InvoiceItem,
    LabOrder,
    LabOrderItem,
    LabTestCatalog,
    Patient,
    Payment,
    Refund,
    StockBatch,
    Ward,
)
from ..models_ipd import (
    IpdAdmissionPackage,
    IpdBillingSettings,
    IpdCharge,
    IpdDeposit,
    IpdDiscount,
    IpdPackage,
    IpdTariffItem,
)
from ..models_pharmacy import CreditNote
from ..schemas import InvoiceDetailOut, InvoiceItemOut, PaymentOut
from ..schemas_ipd import (
    ApplyPackageIn,
    BillLine,
    BillOut,
    ChargeIn,
    ChargeOut,
    DepositIn,
    DepositOut,
    DiscountDecisionIn,
    DiscountIn,
    DiscountOut,
    IpdCreditNoteIn,
    IpdSettingsIn,
    IpdSettingsOut,
    PackageIn,
    PackageOut,
    PostLabIn,
    PostPharmacyIn,
    PostResultOut,
    SettleIn,
    TariffIn,
    TariffOut,
    TariffPatch,
    VoidIn,
    WardRoomIn,
)
from ..services import pharmacy_billing as pharm
from ..services.billing import (
    assert_ledger_consistent,
    balance_due,
    net_total,
    next_invoice_number,
    post_ledger,
    refund_total_for_payment,
)
from ..services.clinical import idempotent_replay, idempotent_store
from ..services.ipd_billing import compute_bill, money, net_deposits, org_tz, settings_for
from ..services.pharmacy_billing import next_number

router = APIRouter(prefix="/ipd", tags=["ipd-billing"])
MAX_LIMIT = 200
ITEM_TYPE = {"lab": "lab", "pharmacy": "pharmacy", "procedure": "procedure",
             "doctor_visit": "consultation"}


def _audit(db: Session, principal: Principal, request: Request, action: str,
           resource_type: str, resource_id: uuid.UUID, metadata: dict) -> None:
    record_event(db, action=action, organization_id=str(principal.organization_id),
                 actor_user_id=str(principal.user_id), resource_type=resource_type,
                 resource_id=str(resource_id), metadata=metadata,
                 correlation_id=get_correlation_id(request), ip_address=get_client_ip(request))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _admission(db: Session, principal: Principal, admission_id: uuid.UUID, *,
               lock: bool = False) -> Admission:
    stmt = select(Admission).where(Admission.id == admission_id,
                                   Admission.organization_id == principal.organization_id)
    adm = db.scalar(stmt.with_for_update() if lock else stmt)
    if adm is None:
        raise HTTPException(status_code=404, detail="Admission not found")
    return adm


def _settled_invoice(db: Session, adm: Admission) -> Invoice | None:
    return db.scalar(select(Invoice).where(Invoice.admission_id == adm.id))


def _open_for_billing(db: Session, principal: Principal, admission_id: uuid.UUID) -> Admission:
    """Lock the stay; refuse once it has been settled."""
    adm = _admission(db, principal, admission_id, lock=True)
    if _settled_invoice(db, adm) is not None:
        raise HTTPException(status_code=409, detail=(
            "This stay is settled; its bill is frozen. Use a credit note for corrections."))
    return adm


def _during_stay(adm: Admission, moment: datetime) -> bool:
    return adm.admitted_at <= moment <= (adm.discharged_at or _now())


# --- settings ---------------------------------------------------------------------------
def _settings_out(row: IpdBillingSettings | None) -> IpdSettingsOut:
    if row is None:
        return IpdSettingsOut(configured=False)
    return IpdSettingsOut(configured=True, bed_day_rule=row.bed_day_rule,
                          grace_hours=row.grace_hours,
                          count_discharge_day=row.count_discharge_day,
                          max_discount_pct=float(row.max_discount_pct))


@router.get("/billing/settings", response_model=IpdSettingsOut)
def get_settings(principal: Principal = Depends(require_permission("ipd.billing")),
                 db: Session = Depends(get_db, scope="function")) -> IpdSettingsOut:
    return _settings_out(settings_for(db, principal.organization_id))


@router.put("/billing/settings", response_model=IpdSettingsOut)
def put_settings(payload: IpdSettingsIn, request: Request,
                 principal: Principal = Depends(require_permission("ipd.tariff")),
                 db: Session = Depends(get_db, scope="function")) -> IpdSettingsOut:
    """The owner's bed-day rule and discount limit. A change applies to every
    stay not yet settled (settled invoices are frozen)."""
    row = settings_for(db, principal.organization_id)
    before = _settings_out(row).model_dump()
    if row is None:
        row = IpdBillingSettings(organization_id=principal.organization_id)
        db.add(row)
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    row.updated_by = principal.user_id
    row.updated_at = _now()
    db.flush()
    _audit(db, principal, request, "ipd.settings.update", "ipd_billing_settings", row.id,
           {"before": before, "after": payload.model_dump()})
    return _settings_out(row)


# --- tariff ------------------------------------------------------------------------------
@router.get("/tariff", response_model=list[TariffOut])
def list_tariff(category: str | None = None, include_inactive: bool = False,
                principal: Principal = Depends(require_permission("ipd.billing")),
                db: Session = Depends(get_db, scope="function")) -> list[TariffOut]:
    stmt = select(IpdTariffItem).where(
        IpdTariffItem.organization_id == principal.organization_id)
    if category:
        stmt = stmt.where(IpdTariffItem.category == category)
    if not include_inactive:
        stmt = stmt.where(IpdTariffItem.is_active.is_(True))
    return [TariffOut.model_validate(t) for t in db.scalars(
        stmt.order_by(IpdTariffItem.category, IpdTariffItem.name)).all()]


@router.post("/tariff", response_model=TariffOut, status_code=status.HTTP_201_CREATED)
def create_tariff(payload: TariffIn, request: Request,
                  principal: Principal = Depends(require_permission("ipd.tariff")),
                  db: Session = Depends(get_db, scope="function")) -> TariffOut:
    org = principal.organization_id
    if db.scalar(select(IpdTariffItem.id).where(IpdTariffItem.organization_id == org,
                                                IpdTariffItem.code == payload.code)):
        raise HTTPException(status_code=409, detail="A tariff item with this code exists")
    if payload.lab_test_id is not None:
        if payload.category != "lab":
            raise HTTPException(status_code=422, detail="Only a lab tariff can name a lab test")
        if db.get(LabTestCatalog, payload.lab_test_id) is None:
            raise HTTPException(status_code=422, detail="Unknown lab test")
        if db.scalar(select(IpdTariffItem.id).where(
                IpdTariffItem.organization_id == org,
                IpdTariffItem.lab_test_id == payload.lab_test_id)):
            raise HTTPException(status_code=409, detail="This lab test already has a tariff")
    if payload.category == "room" and payload.unit != "day":
        raise HTTPException(status_code=422, detail="A room tariff is charged per day")
    row = IpdTariffItem(organization_id=org, **payload.model_dump())
    db.add(row)
    db.flush()
    _audit(db, principal, request, "ipd.tariff.create", "ipd_tariff_item", row.id,
           {"code": row.code, "rate": str(row.rate), "category": row.category})
    return TariffOut.model_validate(row)


@router.patch("/tariff/{tariff_id}", response_model=TariffOut)
def update_tariff(tariff_id: uuid.UUID, payload: TariffPatch, request: Request,
                  principal: Principal = Depends(require_permission("ipd.tariff")),
                  db: Session = Depends(get_db, scope="function")) -> TariffOut:
    """A rate change applies to charges posted from now on and to bed days of
    stays not yet settled. Posted charges keep the rate they were posted at."""
    row = db.scalar(select(IpdTariffItem).where(
        IpdTariffItem.id == tariff_id,
        IpdTariffItem.organization_id == principal.organization_id).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Tariff item not found")
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    before = {k: str(getattr(row, k)) for k in changes}
    for k, v in changes.items():
        setattr(row, k, v)
    row.updated_at = _now()
    db.flush()
    _audit(db, principal, request, "ipd.tariff.update", "ipd_tariff_item", row.id,
           {"before": before, "after": {k: str(v) for k, v in changes.items()}})
    return TariffOut.model_validate(row)


@router.put("/wards/{ward_id}/room-tariff", response_model=dict)
def set_ward_room(ward_id: uuid.UUID, payload: WardRoomIn, request: Request,
                  principal: Principal = Depends(require_permission("ipd.tariff")),
                  db: Session = Depends(get_db, scope="function")) -> dict:
    """Give a ward its room category (a 'room' tariff item: the daily bed charge)."""
    ward = db.scalar(select(Ward).where(
        Ward.id == ward_id, Ward.organization_id == principal.organization_id).with_for_update())
    if ward is None:
        raise HTTPException(status_code=404, detail="Ward not found")
    if payload.room_tariff_id is not None:
        t = db.scalar(select(IpdTariffItem).where(
            IpdTariffItem.id == payload.room_tariff_id,
            IpdTariffItem.organization_id == principal.organization_id))
        if t is None or t.category != "room" or not t.is_active:
            raise HTTPException(status_code=422, detail="Choose an active 'room' tariff item")
    before = ward.room_tariff_id
    ward.room_tariff_id = payload.room_tariff_id
    db.flush()
    _audit(db, principal, request, "ipd.ward.room_tariff", "ward", ward.id,
           {"before": str(before) if before else None,
            "after": str(payload.room_tariff_id) if payload.room_tariff_id else None})
    return {"ward_id": str(ward.id), "room_tariff_id":
            str(ward.room_tariff_id) if ward.room_tariff_id else None}


@router.get("/billing/room-tariffs", response_model=list[dict])
def list_ward_rooms(principal: Principal = Depends(require_permission("ipd.billing")),
                    db: Session = Depends(get_db, scope="function")) -> list[dict]:
    rows = db.execute(select(Ward, IpdTariffItem).outerjoin(
        IpdTariffItem, IpdTariffItem.id == Ward.room_tariff_id).where(
        Ward.organization_id == principal.organization_id).order_by(Ward.name)).all()
    return [{"ward_id": str(w.id), "ward_name": w.name, "ward_type": w.ward_type,
             "branch_id": str(w.branch_id),
             "room_tariff_id": str(t.id) if t else None,
             "room_name": t.name if t else None,
             "rate": float(t.rate) if t else None} for w, t in rows]


# --- packages -----------------------------------------------------------------------------
@router.get("/packages", response_model=list[PackageOut])
def list_packages(include_inactive: bool = False,
                  principal: Principal = Depends(require_permission("ipd.billing")),
                  db: Session = Depends(get_db, scope="function")) -> list[PackageOut]:
    stmt = select(IpdPackage).where(IpdPackage.organization_id == principal.organization_id)
    if not include_inactive:
        stmt = stmt.where(IpdPackage.is_active.is_(True))
    return [PackageOut.model_validate(p) for p in db.scalars(stmt.order_by(IpdPackage.name))]


@router.post("/packages", response_model=PackageOut, status_code=status.HTTP_201_CREATED)
def create_package(payload: PackageIn, request: Request,
                   principal: Principal = Depends(require_permission("ipd.tariff")),
                   db: Session = Depends(get_db, scope="function")) -> PackageOut:
    org = principal.organization_id
    if db.scalar(select(IpdPackage.id).where(IpdPackage.organization_id == org,
                                             IpdPackage.code == payload.code)):
        raise HTTPException(status_code=409, detail="A package with this code exists")
    row = IpdPackage(organization_id=org, **payload.model_dump())
    db.add(row)
    db.flush()
    _audit(db, principal, request, "ipd.package.create", "ipd_package", row.id,
           {"code": row.code, "price": str(row.price), "covers": row.covered_categories})
    return PackageOut.model_validate(row)


@router.patch("/packages/{package_id}", response_model=PackageOut)
def update_package(package_id: uuid.UUID, payload: PackageIn, request: Request,
                   principal: Principal = Depends(require_permission("ipd.tariff")),
                   db: Session = Depends(get_db, scope="function")) -> PackageOut:
    """Stays that already carry the package keep the price frozen on them."""
    row = db.scalar(select(IpdPackage).where(
        IpdPackage.id == package_id,
        IpdPackage.organization_id == principal.organization_id).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Package not found")
    if payload.code != row.code:
        raise HTTPException(status_code=422, detail="A package code cannot change")
    before = PackageOut.model_validate(row).model_dump(mode="json")
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    row.updated_at = _now()
    db.flush()
    _audit(db, principal, request, "ipd.package.update", "ipd_package", row.id,
           {"before": before, "after": payload.model_dump(mode="json")})
    return PackageOut.model_validate(row)


@router.post("/admissions/{admission_id}/package", response_model=dict,
             status_code=status.HTTP_201_CREATED)
def apply_package(admission_id: uuid.UUID, payload: ApplyPackageIn, request: Request,
                  principal: Principal = Depends(require_permission("ipd.billing")),
                  db: Session = Depends(get_db, scope="function")) -> dict:
    adm = _open_for_billing(db, principal, admission_id)
    pkg = db.scalar(select(IpdPackage).where(
        IpdPackage.id == payload.package_id,
        IpdPackage.organization_id == principal.organization_id))
    if pkg is None or not pkg.is_active:
        raise HTTPException(status_code=422, detail="Choose an active package")
    if db.scalar(select(IpdAdmissionPackage.id).where(
            IpdAdmissionPackage.admission_id == adm.id,
            IpdAdmissionPackage.status == "active")):
        raise HTTPException(status_code=409, detail=(
            "This stay already has a package; remove it first"))
    row = IpdAdmissionPackage(organization_id=adm.organization_id, admission_id=adm.id,
                              package_id=pkg.id, name=pkg.name, price=pkg.price,
                              gst_rate=pkg.gst_rate,
                              covered_categories=list(pkg.covered_categories),
                              created_by=principal.user_id)
    db.add(row)
    db.flush()
    _audit(db, principal, request, "ipd.package.apply", "admission", adm.id,
           {"package": pkg.code, "price": str(pkg.price)})
    return {"id": str(row.id), "name": row.name, "price": float(row.price),
            "covered_categories": row.covered_categories}


@router.post("/admissions/{admission_id}/package/void", response_model=dict)
def void_package(admission_id: uuid.UUID, payload: VoidIn, request: Request,
                 principal: Principal = Depends(require_permission("ipd.billing")),
                 db: Session = Depends(get_db, scope="function")) -> dict:
    adm = _open_for_billing(db, principal, admission_id)
    row = db.scalar(select(IpdAdmissionPackage).where(
        IpdAdmissionPackage.admission_id == adm.id,
        IpdAdmissionPackage.status == "active").with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="This stay has no package")
    row.status, row.void_reason = "void", payload.reason
    row.voided_by, row.voided_at = principal.user_id, _now()
    db.flush()
    _audit(db, principal, request, "ipd.package.void", "admission", adm.id,
           {"package": row.name, "reason": payload.reason})
    return {"id": str(row.id), "status": row.status}


# --- charges ------------------------------------------------------------------------------
def _tz_today(db: Session, org: uuid.UUID) -> date:
    return _now().astimezone(org_tz(db, org)).date()


@router.post("/admissions/{admission_id}/charges", response_model=ChargeOut,
             status_code=status.HTTP_201_CREATED)
def post_charge(admission_id: uuid.UUID, payload: ChargeIn, request: Request,
                idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                principal: Principal = Depends(require_permission("ipd.charge")),
                db: Session = Depends(get_db, scope="function")) -> ChargeOut:
    """Post a tariff item (its own rate and GST apply) or an ad-hoc line."""
    body = payload.model_dump(mode="json")
    endpoint = f"POST /ipd/admissions/{admission_id}/charges"
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=endpoint, payload=body)
    if replay:
        return ChargeOut.model_validate(replay["body"])
    adm = _open_for_billing(db, principal, admission_id)
    org = adm.organization_id
    service_date = payload.service_date or _tz_today(db, org)
    first = adm.admitted_at.date() - timedelta(days=1)
    last = (adm.discharged_at or _now()).date() + timedelta(days=1)
    if not first <= service_date <= last:
        raise HTTPException(status_code=422, detail="The service date is outside this stay")
    qty = Decimal(str(payload.quantity))
    if payload.tariff_item_id is not None:
        if payload.unit_rate is not None or payload.category or payload.description:
            raise HTTPException(status_code=422, detail=(
                "Give a tariff item, or an ad-hoc line (category, description, rate), not both"))
        t = db.scalar(select(IpdTariffItem).where(IpdTariffItem.id == payload.tariff_item_id,
                                                  IpdTariffItem.organization_id == org))
        if t is None or not t.is_active:
            raise HTTPException(status_code=422, detail="Choose an active tariff item")
        if t.category == "room":
            raise HTTPException(status_code=422, detail=(
                "Bed days are charged from the ward's room category, not posted"))
        category, rate, gst = t.category, money(t.rate), Decimal(str(t.gst_rate))
        description = t.name + (f" — {payload.note}" if payload.note else "")
    else:
        if payload.unit_rate is None or not payload.category or not payload.description:
            raise HTTPException(status_code=422, detail=(
                "An ad-hoc line needs a category, a description and a rate"))
        if payload.category == "room":
            raise HTTPException(status_code=422, detail="Bed days cannot be posted by hand")
        category, rate = payload.category, money(payload.unit_rate)
        gst, description = Decimal(str(payload.gst_rate)), payload.description
    amount = money(qty * rate)
    row = IpdCharge(organization_id=org, admission_id=adm.id,
                    tariff_item_id=payload.tariff_item_id, category=category,
                    description=description[:200], quantity=qty, unit_rate=rate, gst_rate=gst,
                    amount=amount, tax=money(amount * gst / 100), service_date=service_date,
                    source="manual", created_by=principal.user_id)
    db.add(row)
    db.flush()
    _audit(db, principal, request, "ipd.charge.post", "admission", adm.id,
           {"charge_id": str(row.id), "category": category, "amount": str(amount)})
    out = ChargeOut.model_validate(row)
    idempotent_store(db, organization_id=org, key=idempotency_key, endpoint=endpoint,
                     payload=body, status=201, body=out.model_dump(mode="json"))
    return out


@router.post("/charges/{charge_id}/void", response_model=ChargeOut)
def void_charge(charge_id: uuid.UUID, payload: VoidIn, request: Request,
                principal: Principal = Depends(require_permission("ipd.charge")),
                db: Session = Depends(get_db, scope="function")) -> ChargeOut:
    row = db.scalar(select(IpdCharge).where(
        IpdCharge.id == charge_id,
        IpdCharge.organization_id == principal.organization_id).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Charge not found")
    _open_for_billing(db, principal, row.admission_id)
    if row.status != "active":
        raise HTTPException(status_code=409, detail="This charge is already void")
    row.status, row.void_reason = "void", payload.reason
    row.voided_by, row.voided_at = principal.user_id, _now()
    db.flush()
    _audit(db, principal, request, "ipd.charge.void", "admission", row.admission_id,
           {"charge_id": str(row.id), "amount": str(row.amount), "reason": payload.reason})
    return ChargeOut.model_validate(row)


@router.post("/admissions/{admission_id}/charges/from-lab", response_model=PostResultOut)
def post_lab(admission_id: uuid.UUID, payload: PostLabIn, request: Request,
             principal: Principal = Depends(require_permission("ipd.charge")),
             db: Session = Depends(get_db, scope="function")) -> PostResultOut:
    """Post a lab order of this patient, ordered during the stay. Each test is
    priced from the lab tariff item that names it; a test posts once."""
    adm = _open_for_billing(db, principal, admission_id)
    org = adm.organization_id
    order = db.scalar(select(LabOrder).where(LabOrder.id == payload.lab_order_id,
                                             LabOrder.organization_id == org))
    if order is None or order.patient_id != adm.patient_id:
        raise HTTPException(status_code=404, detail="Lab order not found for this patient")
    if not _during_stay(adm, order.created_at):
        raise HTTPException(status_code=422, detail="This lab order was not placed during the stay")
    items = db.scalars(select(LabOrderItem).where(
        LabOrderItem.order_id == order.id, LabOrderItem.status != "cancelled")).all()
    tariffs = {t.lab_test_id: t for t in db.scalars(select(IpdTariffItem).where(
        IpdTariffItem.organization_id == org, IpdTariffItem.is_active.is_(True),
        IpdTariffItem.lab_test_id.in_([i.test_id for i in items])))} if items else {}
    missing = [i for i in items if i.test_id not in tariffs]
    if missing:
        names = db.scalars(select(LabTestCatalog.name).where(
            LabTestCatalog.id.in_([i.test_id for i in missing]))).all()
        raise HTTPException(status_code=422, detail=(
            "No IPD lab tariff for: " + ", ".join(sorted(names))))
    done = set(db.scalars(select(IpdCharge.source_ref).where(
        IpdCharge.source == "lab", IpdCharge.status == "active",
        IpdCharge.source_ref.in_([i.id for i in items])))) if items else set()
    posted: list[IpdCharge] = []
    service_date = order.created_at.date()
    for it in items:
        if it.id in done:
            continue
        t = tariffs[it.test_id]
        amount = money(t.rate)
        row = IpdCharge(organization_id=org, admission_id=adm.id, tariff_item_id=t.id,
                        category="lab", description=t.name[:200], quantity=Decimal(1),
                        unit_rate=money(t.rate), gst_rate=t.gst_rate, amount=amount,
                        tax=money(amount * Decimal(str(t.gst_rate)) / 100),
                        service_date=service_date, source="lab", source_ref=it.id,
                        created_by=principal.user_id)
        db.add(row)
        posted.append(row)
    db.flush()
    if posted:
        _audit(db, principal, request, "ipd.charge.from_lab", "admission", adm.id,
               {"lab_order_id": str(order.id), "posted": len(posted)})
    return PostResultOut(posted=[ChargeOut.model_validate(r) for r in posted],
                         skipped=len(items) - len(posted))


@router.post("/admissions/{admission_id}/charges/from-pharmacy", response_model=PostResultOut)
def post_pharmacy(admission_id: uuid.UUID, payload: PostPharmacyIn, request: Request,
                  principal: Principal = Depends(require_permission("ipd.charge")),
                  db: Session = Depends(get_db, scope="function")) -> PostResultOut:
    """Post a ward dispense of this patient, made during the stay, at the
    pharmacy's own selling price (GST-inclusive, capped at MRP). A counter
    sale already has its own invoice and cannot be posted."""
    adm = _open_for_billing(db, principal, admission_id)
    org = adm.organization_id
    disp = db.scalar(select(Dispense).where(Dispense.id == payload.dispense_id,
                                            Dispense.organization_id == org))
    if disp is None or disp.patient_id != adm.patient_id:
        raise HTTPException(status_code=404, detail="Dispense not found for this patient")
    if not _during_stay(adm, disp.created_at):
        raise HTTPException(status_code=422, detail="This dispense was not made during the stay")
    if db.scalar(select(Invoice.id).where(Invoice.dispense_id == disp.id)):
        raise HTTPException(status_code=409, detail=(
            "This dispense was billed at the pharmacy counter"))
    items = db.scalars(select(DispenseItem).where(DispenseItem.dispense_id == disp.id)).all()
    done = set(db.scalars(select(IpdCharge.source_ref).where(
        IpdCharge.source == "pharmacy", IpdCharge.status == "active",
        IpdCharge.source_ref.in_([i.id for i in items])))) if items else set()
    settings = pharm.settings_for(db, org)
    products = pharm.products_for(db, org, [i.drug_id for i in items])
    batches = {b.id: b for b in db.scalars(select(StockBatch).where(
        StockBatch.id.in_([i.batch_id for i in items])))} if items else {}
    names = {d.id: d for d in db.scalars(select(DrugCatalog).where(
        DrugCatalog.id.in_([i.drug_id for i in items])))} if items else {}
    posted: list[IpdCharge] = []
    for it in items:
        if it.id in done:
            continue
        batch = batches[it.batch_id]
        price = pharm.unit_price(batch, products.get(it.drug_id), settings)
        if price is None:
            raise HTTPException(status_code=422, detail=(
                f"No price for batch {batch.batch_number}: set its selling price or MRP"))
        gst = Decimal(str(products[it.drug_id].gst_rate)) if it.drug_id in products \
            else Decimal("0")
        gross = money(price * it.quantity)
        amount = money(gross * 100 / (100 + gst))  # GST-inclusive -> pre-tax
        drug = names.get(it.drug_id)
        label = drug.generic_name if drug else "Medicine"
        row = IpdCharge(organization_id=org, admission_id=adm.id, category="pharmacy",
                        description=f"{label} (batch {batch.batch_number})"[:200],
                        quantity=Decimal(it.quantity), unit_rate=money(amount / it.quantity),
                        gst_rate=gst, amount=amount, tax=money(gross - amount),
                        service_date=disp.created_at.date(), source="pharmacy",
                        source_ref=it.id, created_by=principal.user_id)
        db.add(row)
        posted.append(row)
    db.flush()
    if posted:
        _audit(db, principal, request, "ipd.charge.from_pharmacy", "admission", adm.id,
               {"dispense_id": str(disp.id), "posted": len(posted)})
    return PostResultOut(posted=[ChargeOut.model_validate(r) for r in posted],
                         skipped=len(items) - len(posted))


# --- advances -----------------------------------------------------------------------------
@router.post("/admissions/{admission_id}/deposits", response_model=DepositOut,
             status_code=status.HTTP_201_CREATED)
def take_deposit(admission_id: uuid.UUID, payload: DepositIn, request: Request,
                 idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                 principal: Principal = Depends(require_permission("ipd.billing")),
                 db: Session = Depends(get_db, scope="function")) -> DepositOut:
    """An advance (deposit) receipt. Recorded only; no live payment gateway."""
    body = payload.model_dump(mode="json")
    endpoint = f"POST /ipd/admissions/{admission_id}/deposits"
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=endpoint, payload=body)
    if replay:
        return DepositOut.model_validate(replay["body"])
    adm = _open_for_billing(db, principal, admission_id)
    row = _receipt(db, principal, adm, "deposit", money(payload.amount), payload.method,
                   payload.reference)
    _audit(db, principal, request, "ipd.deposit", "admission", adm.id,
           {"receipt": row.receipt_number, "amount": str(row.amount), "method": row.method})
    out = DepositOut.model_validate(row)
    idempotent_store(db, organization_id=adm.organization_id, key=idempotency_key,
                     endpoint=endpoint, payload=body, status=201, body=out.model_dump(mode="json"))
    return out


@router.post("/admissions/{admission_id}/deposits/refund", response_model=DepositOut,
             status_code=status.HTTP_201_CREATED)
def refund_deposit(admission_id: uuid.UUID, payload: DepositIn, request: Request,
                   principal: Principal = Depends(require_permission("ipd.billing")),
                   db: Session = Depends(get_db, scope="function")) -> DepositOut:
    """Hand back part of the advance before settlement."""
    adm = _open_for_billing(db, principal, admission_id)
    amount = money(payload.amount)
    if amount > net_deposits(db, adm.id):
        raise HTTPException(status_code=422, detail="More than the advance held")
    row = _receipt(db, principal, adm, "refund", amount, payload.method, payload.reference)
    _audit(db, principal, request, "ipd.deposit.refund", "admission", adm.id,
           {"receipt": row.receipt_number, "amount": str(amount), "method": row.method})
    return DepositOut.model_validate(row)


def _receipt(db: Session, principal: Principal, adm: Admission, kind: str, amount: Decimal,
             method: str, reference: str) -> IpdDeposit:
    row = IpdDeposit(organization_id=adm.organization_id, admission_id=adm.id, kind=kind,
                     amount=amount, method=method, reference=reference,
                     receipt_number=next_number(db, adm.organization_id,
                                                prefix="ADV" if kind == "deposit" else "ADR",
                                                table="ipd_deposits", column="receipt_number")
                     if kind == "deposit" else _refund_number(db, adm.organization_id),
                     created_by=principal.user_id)
    db.add(row)
    db.flush()
    return row


def _refund_number(db: Session, org: uuid.UUID) -> str:
    """ADR-000001: its own sequence beside ADV- (both share the receipt column)."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
               {"k": f"ADR:{org}"})
    last = db.scalar(select(func.max(IpdDeposit.receipt_number)).where(
        IpdDeposit.organization_id == org, IpdDeposit.receipt_number.like("ADR-%")))
    return f"ADR-{(int(last.split('-')[-1]) + 1) if last else 1:06d}"


# --- discounts ----------------------------------------------------------------------------
@router.post("/admissions/{admission_id}/discounts", response_model=DiscountOut,
             status_code=status.HTTP_201_CREATED)
def request_discount(admission_id: uuid.UUID, payload: DiscountIn, request: Request,
                     principal: Principal = Depends(require_permission("ipd.billing")),
                     db: Session = Depends(get_db, scope="function")) -> DiscountOut:
    adm = _open_for_billing(db, principal, admission_id)
    s = settings_for(db, adm.organization_id)
    if s is None or Decimal(str(s.max_discount_pct)) <= 0:
        raise HTTPException(status_code=422, detail=(
            "IPD discounts are off: the owner has not set a discount limit"))
    bill = compute_bill(db, adm)
    asked = money(payload.amount)
    limit = money(bill.subtotal * Decimal(str(s.max_discount_pct)) / 100)
    if bill.discount + bill.pending_discounts + asked > limit:
        raise HTTPException(status_code=422, detail=(
            f"Over the owner's limit of {s.max_discount_pct}% "
            f"(at most ₹{limit} on the bill so far)"))
    row = IpdDiscount(organization_id=adm.organization_id, admission_id=adm.id, amount=asked,
                      reason=payload.reason, requested_by=principal.user_id)
    db.add(row)
    db.flush()
    _audit(db, principal, request, "ipd.discount.request", "admission", adm.id,
           {"discount_id": str(row.id), "amount": str(asked), "reason": payload.reason})
    return DiscountOut.model_validate(row)


@router.post("/discounts/{discount_id}/decide", response_model=DiscountOut)
def decide_discount(discount_id: uuid.UUID, payload: DiscountDecisionIn, request: Request,
                    principal: Principal = Depends(require_permission("ipd.discount_approve")),
                    db: Session = Depends(get_db, scope="function")) -> DiscountOut:
    row = db.scalar(select(IpdDiscount).where(
        IpdDiscount.id == discount_id,
        IpdDiscount.organization_id == principal.organization_id).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Discount not found")
    _open_for_billing(db, principal, row.admission_id)
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="This discount was already decided")
    if row.requested_by == principal.user_id:
        raise HTTPException(status_code=403, detail=(
            "A discount must be approved by someone other than the requester"))
    row.status = "approved" if payload.approve else "rejected"
    row.decision_note, row.decided_by, row.decided_at = payload.note, principal.user_id, _now()
    db.flush()
    _audit(db, principal, request, f"ipd.discount.{row.status}", "admission", row.admission_id,
           {"discount_id": str(row.id), "amount": str(row.amount), "note": payload.note})
    return DiscountOut.model_validate(row)


@router.get("/discounts/pending", response_model=list[dict])
def pending_discounts(principal: Principal = Depends(require_permission("ipd.discount_approve")),
                      db: Session = Depends(get_db, scope="function")) -> list[dict]:
    rows = db.execute(select(IpdDiscount, Admission, Patient).join(
        Admission, Admission.id == IpdDiscount.admission_id).join(
        Patient, Patient.id == Admission.patient_id).where(
        IpdDiscount.organization_id == principal.organization_id,
        IpdDiscount.status == "pending").order_by(IpdDiscount.created_at)).all()
    return [{**DiscountOut.model_validate(d).model_dump(mode="json"),
             "admission_id": str(a.id), "patient_name": p.full_name, "patient_uhid": p.uhid}
            for d, a, p in rows]


# --- running bill -------------------------------------------------------------------------
def _bill_out(db: Session, adm: Admission) -> BillOut:
    patient = db.get(Patient, adm.patient_id)
    inv = _settled_invoice(db, adm)
    bill = compute_bill(db, adm)
    deposits = db.scalars(select(IpdDeposit).where(IpdDeposit.admission_id == adm.id).order_by(
        IpdDeposit.created_at)).all()
    discounts = db.scalars(select(IpdDiscount).where(
        IpdDiscount.admission_id == adm.id).order_by(IpdDiscount.created_at)).all()
    out = BillOut(
        admission_id=adm.id, patient_id=adm.patient_id, patient_name=patient.full_name,
        patient_uhid=patient.uhid, admitted_at=adm.admitted_at, discharged_at=adm.discharged_at,
        status=adm.status, configured=bill.configured, bed_days=bill.bed_days,
        unpriced_wards=bill.unpriced_wards,
        lines=[BillLine(key=ln.key, category=ln.category, description=ln.description,
                        quantity=float(ln.quantity), unit_rate=float(ln.unit_rate),
                        gst_rate=float(ln.gst_rate), amount=float(ln.amount), tax=float(ln.tax),
                        included_in_package=ln.included_in_package, sac_code=ln.sac_code,
                        charge_id=ln.charge_id) for ln in bill.lines],
        subtotal=float(bill.subtotal), discount=float(bill.discount),
        tax_total=float(bill.tax_total), total=float(bill.total),
        deposits=float(bill.deposits), balance=float(money(bill.total - bill.deposits)),
        pending_discounts=float(bill.pending_discounts), package=bill.package,
        settled=inv is not None, invoice_id=inv.id if inv else None,
        invoice_number=inv.invoice_number if inv else None,
        deposits_list=[DepositOut.model_validate(d) for d in deposits],
        discounts=[DiscountOut.model_validate(d) for d in discounts])
    if inv is not None:  # the frozen invoice is the truth once settled
        out.subtotal, out.discount = float(inv.subtotal), float(inv.discount)
        out.tax_total, out.total = float(inv.tax_total), float(inv.total)
        out.amount_paid, out.credited_total = float(inv.amount_paid), float(inv.credited_total)
        out.balance_due = float(balance_due(db, inv))
        out.balance = out.balance_due
    return out


@router.get("/admissions/{admission_id}/bill", response_model=BillOut)
def running_bill(admission_id: uuid.UUID,
                 principal: Principal = Depends(require_permission("ipd.billing")),
                 db: Session = Depends(get_db, scope="function")) -> BillOut:
    return _bill_out(db, _admission(db, principal, admission_id))


@router.get("/admissions/{admission_id}/charges", response_model=list[ChargeOut])
def list_charges(admission_id: uuid.UUID, include_void: bool = True,
                 principal: Principal = Depends(require_permission("ipd.billing")),
                 db: Session = Depends(get_db, scope="function")) -> list[ChargeOut]:
    adm = _admission(db, principal, admission_id)
    stmt = select(IpdCharge).where(IpdCharge.admission_id == adm.id)
    if not include_void:
        stmt = stmt.where(IpdCharge.status == "active")
    return [ChargeOut.model_validate(c) for c in db.scalars(
        stmt.order_by(IpdCharge.service_date, IpdCharge.created_at))]


@router.get("/billing/admissions", response_model=list[dict])
def billing_worklist(status_filter: str = Query(default="all", alias="status",
                                                pattern="^(all|admitted|to_settle|settled)$"),
                     limit: int = Query(default=50, ge=1, le=MAX_LIMIT),
                     principal: Principal = Depends(require_permission("ipd.billing")),
                     db: Session = Depends(get_db, scope="function")) -> list[dict]:
    """Stays for the billing desk: in-house, discharged awaiting settlement, settled."""
    stmt = select(Admission, Patient, Ward, Bed, Invoice).join(
        Patient, Patient.id == Admission.patient_id).join(
        Ward, Ward.id == Admission.ward_id).join(Bed, Bed.id == Admission.bed_id).outerjoin(
        Invoice, Invoice.admission_id == Admission.id).where(
        Admission.organization_id == principal.organization_id)
    if status_filter == "admitted":
        stmt = stmt.where(Admission.status == "admitted")
    elif status_filter == "to_settle":
        stmt = stmt.where(Admission.status == "discharged", Invoice.id.is_(None))
    elif status_filter == "settled":
        stmt = stmt.where(Invoice.id.is_not(None))
    rows = db.execute(stmt.order_by(Admission.admitted_at.desc()).limit(limit)).all()
    return [{"admission_id": str(a.id), "patient_id": str(p.id), "patient_name": p.full_name,
             "patient_uhid": p.uhid, "ward": w.name, "bed": b.label, "status": a.status,
             "admitted_at": a.admitted_at.isoformat(),
             "discharged_at": a.discharged_at.isoformat() if a.discharged_at else None,
             "invoice_id": str(i.id) if i else None,
             "invoice_number": i.invoice_number if i else None,
             "balance_due": float(net_total(i) - money(i.amount_paid)) if i else None}
            for a, p, w, b, i in rows]


# --- settlement ---------------------------------------------------------------------------
def _pay(db: Session, principal: Principal, inv: Invoice, amount: Decimal, method: str,
         note: str) -> Payment:
    pay = Payment(organization_id=inv.organization_id, invoice_id=inv.id, amount=amount,
                  method=method, gateway="manual", status="succeeded",
                  created_by=principal.user_id)
    db.add(pay)
    db.flush()
    inv.amount_paid = money(Decimal(str(inv.amount_paid)) + amount)
    post_ledger(db, organization_id=inv.organization_id, invoice_id=inv.id,
                entry_type="payment", direction="credit", amount=amount,
                description=f"{note} ({method.upper()}) on {inv.invoice_number}",
                actor_user_id=principal.user_id, payment_id=pay.id)
    return pay


@router.post("/admissions/{admission_id}/settle", response_model=InvoiceDetailOut,
             status_code=status.HTTP_201_CREATED)
def settle(admission_id: uuid.UUID, payload: SettleIn, request: Request,
           idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
           principal: Principal = Depends(require_permission("ipd.billing")),
           db: Session = Depends(get_db, scope="function")) -> InvoiceDetailOut:
    """Discharge settlement: freeze the running bill into the final IPD
    invoice, apply the advance as payments, refund any excess advance on a
    receipt, and record any balance paid now. A balance left over stays due
    on the invoice (partial payment) and is collected later through billing."""
    body = payload.model_dump(mode="json")
    endpoint = f"POST /ipd/admissions/{admission_id}/settle"
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=endpoint, payload=body)
    if replay:
        return InvoiceDetailOut.model_validate(replay["body"])
    adm = _open_for_billing(db, principal, admission_id)
    org = adm.organization_id
    if adm.status != "discharged":
        raise HTTPException(status_code=409, detail="Discharge the patient before settlement")
    bill = compute_bill(db, adm)
    if not bill.configured:
        raise HTTPException(status_code=409, detail=(
            "The owner has not set the bed-day rule (IPD billing settings)"))
    if bill.unpriced_wards:
        raise HTTPException(status_code=409, detail=(
            "No room category (daily rate) for: " + ", ".join(bill.unpriced_wards)))
    if bill.pending_discounts > 0:
        raise HTTPException(status_code=409, detail="Decide the pending discount first")
    if bill.total <= 0:
        raise HTTPException(status_code=409, detail="There is nothing to bill on this stay")
    advance = net_deposits(db, adm.id)
    paid_now = money(sum((money(p.amount) for p in payload.payments), Decimal("0")))
    if paid_now > max(bill.total - advance, Decimal("0")):
        raise HTTPException(status_code=422, detail=(
            f"More than the balance due after the advance (₹{max(bill.total - advance, 0)})"))

    inv = Invoice(organization_id=org, branch_id=adm.branch_id, patient_id=adm.patient_id,
                  invoice_number=next_invoice_number(db, org), status="draft",
                  invoice_kind="ipd", admission_id=adm.id, prices_include_tax=False,
                  notes=payload.notes, created_by=principal.user_id)
    db.add(inv)
    db.flush()
    seq = 0
    for ln, share, tax in bill.billable:
        seq += 1
        whole = ln.quantity == ln.quantity.to_integral_value()
        db.add(InvoiceItem(
            organization_id=org, invoice_id=inv.id, item_type=ITEM_TYPE.get(ln.category, "other"),
            description=(ln.description if whole else
                         f"{ln.description} ({ln.quantity} × ₹{ln.unit_rate})")[:300],
            quantity=int(ln.quantity) if whole else 1,
            unit_price=ln.unit_rate if whole else ln.amount, tax_rate=ln.gst_rate,
            line_total=money(ln.amount + tax), line_tax=tax, seq=seq, hsn_code=ln.sac_code,
            ipd_category=ln.category))
    # lines a package covers are kept on the invoice at zero, for transparency
    for ln in bill.lines:
        if ln.included_in_package:
            seq += 1
            db.add(InvoiceItem(
                organization_id=org, invoice_id=inv.id,
                item_type=ITEM_TYPE.get(ln.category, "other"),
                description=f"{ln.description} (included in package)"[:300], quantity=1,
                unit_price=0, tax_rate=0, line_total=0, line_tax=0, seq=seq,
                hsn_code=ln.sac_code, ipd_category=ln.category))
    db.flush()
    inv.subtotal, inv.discount = bill.subtotal, bill.discount
    inv.tax_total, inv.total = bill.tax_total, bill.total
    inv.status, inv.issued_at = "issued", _now()
    db.flush()
    post_ledger(db, organization_id=org, invoice_id=inv.id, entry_type="charge",
                direction="debit", amount=bill.total,
                description=f"IPD final bill {inv.invoice_number}",
                actor_user_id=principal.user_id)

    # advances -> payments, per method; the excess is refunded (cash first)
    held: dict[str, Decimal] = {}
    for d in db.scalars(select(IpdDeposit).where(IpdDeposit.admission_id == adm.id)):
        sign = 1 if d.kind == "deposit" else -1
        held[d.method] = held.get(d.method, Decimal("0")) + sign * money(d.amount)
    excess = max(sum(held.values(), Decimal("0")) - bill.total, Decimal("0"))
    for method in ("cash", "upi", "card"):  # refund order
        take = min(excess, max(held.get(method, Decimal("0")), Decimal("0")))
        if take > 0:
            held[method] -= take
            excess -= take
            _receipt(db, principal, adm, "refund", money(take), method,
                     f"Excess advance on {inv.invoice_number}")
    for method in ("card", "upi", "cash"):
        amt = money(held.get(method, Decimal("0")))
        if amt > 0:
            _pay(db, principal, inv, amt, method, "Advance applied")
    for p in payload.payments:
        _pay(db, principal, inv, money(p.amount), p.method, "Settlement payment")
    if money(inv.amount_paid) >= net_total(inv):
        inv.status = "paid"
    inv.updated_at = _now()
    db.flush()
    assert_ledger_consistent(db, inv)
    _audit(db, principal, request, "ipd.settle", "admission", adm.id,
           {"invoice": inv.invoice_number, "total": str(inv.total),
            "paid": str(inv.amount_paid), "discount": str(inv.discount)})
    out = _invoice_out(db, inv)
    idempotent_store(db, organization_id=org, key=idempotency_key, endpoint=endpoint,
                     payload=body, status=201, body=out.model_dump(mode="json"))
    return out


def _invoice_out(db: Session, inv: Invoice) -> InvoiceDetailOut:
    detail = InvoiceDetailOut.model_validate(inv)
    detail.items = [InvoiceItemOut.model_validate(i) for i in db.scalars(
        select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id).order_by(InvoiceItem.seq))]
    detail.payments = [PaymentOut.model_validate(p) for p in db.scalars(
        select(Payment).where(Payment.invoice_id == inv.id).order_by(Payment.created_at))]
    return detail


@router.post("/admissions/{admission_id}/credit-notes", response_model=dict,
             status_code=status.HTTP_201_CREATED)
def ipd_credit_note(admission_id: uuid.UUID, payload: IpdCreditNoteIn, request: Request,
                    principal: Principal = Depends(require_permission("ipd.discount_approve")),
                    db: Session = Depends(get_db, scope="function")) -> dict:
    """A correction after settlement (an adjustment credit note). Whatever is
    then overpaid is refunded: cash first, then UPI, then card."""
    adm = _admission(db, principal, admission_id, lock=True)
    inv = db.scalar(select(Invoice).where(Invoice.admission_id == adm.id).with_for_update())
    if inv is None:
        raise HTTPException(status_code=409, detail="Settle the stay first")
    amount = money(payload.amount)
    if amount > net_total(inv):
        raise HTTPException(status_code=422, detail="More than the invoice's remaining value")
    org = inv.organization_id
    total = money(inv.total)
    tax = money(amount * money(inv.tax_total) / total) if total > 0 else Decimal("0")
    inv.credited_total = money(Decimal(str(inv.credited_total)) + amount)
    left = max(money(Decimal(str(inv.amount_paid)) - net_total(inv)), Decimal("0"))
    refunds: list[tuple[Payment, Decimal, Decimal]] = []
    if left > 0:
        for pay in db.scalars(select(Payment).where(
                Payment.invoice_id == inv.id,
                Payment.status.in_(("succeeded", "partially_refunded"))
        ).order_by(case((Payment.method == "cash", 0), (Payment.method == "upi", 1), else_=2),
                   Payment.created_at.desc(), Payment.amount.desc()).with_for_update()).all():
            if left <= 0:
                break
            room = money(Decimal(str(pay.amount)) - refund_total_for_payment(db, pay.id))
            take = min(room, left)
            if take > 0:
                refunds.append((pay, take, room))
                left -= take
    refunded = money(sum((t for _, t, _ in refunds), Decimal("0")))
    note = CreditNote(organization_id=org, branch_id=inv.branch_id, invoice_id=inv.id,
                      reason=payload.reason, kind="adjustment", created_by=principal.user_id,
                      cn_number=next_number(db, org, prefix="CN", table="credit_notes",
                                            column="cn_number"),
                      taxable_total=money(amount - tax), tax_total=tax, total=amount,
                      refunded_amount=refunded,
                      refund_method="+".join(sorted({p.method for p, _, _ in refunds}))[:10])
    db.add(note)
    db.flush()
    post_ledger(db, organization_id=org, invoice_id=inv.id, entry_type="credit_note",
                direction="credit", amount=amount,
                description=f"Credit note {note.cn_number} on {inv.invoice_number}",
                actor_user_id=principal.user_id, credit_note_id=note.id)
    for pay, take, room in refunds:
        ref = Refund(organization_id=org, payment_id=pay.id, amount=take,
                     reason=f"{note.cn_number}: {payload.reason}"[:300], status="succeeded",
                     gateway_ref=f"manual_{note.cn_number}", created_by=principal.user_id)
        db.add(ref)
        db.flush()
        pay.status = "refunded" if take == room else "partially_refunded"
        pay.updated_at = _now()
        inv.amount_paid = money(Decimal(str(inv.amount_paid)) - take)
        post_ledger(db, organization_id=org, invoice_id=inv.id, entry_type="refund",
                    direction="debit", amount=take,
                    description=f"Refund {note.cn_number} ({pay.method.upper()})",
                    actor_user_id=principal.user_id, refund_id=ref.id)
    inv.status = "paid" if money(Decimal(str(inv.amount_paid))) >= net_total(inv) else "issued"
    inv.updated_at = _now()
    db.flush()
    assert_ledger_consistent(db, inv)
    _audit(db, principal, request, "ipd.credit_note", "admission", adm.id,
           {"cn": note.cn_number, "amount": str(amount), "refunded": str(refunded),
            "reason": payload.reason})
    return {"id": str(note.id), "cn_number": note.cn_number, "total": float(amount),
            "refunded_amount": float(refunded), "refund_method": note.refund_method,
            "invoice_balance_due": float(balance_due(db, inv))}


# --- reports ------------------------------------------------------------------------------
def _range(date_from: date | None, date_to: date | None) -> tuple[datetime, datetime]:
    today = _now().date()
    d_to = date_to or today
    d_from = date_from or (d_to - timedelta(days=30))
    if d_from > d_to or (d_to - d_from).days > 366:
        raise HTTPException(status_code=422, detail="Choose a range of at most one year")
    return (datetime.combine(d_from, time.min, timezone.utc),
            datetime.combine(d_to + timedelta(days=1), time.min, timezone.utc))


@router.get("/reports/revenue", response_model=dict)
def revenue_report(date_from: date | None = Query(default=None, alias="from"),
                   date_to: date | None = Query(default=None, alias="to"),
                   principal: Principal = Depends(require_permission("ipd.reports")),
                   db: Session = Depends(get_db, scope="function")) -> dict:
    """Settled IPD invoices issued in the range (UTC dates), with the split by
    charge category."""
    start, end = _range(date_from, date_to)
    org = principal.organization_id
    base = (Invoice.organization_id == org, Invoice.invoice_kind == "ipd",
            Invoice.issued_at >= start, Invoice.issued_at < end)
    s = db.execute(select(func.count(Invoice.id), func.coalesce(func.sum(Invoice.subtotal), 0),
                          func.coalesce(func.sum(Invoice.discount), 0),
                          func.coalesce(func.sum(Invoice.tax_total), 0),
                          func.coalesce(func.sum(Invoice.total), 0),
                          func.coalesce(func.sum(Invoice.credited_total), 0),
                          func.coalesce(func.sum(Invoice.amount_paid), 0)).where(*base)).one()
    taxable = func.sum(InvoiceItem.line_total - InvoiceItem.line_tax)
    by_cat = db.execute(select(InvoiceItem.ipd_category, func.coalesce(taxable, 0),
                               func.coalesce(func.sum(InvoiceItem.line_tax), 0)).join(
        Invoice, Invoice.id == InvoiceItem.invoice_id).where(*base).group_by(
        InvoiceItem.ipd_category).order_by(InvoiceItem.ipd_category)).all()
    deposits = db.execute(select(IpdDeposit.kind, func.coalesce(func.sum(IpdDeposit.amount), 0))
                          .where(IpdDeposit.organization_id == org,
                                 IpdDeposit.created_at >= start, IpdDeposit.created_at < end)
                          .group_by(IpdDeposit.kind)).all()
    dep = {k: float(v) for k, v in deposits}
    return {"from": start.date().isoformat(), "to": (end - timedelta(days=1)).date().isoformat(),
            "invoices": s[0], "gross": float(s[1]), "discount": float(s[2]),
            "tax": float(s[3]), "billed": float(s[4]), "credited": float(s[5]),
            "net": float(money(s[4]) - money(s[5])), "collected": float(s[6]),
            "outstanding": float(money(s[4]) - money(s[5]) - money(s[6])),
            "by_category": [{"category": c or "other", "taxable": float(t), "tax": float(x)}
                            for c, t, x in by_cat],
            "advances_received": dep.get("deposit", 0.0),
            "advances_refunded": dep.get("refund", 0.0),
            "note": ("Draft report for the hospital's accountant to review; not a statutory "
                     "return.")}


@router.get("/reports/outstanding", response_model=dict)
def outstanding_report(principal: Principal = Depends(require_permission("ipd.reports")),
                       db: Session = Depends(get_db, scope="function")) -> dict:
    """In-house and unsettled stays (running bill against advance) and settled
    IPD invoices with a balance still due."""
    org = principal.organization_id
    open_rows = []
    for adm in db.scalars(select(Admission).outerjoin(
            Invoice, Invoice.admission_id == Admission.id).where(
            Admission.organization_id == org, Invoice.id.is_(None)).order_by(
            Admission.admitted_at).limit(MAX_LIMIT)).all():
        bill = compute_bill(db, adm)
        p = db.get(Patient, adm.patient_id)
        open_rows.append({"admission_id": str(adm.id), "patient_name": p.full_name,
                          "patient_uhid": p.uhid, "status": adm.status,
                          "admitted_at": adm.admitted_at.isoformat(),
                          "running_total": float(bill.total), "advance": float(bill.deposits),
                          "balance": float(money(bill.total - bill.deposits)),
                          "unpriced_wards": bill.unpriced_wards})
    due_rows = []
    for inv, p in db.execute(select(Invoice, Patient).join(
            Patient, Patient.id == Invoice.patient_id).where(
            Invoice.organization_id == org, Invoice.invoice_kind == "ipd",
            Invoice.status == "issued").order_by(Invoice.issued_at).limit(MAX_LIMIT)).all():
        due = money(net_total(inv) - money(inv.amount_paid))
        if due > 0:
            due_rows.append({"invoice_id": str(inv.id), "invoice_number": inv.invoice_number,
                             "patient_name": p.full_name, "patient_uhid": p.uhid,
                             "issued_at": inv.issued_at.isoformat() if inv.issued_at else None,
                             "balance_due": float(due)})
    return {"open_stays": open_rows, "settled_with_balance": due_rows,
            "open_balance": float(sum((Decimal(str(r["balance"])) for r in open_rows),
                                      Decimal("0"))),
            "settled_balance": float(sum((Decimal(str(r["balance_due"])) for r in due_rows),
                                         Decimal("0")))}

