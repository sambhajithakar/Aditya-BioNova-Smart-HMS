"""M9.1 pharmacy commercial API: masters, purchasing, sales, returns, reports.

Every sale runs in ONE transaction (the request's session):

1. Lock the prescription if there is one, check it is signed and that the
   drugs and quantities are within what it allows; refuse scheduled drugs
   (H, H1, X) without one.
2. Dispense: a scanned batch or FEFO, with rows locked. The
   ``stock_movements`` trigger refuses negative or expired stock.
3. Create the pharmacy tax invoice (GST-inclusive lines, HSN, batch, MRP),
   issue it and post the ledger charge. ``invoices.dispense_id`` is unique,
   so a dispense can never be billed twice.
4. Record the payments (cash, UPI, card or split) with ledger credits.
5. Check the ledger invariant, write the audit event and store the
   Idempotency-Key, so a retried sale returns the same invoice.

A return writes a credit note, restocks if asked, credits the ledger and
refunds any overpayment against the original payments, also in one
transaction.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from ..auditing import record_event
from ..db import get_db
from ..deps import Principal, get_client_ip, get_correlation_id, require_permission
from ..models import (
    Dispense,
    DispenseItem,
    DrugCatalog,
    Invoice,
    InvoiceItem,
    Patient,
    Payment,
    Prescription,
    PrescriptionItem,
    Refund,
    StockBatch,
    StockMovement,
)
from ..models_pharmacy import (
    CreditNote,
    CreditNoteItem,
    GoodsReceipt,
    GoodsReceiptItem,
    PharmacyProduct,
    PharmacySettings,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
)
from ..schemas import DispenseIn, DispenseItemIn, InvoiceItemOut, PageOut, PaymentOut
from ..schemas_pharmacy import (
    SCHEDULES_NEEDING_RX,
    CancelIn,
    CreditNoteItemOut,
    CreditNoteOut,
    GRNIn,
    GRNItemOut,
    GRNOut,
    LookupBatchOut,
    LookupOut,
    PharmacySettingsIn,
    PharmacySettingsOut,
    POIn,
    POItemOut,
    POOut,
    ProductIn,
    ProductOut,
    ReturnIn,
    SaleIn,
    SaleLineOut,
    SaleOut,
    SupplierIn,
    SupplierOut,
    SupplierUpdateIn,
)
from ..schemas import InvoiceDetailOut
from ..services.billing import (
    assert_ledger_consistent,
    balance_due,
    net_total,
    next_invoice_number,
    post_ledger,
    refund_total_for_payment,
    settle_paid_status,
)
from ..services.clinical import idempotent_replay, idempotent_store
from ..services.pharmacy import allocate_fefo
from ..services.pharmacy_billing import (
    inclusive_totals,
    money,
    next_number,
    on_hand_by_drug,
    products_for,
    settings_for,
    split_gst,
    unit_price,
)
from ..services.tenancy import load_branch
from .pharmacy import _enforce_rx_dispense_caps

router = APIRouter(prefix="/pharmacy", tags=["pharmacy-billing"])
MAX_LIMIT = 200


def _audit(db: Session, principal: Principal, request: Request, action: str,
           resource_type: str, resource_id: uuid.UUID, metadata: dict) -> None:
    record_event(db, action=action, organization_id=str(principal.organization_id),
                 actor_user_id=str(principal.user_id), resource_type=resource_type,
                 resource_id=str(resource_id), metadata=metadata,
                 correlation_id=get_correlation_id(request), ip_address=get_client_ip(request))


def _drug(db: Session, drug_id: uuid.UUID) -> DrugCatalog:
    drug = db.get(DrugCatalog, drug_id)
    if drug is None or not drug.is_active:
        raise HTTPException(status_code=404, detail=f"Drug {drug_id} not found")
    return drug


def _supplier(db: Session, principal: Principal, supplier_id: uuid.UUID,
              *, active: bool = True) -> Supplier:
    row = db.scalar(select(Supplier).where(Supplier.id == supplier_id,
                                           Supplier.organization_id == principal.organization_id))
    if row is None or (active and row.status != "active"):
        raise HTTPException(status_code=404, detail="Supplier not found or inactive")
    return row


# --- settings ---------------------------------------------------------------------------
@router.get("/settings", response_model=PharmacySettingsOut)
def get_pharmacy_settings(
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> PharmacySettingsOut:
    row = settings_for(db, principal.organization_id)
    out = PharmacySettingsOut.model_validate(row)
    out.configured = row.id is not None
    return out


@router.put("/settings", response_model=PharmacySettingsOut)
def put_pharmacy_settings(
    payload: PharmacySettingsIn,
    request: Request,
    principal: Principal = Depends(require_permission("pharmacy.settings")),
    db: Session = Depends(get_db, scope="function"),
) -> PharmacySettingsOut:
    row = db.scalar(select(PharmacySettings).where(
        PharmacySettings.organization_id == principal.organization_id).with_for_update())
    if row is None:
        row = PharmacySettings(organization_id=principal.organization_id)
        db.add(row)
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    row.updated_by = principal.user_id
    row.updated_at = datetime.now(timezone.utc)
    db.flush()
    _audit(db, principal, request, "pharmacy.settings_updated", "pharmacy_settings", row.id,
           payload.model_dump(mode="json"))
    out = PharmacySettingsOut.model_validate(row)
    out.configured = True
    return out


# --- products ---------------------------------------------------------------------------
def _product_out(drug: DrugCatalog, product: PharmacyProduct | None, on_hand: int) -> ProductOut:
    out = ProductOut(drug_id=drug.id, generic_name=drug.generic_name, on_hand=on_hand)
    if product is not None:
        out = out.model_copy(update={
            "hsn_code": product.hsn_code, "gst_rate": float(product.gst_rate),
            "margin_pct": float(product.margin_pct) if product.margin_pct is not None else None,
            "reorder_level": product.reorder_level, "barcode": product.barcode,
            "schedule": product.schedule, "pack_label": product.pack_label,
            "is_active": product.is_active, "configured": True})
    return out


@router.get("/products", response_model=list[ProductOut])
def list_products(
    q: str = Query(default="", max_length=80),
    branch_id: uuid.UUID | None = None,
    configured_only: bool = False,
    limit: int = 100,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> list[ProductOut]:
    limit = max(1, min(limit, MAX_LIMIT))
    query = select(DrugCatalog, PharmacyProduct).outerjoin(
        PharmacyProduct, and_(PharmacyProduct.drug_id == DrugCatalog.id,
                              PharmacyProduct.organization_id == principal.organization_id)
    ).where(DrugCatalog.is_active.is_(True))
    if q.strip():
        query = query.where(DrugCatalog.generic_name.ilike(f"%{q.strip()}%"))
    if configured_only:
        query = query.where(PharmacyProduct.id.is_not(None))
    rows = db.execute(query.order_by(DrugCatalog.generic_name).limit(limit)).all()
    stock = on_hand_by_drug(db, principal.organization_id, branch_id)
    return [_product_out(d, p, stock.get(d.id, 0)) for d, p in rows]


@router.put("/products/{drug_id}", response_model=ProductOut)
def put_product(
    drug_id: uuid.UUID,
    payload: ProductIn,
    request: Request,
    principal: Principal = Depends(require_permission("pharmacy.settings")),
    db: Session = Depends(get_db, scope="function"),
) -> ProductOut:
    drug = _drug(db, drug_id)
    row = db.scalar(select(PharmacyProduct).where(
        PharmacyProduct.organization_id == principal.organization_id,
        PharmacyProduct.drug_id == drug_id).with_for_update())
    if row is None:
        row = PharmacyProduct(organization_id=principal.organization_id, drug_id=drug_id)
        db.add(row)
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    row.updated_by = principal.user_id
    row.updated_at = datetime.now(timezone.utc)
    db.flush()
    _audit(db, principal, request, "pharmacy.product_updated", "pharmacy_product", row.id,
           {"drug_id": str(drug_id), **payload.model_dump(mode="json")})
    return _product_out(drug, row, on_hand_by_drug(db, principal.organization_id).get(drug_id, 0))


@router.get("/lookup", response_model=LookupOut)
def lookup(
    code: str = Query(min_length=1, max_length=64),
    branch_id: uuid.UUID | None = None,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> LookupOut:
    """Barcode scan or batch number → the product and its sellable batches."""
    code = code.strip()
    org = principal.organization_id
    matched: StockBatch | None = db.scalar(select(StockBatch).where(
        StockBatch.organization_id == org,
        (StockBatch.barcode == code) | (StockBatch.batch_number == code)
    ).order_by(StockBatch.expiry_date).limit(1))
    drug_id = matched.drug_id if matched else db.scalar(select(PharmacyProduct.drug_id).where(
        PharmacyProduct.organization_id == org, PharmacyProduct.barcode == code))
    if drug_id is None:
        raise HTTPException(status_code=404, detail="No product or batch with this code")
    drug = _drug(db, drug_id)
    product = products_for(db, org, [drug_id]).get(drug_id)
    settings = settings_for(db, org)
    bq = select(StockBatch).where(
        StockBatch.organization_id == org, StockBatch.drug_id == drug_id,
        StockBatch.status == "active", StockBatch.quantity_on_hand > 0,
        StockBatch.expiry_date >= date.today())
    if branch_id is not None:
        bq = bq.where(StockBatch.branch_id == branch_id)
    batches = db.scalars(bq.order_by(StockBatch.expiry_date)).all()
    stock = on_hand_by_drug(db, org, branch_id)
    return LookupOut(
        product=_product_out(drug, product, stock.get(drug_id, 0)),
        matched_batch_id=matched.id if matched else None,
        batches=[LookupBatchOut(
            batch_id=b.id, branch_id=b.branch_id, batch_number=b.batch_number,
            expiry_date=b.expiry_date, quantity_on_hand=b.quantity_on_hand,
            mrp=float(b.mrp), selling_price=float(b.selling_price),
            unit_price=(float(p) if (p := unit_price(b, product, settings)) is not None
                        else None)) for b in batches])


# --- suppliers --------------------------------------------------------------------------
@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(
    include_inactive: bool = False,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> list[SupplierOut]:
    q = select(Supplier).where(Supplier.organization_id == principal.organization_id)
    if not include_inactive:
        q = q.where(Supplier.status == "active")
    return [SupplierOut.model_validate(r) for r in db.scalars(q.order_by(Supplier.name)).all()]


@router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierIn,
    request: Request,
    principal: Principal = Depends(require_permission("pharmacy.purchase")),
    db: Session = Depends(get_db, scope="function"),
) -> SupplierOut:
    exists = db.scalar(select(Supplier.id).where(
        Supplier.organization_id == principal.organization_id,
        func.lower(Supplier.name) == payload.name.strip().lower()))
    if exists:
        raise HTTPException(status_code=409, detail="A supplier with this name exists")
    row = Supplier(organization_id=principal.organization_id, created_by=principal.user_id,
                   **{**payload.model_dump(), "name": payload.name.strip()})
    db.add(row)
    db.flush()
    _audit(db, principal, request, "pharmacy.supplier_created", "supplier", row.id,
           {"name": row.name})
    return SupplierOut.model_validate(row)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateIn,
    request: Request,
    principal: Principal = Depends(require_permission("pharmacy.purchase")),
    db: Session = Depends(get_db, scope="function"),
) -> SupplierOut:
    row = _supplier(db, principal, supplier_id, active=False)
    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(row, k, v)
    row.updated_at = datetime.now(timezone.utc)
    db.flush()
    _audit(db, principal, request, "pharmacy.supplier_updated", "supplier", row.id,
           {"fields": sorted(changes)})
    return SupplierOut.model_validate(row)


# --- purchase orders --------------------------------------------------------------------
def _po_out(db: Session, po: PurchaseOrder) -> POOut:
    items = db.execute(select(PurchaseOrderItem, DrugCatalog.generic_name).join(
        DrugCatalog, DrugCatalog.id == PurchaseOrderItem.drug_id).where(
        PurchaseOrderItem.purchase_order_id == po.id).order_by(PurchaseOrderItem.seq)).all()
    out = POOut.model_validate(po)
    out.supplier_name = db.scalar(select(Supplier.name).where(Supplier.id == po.supplier_id)) or ""
    out.items = [POItemOut.model_validate(i).model_copy(update={"generic_name": n})
                 for i, n in items]
    return out


def _get_po(db: Session, principal: Principal, po_id: uuid.UUID, *,
            lock: bool = False) -> PurchaseOrder:
    q = select(PurchaseOrder).where(PurchaseOrder.id == po_id,
                                    PurchaseOrder.organization_id == principal.organization_id)
    row = db.scalar(q.with_for_update() if lock else q)
    if row is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return row


@router.post("/purchase-orders", response_model=POOut, status_code=status.HTTP_201_CREATED)
def create_po(
    payload: POIn,
    request: Request,
    principal: Principal = Depends(require_permission("pharmacy.purchase")),
    db: Session = Depends(get_db, scope="function"),
) -> POOut:
    load_branch(db, principal, payload.branch_id)
    _supplier(db, principal, payload.supplier_id)
    for item in payload.items:
        _drug(db, item.drug_id)
    est = sum((money(Decimal(i.quantity) * money(i.rate) * (1 + Decimal(str(i.gst_rate)) / 100))
               for i in payload.items), Decimal("0"))
    po = PurchaseOrder(
        organization_id=principal.organization_id, branch_id=payload.branch_id,
        supplier_id=payload.supplier_id, expected_date=payload.expected_date,
        notes=payload.notes, estimated_total=money(est), created_by=principal.user_id,
        po_number=next_number(db, principal.organization_id, prefix="PO",
                              table="purchase_orders", column="po_number"))
    db.add(po)
    db.flush()
    for seq, item in enumerate(payload.items):
        db.add(PurchaseOrderItem(organization_id=principal.organization_id,
                                 purchase_order_id=po.id, seq=seq, **item.model_dump()))
    db.flush()
    _audit(db, principal, request, "pharmacy.po_created", "purchase_order", po.id,
           {"po_number": po.po_number, "items": len(payload.items)})
    return _po_out(db, po)


@router.get("/purchase-orders", response_model=PageOut)
def list_pos(
    po_status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> PageOut:
    limit = max(1, min(limit, MAX_LIMIT))
    cond = [PurchaseOrder.organization_id == principal.organization_id]
    if po_status:
        cond.append(PurchaseOrder.status == po_status)
    total = db.scalar(select(func.count()).select_from(PurchaseOrder).where(*cond)) or 0
    rows = db.scalars(select(PurchaseOrder).where(*cond).order_by(
        PurchaseOrder.created_at.desc()).limit(limit).offset(max(0, offset))).all()
    return PageOut(items=[_po_out(db, r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/purchase-orders/{po_id}", response_model=POOut)
def get_po(
    po_id: uuid.UUID,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> POOut:
    return _po_out(db, _get_po(db, principal, po_id))


@router.post("/purchase-orders/{po_id}/order", response_model=POOut)
def mark_po_ordered(
    po_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission("pharmacy.purchase")),
    db: Session = Depends(get_db, scope="function"),
) -> POOut:
    po = _get_po(db, principal, po_id, lock=True)
    if po.status != "draft":
        raise HTTPException(status_code=409, detail=f"Only a draft can be ordered ({po.status})")
    po.status = "ordered"
    po.updated_at = datetime.now(timezone.utc)
    _audit(db, principal, request, "pharmacy.po_ordered", "purchase_order", po.id,
           {"po_number": po.po_number})
    return _po_out(db, po)


@router.post("/purchase-orders/{po_id}/cancel", response_model=POOut)
def cancel_po(
    po_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission("pharmacy.purchase")),
    db: Session = Depends(get_db, scope="function"),
) -> POOut:
    po = _get_po(db, principal, po_id, lock=True)
    if po.status not in ("draft", "ordered"):
        raise HTTPException(status_code=409,
                            detail=f"A {po.status} purchase order cannot be cancelled")
    po.status = "cancelled"
    po.updated_at = datetime.now(timezone.utc)
    _audit(db, principal, request, "pharmacy.po_cancelled", "purchase_order", po.id,
           {"po_number": po.po_number})
    return _po_out(db, po)


# --- goods receipts ---------------------------------------------------------------------
def _grn_out(db: Session, grn: GoodsReceipt) -> GRNOut:
    out = GRNOut.model_validate(grn)
    out.items = [GRNItemOut.model_validate(i) for i in db.scalars(select(GoodsReceiptItem).where(
        GoodsReceiptItem.goods_receipt_id == grn.id)).all()]
    return out


@router.post("/grns", response_model=GRNOut, status_code=status.HTTP_201_CREATED)
def create_grn(
    payload: GRNIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("pharmacy.purchase")),
    db: Session = Depends(get_db, scope="function"),
) -> GRNOut:
    """Receive goods: each line creates a batch (MRP, selling price) and a
    'receive' movement. Against a purchase order, it updates received quantities."""
    body = payload.model_dump(mode="json")
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint="POST /pharmacy/grns", payload=body)
    if replay:
        return GRNOut.model_validate(replay["body"])
    org = principal.organization_id
    load_branch(db, principal, payload.branch_id)
    supplier = _supplier(db, principal, payload.supplier_id)
    po = None
    po_items: dict[uuid.UUID, PurchaseOrderItem] = {}
    if payload.purchase_order_id:
        po = _get_po(db, principal, payload.purchase_order_id, lock=True)
        if po.status not in ("ordered", "partial"):
            raise HTTPException(status_code=409,
                                detail=f"Purchase order is {po.status}; it must be ordered")
        if po.supplier_id != supplier.id or po.branch_id != payload.branch_id:
            raise HTTPException(status_code=422,
                                detail="Supplier and branch must match the purchase order")
        po_items = {i.id: i for i in db.scalars(select(PurchaseOrderItem).where(
            PurchaseOrderItem.purchase_order_id == po.id).with_for_update()).all()}
    today = date.today()

    def _line_amounts(it) -> tuple[Decimal, Decimal]:
        taxable = money(Decimal(it.quantity) * money(it.purchase_rate))
        return taxable, money(taxable * Decimal(str(it.gst_rate)) / 100)

    # the header is immutable: its totals are computed before it is written
    amounts = [_line_amounts(i) for i in payload.items]
    taxable_total = money(sum((t for t, _ in amounts), Decimal("0")))
    tax_total = money(sum((x for _, x in amounts), Decimal("0")))
    grn = GoodsReceipt(
        taxable_total=taxable_total, tax_total=tax_total,
        total=money(taxable_total + tax_total), organization_id=org,
        branch_id=payload.branch_id,
                       supplier_id=supplier.id, purchase_order_id=po.id if po else None,
                       supplier_invoice_no=payload.supplier_invoice_no,
                       supplier_invoice_date=payload.supplier_invoice_date, notes=payload.notes,
                       received_by=principal.user_id,
                       grn_number=next_number(db, org, prefix="GRN", table="goods_receipts",
                                              column="grn_number"))
    db.add(grn)
    db.flush()
    for item, (line_taxable, line_tax) in zip(payload.items, amounts):
        _drug(db, item.drug_id)
        if item.expiry_date <= today:
            raise HTTPException(status_code=422,
                                detail=f"Batch {item.batch_number} is already expired")
        if item.purchase_order_item_id is not None:
            poi = po_items.get(item.purchase_order_item_id)
            if poi is None or poi.drug_id != item.drug_id:
                raise HTTPException(status_code=422,
                                    detail="purchase_order_item_id does not match the order")
            poi.received_quantity += item.quantity
        existing = db.scalar(select(StockBatch.id).where(
            StockBatch.organization_id == org, StockBatch.branch_id == payload.branch_id,
            StockBatch.drug_id == item.drug_id, StockBatch.batch_number == item.batch_number))
        if existing:
            raise HTTPException(status_code=409, detail=(
                f"Batch {item.batch_number} of this drug already exists at this branch"))
        units = item.quantity + item.free_quantity
        batch = StockBatch(
            organization_id=org, branch_id=payload.branch_id, drug_id=item.drug_id,
            batch_number=item.batch_number, expiry_date=item.expiry_date,
            quantity_received=units, quantity_on_hand=0,
            # free goods lower the effective cost per unit
            unit_cost=money(Decimal(item.quantity) * money(item.purchase_rate) / units),
            supplier=supplier.name, supplier_id=supplier.id, mrp=money(item.mrp),
            selling_price=money(item.selling_price), barcode=item.barcode,
            purchase_gst_rate=item.gst_rate, received_by=principal.user_id)
        db.add(batch)
        db.flush()
        db.add(StockMovement(organization_id=org, batch_id=batch.id, movement_type="receive",
                             direction="in", quantity=units, created_by=principal.user_id,
                             reason=f"GRN {grn.grn_number}"))
        db.add(GoodsReceiptItem(
            organization_id=org, goods_receipt_id=grn.id, batch_id=batch.id,
            purchase_order_item_id=item.purchase_order_item_id, drug_id=item.drug_id,
            batch_number=item.batch_number, expiry_date=item.expiry_date,
            quantity=item.quantity, free_quantity=item.free_quantity,
            purchase_rate=money(item.purchase_rate), mrp=money(item.mrp),
            selling_price=money(item.selling_price), gst_rate=item.gst_rate,
            line_taxable=line_taxable, line_tax=line_tax))
    db.flush()
    if po is not None:
        complete = all(i.received_quantity >= i.quantity for i in po_items.values())
        po.status = "received" if complete else "partial"
        po.updated_at = datetime.now(timezone.utc)
    _audit(db, principal, request, "pharmacy.grn_received", "goods_receipt", grn.id,
           {"grn_number": grn.grn_number, "supplier_id": str(supplier.id),
            "total": str(grn.total), "items": len(payload.items)})
    out = _grn_out(db, grn)
    idempotent_store(db, organization_id=org, key=idempotency_key, endpoint="POST /pharmacy/grns",
                     payload=body, status=201, body=out.model_dump(mode="json"))
    return out


@router.get("/grns", response_model=PageOut)
def list_grns(
    supplier_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> PageOut:
    limit = max(1, min(limit, MAX_LIMIT))
    cond = [GoodsReceipt.organization_id == principal.organization_id]
    if supplier_id:
        cond.append(GoodsReceipt.supplier_id == supplier_id)
    total = db.scalar(select(func.count()).select_from(GoodsReceipt).where(*cond)) or 0
    rows = db.scalars(select(GoodsReceipt).where(*cond).order_by(
        GoodsReceipt.created_at.desc()).limit(limit).offset(max(0, offset))).all()
    return PageOut(items=[_grn_out(db, r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/grns/{grn_id}", response_model=GRNOut)
def get_grn(
    grn_id: uuid.UUID,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> GRNOut:
    row = db.scalar(select(GoodsReceipt).where(
        GoodsReceipt.id == grn_id, GoodsReceipt.organization_id == principal.organization_id))
    if row is None:
        raise HTTPException(status_code=404, detail="Goods receipt not found")
    return _grn_out(db, row)


# --- sales ------------------------------------------------------------------------------
def _take_batch(db: Session, principal: Principal, branch_id: uuid.UUID, drug_id: uuid.UUID,
                batch_id: uuid.UUID, quantity: int) -> list[tuple[StockBatch, int]]:
    """A scanned batch: must be this drug, this branch, active, unexpired, enough."""
    batch = db.scalar(select(StockBatch).where(
        StockBatch.id == batch_id, StockBatch.organization_id == principal.organization_id
    ).with_for_update())
    if batch is None or batch.drug_id != drug_id or batch.branch_id != branch_id:
        raise HTTPException(status_code=422,
                            detail="The batch does not belong to this drug and branch")
    if batch.status != "active" or batch.expiry_date < date.today():
        raise HTTPException(status_code=409,
                            detail=f"Batch {batch.batch_number} is {batch.status} or expired")
    if batch.quantity_on_hand < quantity:
        raise HTTPException(status_code=409, detail=(
            f"Batch {batch.batch_number}: {batch.quantity_on_hand} on hand, {quantity} requested"))
    return [(batch, quantity)]


def _sale_out(db: Session, principal: Principal, inv: Invoice) -> SaleOut:
    items = db.scalars(select(InvoiceItem).where(InvoiceItem.invoice_id == inv.id).order_by(
        InvoiceItem.seq)).all()
    payments = db.scalars(select(Payment).where(Payment.invoice_id == inv.id).order_by(
        Payment.created_at)).all()
    detail = InvoiceDetailOut.model_validate(inv)
    detail.items = [InvoiceItemOut.model_validate(i) for i in items]
    detail.payments = [PaymentOut.model_validate(p) for p in payments]
    notes = db.scalars(select(CreditNote).where(CreditNote.invoice_id == inv.id).order_by(
        CreditNote.created_at)).all()
    note_items = db.scalars(select(CreditNoteItem).where(
        CreditNoteItem.credit_note_id.in_([n.id for n in notes]))).all() if notes else []
    returned: dict[uuid.UUID, int] = {}
    for ni in note_items:
        returned[ni.invoice_item_id] = returned.get(ni.invoice_item_id, 0) + ni.quantity
    cn_out = []
    for n in notes:
        o = CreditNoteOut.model_validate(n)
        o.items = [CreditNoteItemOut.model_validate(i) for i in note_items
                   if i.credit_note_id == n.id]
        cn_out.append(o)
    drugs = {d.id: d for d in db.scalars(select(DrugCatalog).where(
        DrugCatalog.id.in_([i.drug_id for i in items if i.drug_id]))).all()}
    batches = {b.id: b for b in db.scalars(select(StockBatch).where(
        StockBatch.id.in_([i.batch_id for i in items if i.batch_id]))).all()}
    products = products_for(db, principal.organization_id,
                            [i.drug_id for i in items if i.drug_id])
    lines = []
    gst: dict[float, dict] = {}
    for i in items:
        tax = money(i.line_tax)
        cgst, sgst = split_gst(tax)
        taxable = money(Decimal(str(i.line_total)) - tax)
        b = batches.get(i.batch_id) if i.batch_id else None
        p = products.get(i.drug_id) if i.drug_id else None
        lines.append(SaleLineOut(
            invoice_item_id=i.id, drug_id=i.drug_id,
            generic_name=drugs[i.drug_id].generic_name if i.drug_id in drugs else i.description,
            batch_id=i.batch_id, batch_number=b.batch_number if b else "",
            expiry_date=b.expiry_date if b else None, hsn_code=i.hsn_code,
            quantity=i.quantity, returned_quantity=returned.get(i.id, 0), mrp=float(i.mrp),
            unit_price=float(i.unit_price), gst_rate=float(i.tax_rate), taxable=float(taxable),
            cgst=float(cgst), sgst=float(sgst), line_total=float(i.line_total),
            schedule=p.schedule if p else "otc"))
        g = gst.setdefault(float(i.tax_rate), {"rate": float(i.tax_rate), "taxable": Decimal(0),
                                                "cgst": Decimal(0), "sgst": Decimal(0)})
        g["taxable"] += taxable
        g["cgst"] += cgst
        g["sgst"] += sgst
    patient = db.get(Patient, inv.patient_id) if inv.patient_id else None
    rx_id = db.scalar(select(Dispense.prescription_id).where(Dispense.id == inv.dispense_id)) \
        if inv.dispense_id else None
    return SaleOut(
        invoice=detail, lines=lines, credit_notes=cn_out,
        patient_name=patient.full_name if patient else inv.customer_name,
        patient_uhid=patient.uhid if patient else "", prescription_id=rx_id,
        balance_due=float(balance_due(db, inv)),
        gst_summary=[{k: (float(v) if isinstance(v, Decimal) else v) for k, v in g.items()}
                     for _, g in sorted(gst.items())])


def _record_payment(db: Session, principal: Principal, inv: Invoice, method: str,
                    amount: Decimal) -> Payment:
    pay = Payment(organization_id=principal.organization_id, invoice_id=inv.id, amount=amount,
                  method=method, gateway="manual", status="succeeded",
                  created_by=principal.user_id)
    db.add(pay)
    db.flush()
    inv.amount_paid = money(Decimal(str(inv.amount_paid)) + amount)
    post_ledger(db, organization_id=principal.organization_id, invoice_id=inv.id,
                entry_type="payment", direction="credit", amount=amount,
                description=f"{method.upper()} payment for {inv.invoice_number}",
                actor_user_id=principal.user_id, payment_id=pay.id)
    return pay


@router.post("/sales", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
def create_sale(
    payload: SaleIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("pharmacy.sell")),
    db: Session = Depends(get_db, scope="function"),
) -> SaleOut:
    body = payload.model_dump(mode="json")
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint="POST /pharmacy/sales", payload=body)
    if replay:
        return SaleOut.model_validate(replay["body"])
    org = principal.organization_id
    load_branch(db, principal, payload.branch_id)
    settings = settings_for(db, org)
    drug_ids = list({i.drug_id for i in payload.items})
    for d in drug_ids:
        _drug(db, d)
    products = products_for(db, org, drug_ids)

    # --- subject and prescription rules
    patient_id = payload.patient_id
    rx = None
    if payload.prescription_id is not None:
        rx = db.scalar(select(Prescription).where(
            Prescription.id == payload.prescription_id,
            Prescription.organization_id == org).with_for_update())
        if rx is None:
            raise HTTPException(status_code=404, detail="Prescription not found")
        if rx.status != "signed":
            raise HTTPException(status_code=409,
                                detail=f"Prescription must be signed (status: {rx.status})")
        if patient_id is not None and patient_id != rx.patient_id:
            raise HTTPException(status_code=422,
                                detail="patient_id does not match the prescription")
        patient_id = rx.patient_id
        on_rx = set(db.scalars(select(PrescriptionItem.drug_id).where(
            PrescriptionItem.prescription_id == rx.id)).all())
        off = [str(d) for d in drug_ids if d not in on_rx]
        if off:
            raise HTTPException(status_code=422,
                                detail="Drug(s) not on the prescription: " + ", ".join(off))
        totals: dict[uuid.UUID, int] = {}
        for i in payload.items:
            totals[i.drug_id] = totals.get(i.drug_id, 0) + i.quantity
        _enforce_rx_dispense_caps(db, principal, rx, DispenseIn(
            prescription_id=rx.id, items=[DispenseItemIn(drug_id=d, quantity=q)
                                          for d, q in totals.items()]))
    elif settings.require_rx_for_scheduled:
        scheduled = [str(d) for d in drug_ids
                     if products.get(d) and products[d].schedule in SCHEDULES_NEEDING_RX]
        if scheduled:
            raise HTTPException(status_code=422, detail=(
                "Schedule H/H1/X drug(s) need a signed prescription: " + ", ".join(scheduled)))
    if patient_id is not None:
        patient = db.scalar(select(Patient).where(Patient.id == patient_id,
                                                  Patient.organization_id == org))
        if patient is None or patient.status == "merged":
            raise HTTPException(status_code=404, detail="Patient not found")

    # --- dispense (stock out, in this transaction)
    dispense = Dispense(organization_id=org, branch_id=payload.branch_id,
                        prescription_id=payload.prescription_id, patient_id=patient_id,
                        customer_name=payload.customer_name if patient_id is None else "",
                        notes=payload.notes, dispensed_by=principal.user_id)
    db.add(dispense)
    db.flush()
    taken: list[tuple[DispenseItem, StockBatch]] = []
    for item in payload.items:
        allocations = (_take_batch(db, principal, payload.branch_id, item.drug_id,
                                   item.batch_id, item.quantity)
                       if item.batch_id else
                       allocate_fefo(db, organization_id=org, branch_id=payload.branch_id,
                                     drug_id=item.drug_id, quantity=item.quantity))
        for batch, qty in allocations:
            di = DispenseItem(organization_id=org, dispense_id=dispense.id, batch_id=batch.id,
                              drug_id=item.drug_id, quantity=qty, unit_price=batch.unit_cost)
            db.add(di)
            db.flush()
            db.add(StockMovement(organization_id=org, batch_id=batch.id, movement_type="dispense",
                                 direction="out", quantity=qty, dispense_id=dispense.id,
                                 patient_id=patient_id, created_by=principal.user_id,
                                 reason=f"Sale {dispense.id}"))
            db.flush()
            taken.append((di, batch))

    # --- price and tax
    priced: list[tuple[int, Decimal, Decimal]] = []
    for di, batch in taken:
        p = unit_price(batch, products.get(di.drug_id), settings)
        if p is None:
            raise HTTPException(status_code=422, detail=(
                f"No price for batch {batch.batch_number}: set its selling price or MRP, "
                "or a margin"))
        rate = Decimal(str(products[di.drug_id].gst_rate)) if di.drug_id in products \
            else Decimal("0")
        priced.append((di.quantity, p, rate))
    gross_total, discount, taxable, tax, net = inclusive_totals(
        priced, Decimal(str(payload.discount)))
    if settings.round_to_rupee:
        total_now = money(sum(net, Decimal("0")))
        fraction = total_now - total_now.to_integral_value(rounding="ROUND_FLOOR")
        if fraction > 0:  # round down only, in the customer's favour
            gross_total, discount, taxable, tax, net = inclusive_totals(
                priced, Decimal(str(payload.discount)) + fraction)
    if gross_total > 0 and discount > 0:
        pct = discount * 100 / gross_total
        limit_pct = Decimal(str(settings.max_discount_pct))
        if pct > limit_pct + Decimal("0.005") and \
                "pharmacy.discount_override" not in principal.permissions:
            raise HTTPException(status_code=403, detail=(
                f"Discount {pct:.2f}% exceeds the {limit_pct}% limit; "
                "a user with discount approval must bill it"))
    total = money(sum(net, Decimal("0")))
    tax_total = money(sum(tax, Decimal("0")))

    # --- tax invoice (draft → items → issued)
    inv = Invoice(organization_id=org, branch_id=payload.branch_id, patient_id=patient_id,
                  invoice_number=next_invoice_number(db, org), status="draft",
                  subtotal=money(total - tax_total + discount), discount=discount,
                  tax_total=tax_total, total=total, amount_paid=0, notes=payload.notes,
                  invoice_kind="pharmacy", prices_include_tax=True, dispense_id=dispense.id,
                  customer_name=payload.customer_name if patient_id is None else "",
                  created_by=principal.user_id)
    db.add(inv)
    db.flush()
    for seq, ((di, batch), (qty, price, rate), t, n) in enumerate(zip(taken, priced, tax, net)):
        prod = products.get(di.drug_id)
        name = db.scalar(select(DrugCatalog.generic_name).where(DrugCatalog.id == di.drug_id))
        db.add(InvoiceItem(
            organization_id=org, invoice_id=inv.id, item_type="pharmacy",
            description=f"{name} (batch {batch.batch_number})"[:300], quantity=qty,
            unit_price=price, tax_rate=rate, line_total=n, line_tax=t, seq=seq,
            drug_id=di.drug_id, batch_id=batch.id, dispense_item_id=di.id,
            hsn_code=prod.hsn_code if prod else "", mrp=money(batch.mrp)))
    db.flush()
    inv.status = "issued"
    inv.issued_at = datetime.now(timezone.utc)
    if total > 0:
        post_ledger(db, organization_id=org, invoice_id=inv.id, entry_type="charge",
                    direction="debit", amount=total,
                    description=f"Pharmacy sale {inv.invoice_number}",
                    actor_user_id=principal.user_id)

    # --- payments
    paid = money(sum((Decimal(str(p.amount)) for p in payload.payments), Decimal("0")))
    if paid > total:
        raise HTTPException(status_code=422, detail=f"Payments {paid} exceed the bill {total}")
    if patient_id is None and paid != total:
        raise HTTPException(status_code=422,
                            detail="A walk-in sale must be paid in full at the counter")
    for p in payload.payments:
        _record_payment(db, principal, inv, p.method, money(p.amount))
    if total == 0:
        inv.status = "paid"
    settle_paid_status(db, inv)
    db.flush()
    assert_ledger_consistent(db, inv)
    _audit(db, principal, request, "pharmacy.sale", "invoice", inv.id, {
        "invoice_number": inv.invoice_number, "dispense_id": str(dispense.id),
        "prescription_id": str(rx.id) if rx else None,
        "patient_id": str(patient_id) if patient_id else None,
        "walk_in": patient_id is None, "total": str(total), "discount": str(discount),
        "paid": str(paid), "items": [{"drug_id": str(di.drug_id), "batch_id": str(b.id),
                                      "quantity": di.quantity} for di, b in taken]})
    out = _sale_out(db, principal, inv)
    idempotent_store(db, organization_id=org, key=idempotency_key,
                     endpoint="POST /pharmacy/sales", payload=body, status=201,
                     body=out.model_dump(mode="json"))
    return out


def _get_sale(db: Session, principal: Principal, invoice_id: uuid.UUID, *,
              lock: bool = False) -> Invoice:
    q = select(Invoice).where(Invoice.id == invoice_id,
                              Invoice.organization_id == principal.organization_id,
                              Invoice.invoice_kind == "pharmacy")
    inv = db.scalar(q.with_for_update() if lock else q)
    if inv is None:
        raise HTTPException(status_code=404, detail="Pharmacy sale not found")
    return inv


@router.get("/sales", response_model=PageOut)
def list_sales(
    branch_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    limit: int = 50,
    offset: int = 0,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> PageOut:
    limit = max(1, min(limit, MAX_LIMIT))
    cond = [Invoice.organization_id == principal.organization_id,
            Invoice.invoice_kind == "pharmacy"]
    if branch_id:
        cond.append(Invoice.branch_id == branch_id)
    if from_date:
        cond.append(Invoice.issued_at >= datetime.combine(from_date, datetime.min.time(),
                                                          tzinfo=timezone.utc))
    if to_date:
        cond.append(Invoice.issued_at < datetime.combine(to_date + timedelta(days=1),
                                                         datetime.min.time(), tzinfo=timezone.utc))
    total = db.scalar(select(func.count()).select_from(Invoice).where(*cond)) or 0
    rows = db.scalars(select(Invoice).where(*cond).order_by(Invoice.created_at.desc())
                      .limit(limit).offset(max(0, offset))).all()
    names = {p.id: p.full_name for p in db.scalars(select(Patient).where(
        Patient.id.in_([r.patient_id for r in rows if r.patient_id]))).all()}
    items = [{"id": str(r.id), "invoice_number": r.invoice_number, "status": r.status,
              "issued_at": r.issued_at.isoformat() if r.issued_at else None,
              "customer": names.get(r.patient_id, r.customer_name),
              "total": float(r.total), "credited_total": float(r.credited_total),
              "amount_paid": float(r.amount_paid), "branch_id": str(r.branch_id)}
             for r in rows]
    return PageOut(items=items, total=total, limit=limit, offset=offset)


@router.get("/sales/{invoice_id}", response_model=SaleOut)
def get_sale(
    invoice_id: uuid.UUID,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> SaleOut:
    return _sale_out(db, principal, _get_sale(db, principal, invoice_id))


def _apply_return(db: Session, principal: Principal, request: Request, inv: Invoice,
                  wanted: list[tuple[uuid.UUID, int, bool]], reason: str,
                  kind: str) -> CreditNote:
    """Credit note for ``wanted = [(invoice_item_id, quantity, restock)]``.

    Write order respects the immutable credit note: plan everything, then
    insert the note with its final refund figures, then its lines, the
    ledger credit and the refunds.
    """
    org = principal.organization_id
    if inv.status not in ("issued", "paid"):
        raise HTTPException(status_code=409, detail=f"Cannot return against a {inv.status} sale")
    items = {i.id: i for i in db.scalars(select(InvoiceItem).where(
        InvoiceItem.invoice_id == inv.id)).all()}
    prior = {iid: (int(q or 0), money(a or 0), money(t or 0)) for iid, q, a, t in db.execute(
        select(CreditNoteItem.invoice_item_id, func.sum(CreditNoteItem.quantity),
               func.sum(CreditNoteItem.amount), func.sum(CreditNoteItem.tax))
        .join(CreditNote, CreditNote.id == CreditNoteItem.credit_note_id)
        .where(CreditNote.invoice_id == inv.id).group_by(CreditNoteItem.invoice_item_id)).all()}

    # 1. plan the lines (amounts, restock) — no writes yet
    planned: list[tuple[InvoiceItem, int, Decimal, Decimal, StockBatch | None]] = []
    seen: set[uuid.UUID] = set()
    for item_id, qty, restock in wanted:
        if item_id in seen:
            raise HTTPException(status_code=422, detail="Each line may be returned once per note")
        seen.add(item_id)
        it = items.get(item_id)
        if it is None:
            raise HTTPException(status_code=422, detail=f"Line {item_id} is not on this sale")
        done_q, done_a, done_t = prior.get(item_id, (0, Decimal("0"), Decimal("0")))
        remaining = it.quantity - done_q
        if qty > remaining:
            raise HTTPException(status_code=422, detail=(
                f"Only {remaining} unit(s) of this line can still be returned"))
        line_total, line_tax = money(it.line_total), money(it.line_tax)
        if qty == remaining:  # the last units take exactly what is left (no paisa drift)
            amount, tax = money(line_total - done_a), money(line_tax - done_t)
        else:
            amount = money(line_total * qty / it.quantity)
            tax = money(line_tax * qty / it.quantity)
        if amount <= 0:
            raise HTTPException(status_code=422, detail="Nothing left to credit on this line")
        batch = None
        if restock and it.batch_id:
            b = db.scalar(select(StockBatch).where(StockBatch.id == it.batch_id).with_for_update())
            if b is not None and b.status != "recalled" and b.expiry_date >= date.today():
                batch = b  # expired, recalled or damaged stock never comes back
        planned.append((it, qty, amount, tax, batch))
    tax_total = money(sum((t for _, _, _, t, _ in planned), Decimal("0")))
    total = money(sum((a for _, _, a, _, _ in planned), Decimal("0")))

    # 2. credit the bill; refund whatever is now overpaid. Order: cash first (it
    #    can be handed back at the counter), then UPI, then card; within a method,
    #    the latest payment first. Payments of one sale share a timestamp, so the
    #    order must not depend on time alone.
    inv.credited_total = money(Decimal(str(inv.credited_total)) + total)
    overpaid = money(Decimal(str(inv.amount_paid)) - net_total(inv))
    refunds: list[tuple[Payment, Decimal, Decimal]] = []  # (payment, take, room)
    left = max(overpaid, Decimal("0"))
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

    # 3. the immutable note, with its final figures
    note = CreditNote(organization_id=org, branch_id=inv.branch_id, invoice_id=inv.id,
                      reason=reason, kind=kind, created_by=principal.user_id,
                      cn_number=next_number(db, org, prefix="CN", table="credit_notes",
                                            column="cn_number"),
                      taxable_total=money(total - tax_total), tax_total=tax_total, total=total,
                      refunded_amount=refunded,
                      refund_method="+".join(sorted({p.method for p, _, _ in refunds}))[:10])
    db.add(note)
    db.flush()
    for it, qty, amount, tax, batch in planned:
        db.add(CreditNoteItem(organization_id=org, credit_note_id=note.id, invoice_item_id=it.id,
                              quantity=qty, restocked=batch is not None,
                              taxable=money(amount - tax), tax=tax, amount=amount))
        if batch is not None:
            db.add(StockMovement(organization_id=org, batch_id=batch.id,
                                 movement_type="return", direction="in", quantity=qty,
                                 dispense_id=inv.dispense_id, patient_id=inv.patient_id,
                                 created_by=principal.user_id,
                                 reason=(f"{note.cn_number} on {inv.invoice_number}: "
                                         f"{reason}")[:300]))
    db.flush()
    post_ledger(db, organization_id=org, invoice_id=inv.id, entry_type="credit_note",
                direction="credit", amount=total,
                description=f"Credit note {note.cn_number} on {inv.invoice_number}",
                actor_user_id=principal.user_id, credit_note_id=note.id)

    # 4. refunds
    for pay, take, room in refunds:
        ref = Refund(organization_id=org, payment_id=pay.id, amount=take,
                     reason=f"{note.cn_number}: {reason}"[:300], status="succeeded",
                     gateway_ref=f"manual_{note.cn_number}", created_by=principal.user_id)
        db.add(ref)
        db.flush()
        pay.status = "refunded" if take == room else "partially_refunded"
        pay.updated_at = datetime.now(timezone.utc)
        inv.amount_paid = money(Decimal(str(inv.amount_paid)) - take)
        post_ledger(db, organization_id=org, invoice_id=inv.id, entry_type="refund",
                    direction="debit", amount=take,
                    description=f"Refund {note.cn_number} ({pay.method.upper()})",
                    actor_user_id=principal.user_id, refund_id=ref.id)
    inv.status = "paid" if money(Decimal(str(inv.amount_paid))) >= net_total(inv) else "issued"
    inv.updated_at = datetime.now(timezone.utc)
    db.flush()
    assert_ledger_consistent(db, inv)
    _audit(db, principal, request, f"pharmacy.{kind}", "credit_note", note.id, {
        "invoice_id": str(inv.id), "cn_number": note.cn_number, "total": str(total),
        "refunded": str(refunded),
        "items": [{"invoice_item_id": str(i), "quantity": q} for i, q, _ in wanted]})
    return note


@router.post("/sales/{invoice_id}/returns", response_model=SaleOut,
             status_code=status.HTTP_201_CREATED)
def return_items(
    invoice_id: uuid.UUID,
    payload: ReturnIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("pharmacy.sell")),
    db: Session = Depends(get_db, scope="function"),
) -> SaleOut:
    body = {**payload.model_dump(mode="json"), "invoice_id": str(invoice_id)}
    endpoint = "POST /pharmacy/sales/{id}/returns"
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=endpoint, payload=body)
    if replay:
        return SaleOut.model_validate(replay["body"])
    inv = _get_sale(db, principal, invoice_id, lock=True)
    _apply_return(db, principal, request, inv,
                  [(i.invoice_item_id, i.quantity, i.restock) for i in payload.items],
                  payload.reason, "return")
    out = _sale_out(db, principal, inv)
    idempotent_store(db, organization_id=principal.organization_id, key=idempotency_key,
                     endpoint=endpoint, payload=body, status=201,
                     body=out.model_dump(mode="json"))
    return out


@router.post("/sales/{invoice_id}/cancel", response_model=SaleOut)
def cancel_sale(
    invoice_id: uuid.UUID,
    payload: CancelIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(require_permission("pharmacy.sell")),
    db: Session = Depends(get_db, scope="function"),
) -> SaleOut:
    """Cancel = credit every unit not yet returned, restock it, refund in full."""
    body = {**payload.model_dump(mode="json"), "invoice_id": str(invoice_id)}
    endpoint = "POST /pharmacy/sales/{id}/cancel"
    replay = idempotent_replay(db, organization_id=principal.organization_id,
                               key=idempotency_key, endpoint=endpoint, payload=body)
    if replay:
        return SaleOut.model_validate(replay["body"])
    inv = _get_sale(db, principal, invoice_id, lock=True)
    current = _sale_out(db, principal, inv)
    wanted = [(ln.invoice_item_id, ln.quantity - ln.returned_quantity, True)
              for ln in current.lines if ln.quantity > ln.returned_quantity]
    if not wanted:
        raise HTTPException(status_code=409, detail="Everything on this sale is already returned")
    _apply_return(db, principal, request, inv, wanted, payload.reason, "cancel")
    out = _sale_out(db, principal, inv)
    idempotent_store(db, organization_id=principal.organization_id, key=idempotency_key,
                     endpoint=endpoint, payload=body, status=200,
                     body=out.model_dump(mode="json"))
    return out


# --- reports ----------------------------------------------------------------------------
def _range(from_date: date | None, to_date: date | None) -> tuple[datetime, datetime]:
    end = to_date or date.today()
    start = from_date or end - timedelta(days=30)
    if start > end:
        raise HTTPException(status_code=422, detail="from_date is after to_date")
    return (datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc),
            datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))


@router.get("/reports/sales")
def report_sales(
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    principal: Principal = Depends(require_permission("pharmacy.reports")),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    """Day-wise sales, payment methods, returns and GST by rate (net of credit notes)."""
    start, end = _range(from_date, to_date)
    org = principal.organization_id
    cond = [Invoice.organization_id == org, Invoice.invoice_kind == "pharmacy",
            Invoice.status.in_(("issued", "paid")), Invoice.issued_at >= start,
            Invoice.issued_at < end]
    if branch_id:
        cond.append(Invoice.branch_id == branch_id)
    day = func.date(Invoice.issued_at)
    days = [{"date": d.isoformat(), "bills": n, "gross": float(t), "returns": float(c),
             "net": float(money(t) - money(c)), "tax": float(x)}
            for d, n, t, c, x in db.execute(
                select(day, func.count(), func.sum(Invoice.total), func.sum(Invoice.credited_total),
                       func.sum(Invoice.tax_total)).where(*cond).group_by(day).order_by(day)).all()]
    methods = [{"method": m, "amount": float(a)} for m, a in db.execute(
        select(Payment.method, func.sum(Payment.amount)).join(Invoice, Invoice.id ==
                                                              Payment.invoice_id)
        .where(*cond, Payment.status.in_(("succeeded", "partially_refunded", "refunded")))
        .group_by(Payment.method)).all()]
    refunds = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).join(
        Payment, Payment.id == Refund.payment_id).join(Invoice, Invoice.id == Payment.invoice_id)
        .where(*cond)) or 0
    gst_sold = {float(r): (money(t or 0), money(x or 0)) for r, t, x in db.execute(
        select(InvoiceItem.tax_rate, func.sum(InvoiceItem.line_total - InvoiceItem.line_tax),
               func.sum(InvoiceItem.line_tax)).join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .where(*cond).group_by(InvoiceItem.tax_rate)).all()}
    gst_back = {float(r): (money(t or 0), money(x or 0)) for r, t, x in db.execute(
        select(InvoiceItem.tax_rate, func.sum(CreditNoteItem.taxable), func.sum(CreditNoteItem.tax))
        .join(InvoiceItem, InvoiceItem.id == CreditNoteItem.invoice_item_id)
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id).where(*cond)
        .group_by(InvoiceItem.tax_rate)).all()}
    gst = []
    for rate in sorted(set(gst_sold) | set(gst_back)):
        t1, x1 = gst_sold.get(rate, (Decimal(0), Decimal(0)))
        t2, x2 = gst_back.get(rate, (Decimal(0), Decimal(0)))
        cg, sg = split_gst(x1 - x2)
        gst.append({"rate": rate, "taxable": float(t1 - t2), "tax": float(x1 - x2),
                    "cgst": float(cg), "sgst": float(sg)})
    return {"from_date": start.date().isoformat(),
            "to_date": (end - timedelta(days=1)).date().isoformat(),
            "days": days, "payment_methods": methods, "refunds": float(refunds), "gst": gst,
            "totals": {"bills": sum(d["bills"] for d in days),
                       "gross": float(sum(Decimal(str(d["gross"])) for d in days)),
                       "returns": float(sum(Decimal(str(d["returns"])) for d in days)),
                       "net": float(sum(Decimal(str(d["net"])) for d in days))}}


@router.get("/reports/hsn")
def report_hsn(
    from_date: date | None = None,
    to_date: date | None = None,
    principal: Principal = Depends(require_permission("pharmacy.reports")),
    db: Session = Depends(get_db, scope="function"),
) -> list[dict]:
    """HSN-wise outward supply summary (sales less returns), for GST returns."""
    start, end = _range(from_date, to_date)
    cond = [Invoice.organization_id == principal.organization_id,
            Invoice.invoice_kind == "pharmacy", Invoice.status.in_(("issued", "paid")),
            Invoice.issued_at >= start, Invoice.issued_at < end]
    sold = db.execute(select(InvoiceItem.hsn_code, InvoiceItem.tax_rate,
                             func.sum(InvoiceItem.quantity),
                             func.sum(InvoiceItem.line_total - InvoiceItem.line_tax),
                             func.sum(InvoiceItem.line_tax))
                      .join(Invoice, Invoice.id == InvoiceItem.invoice_id).where(*cond)
                      .group_by(InvoiceItem.hsn_code, InvoiceItem.tax_rate)).all()
    back = {(h, float(r)): (int(q or 0), money(t or 0), money(x or 0)) for h, r, q, t, x in
            db.execute(select(InvoiceItem.hsn_code, InvoiceItem.tax_rate,
                              func.sum(CreditNoteItem.quantity), func.sum(CreditNoteItem.taxable),
                              func.sum(CreditNoteItem.tax))
                       .join(InvoiceItem, InvoiceItem.id == CreditNoteItem.invoice_item_id)
                       .join(Invoice, Invoice.id == InvoiceItem.invoice_id).where(*cond)
                       .group_by(InvoiceItem.hsn_code, InvoiceItem.tax_rate)).all()}
    out = []
    for hsn, rate, qty, taxable, tax in sold:
        bq, bt, bx = back.get((hsn, float(rate)), (0, Decimal(0), Decimal(0)))
        cg, sg = split_gst(money(tax) - bx)
        out.append({"hsn_code": hsn or "(not set)", "rate": float(rate),
                    "quantity": int(qty) - bq, "taxable": float(money(taxable) - bt),
                    "tax": float(money(tax) - bx), "cgst": float(cg), "sgst": float(sg)})
    return out


@router.get("/reports/purchases")
def report_purchases(
    from_date: date | None = None,
    to_date: date | None = None,
    principal: Principal = Depends(require_permission("pharmacy.reports")),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    start, end = _range(from_date, to_date)
    rows = db.execute(
        select(Supplier.name, func.count(GoodsReceipt.id), func.sum(GoodsReceipt.taxable_total),
               func.sum(GoodsReceipt.tax_total), func.sum(GoodsReceipt.total))
        .join(Supplier, Supplier.id == GoodsReceipt.supplier_id)
        .where(GoodsReceipt.organization_id == principal.organization_id,
               GoodsReceipt.created_at >= start, GoodsReceipt.created_at < end)
        .group_by(Supplier.name).order_by(Supplier.name)).all()
    suppliers = [{"supplier": n, "receipts": c, "taxable": float(t), "tax": float(x),
                  "total": float(s)} for n, c, t, x, s in rows]
    return {"suppliers": suppliers,
            "total": float(sum(Decimal(str(r["total"])) for r in suppliers))}


@router.get("/reports/profit")
def report_profit(
    from_date: date | None = None,
    to_date: date | None = None,
    principal: Principal = Depends(require_permission("pharmacy.reports")),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    """Per drug: units, revenue excluding GST, cost of goods (batch cost) and margin,
    all net of returns. The cost is the batch's purchase cost excluding GST."""
    start, end = _range(from_date, to_date)
    cond = [Invoice.organization_id == principal.organization_id,
            Invoice.invoice_kind == "pharmacy", Invoice.status.in_(("issued", "paid")),
            Invoice.issued_at >= start, Invoice.issued_at < end]
    sold = db.execute(select(InvoiceItem.drug_id, func.sum(InvoiceItem.quantity),
                             func.sum(InvoiceItem.line_total - InvoiceItem.line_tax),
                             func.sum(InvoiceItem.quantity * StockBatch.unit_cost))
                      .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
                      .join(StockBatch, StockBatch.id == InvoiceItem.batch_id)
                      .where(*cond).group_by(InvoiceItem.drug_id)).all()
    back = {d: (int(q or 0), money(t or 0), money(c or 0)) for d, q, t, c in db.execute(
        select(InvoiceItem.drug_id, func.sum(CreditNoteItem.quantity),
               func.sum(CreditNoteItem.taxable),
               func.sum(case((CreditNoteItem.restocked.is_(True),
                              CreditNoteItem.quantity * StockBatch.unit_cost), else_=0)))
        .join(InvoiceItem, InvoiceItem.id == CreditNoteItem.invoice_item_id)
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .join(StockBatch, StockBatch.id == InvoiceItem.batch_id)
        .where(*cond).group_by(InvoiceItem.drug_id)).all()}
    names = {d.id: d.generic_name for d in db.scalars(select(DrugCatalog).where(
        DrugCatalog.id.in_([r[0] for r in sold]))).all()}
    lines = []
    for drug_id, qty, revenue, cost in sold:
        bq, bt, bc = back.get(drug_id, (0, Decimal(0), Decimal(0)))
        rev = money(revenue) - bt
        cogs = money(cost or 0) - bc  # damaged returns stay a cost
        lines.append({"drug_id": str(drug_id), "generic_name": names.get(drug_id, ""),
                      "units": int(qty) - bq, "revenue": float(rev), "cost": float(cogs),
                      "margin": float(rev - cogs),
                      "margin_pct": float(money((rev - cogs) * 100 / rev)) if rev > 0 else 0.0})
    lines.sort(key=lambda r: -r["margin"])
    rev_t = sum(Decimal(str(r["revenue"])) for r in lines)
    cost_t = sum(Decimal(str(r["cost"])) for r in lines)
    return {"lines": lines, "revenue": float(rev_t), "cost": float(cost_t),
            "margin": float(rev_t - cost_t)}


@router.get("/reports/stock-alerts")
def report_stock_alerts(
    days: int = Query(default=90, ge=1, le=730),
    branch_id: uuid.UUID | None = None,
    principal: Principal = Depends(require_permission("pharmacy.read")),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    """Batches expiring within ``days`` and products at or below their reorder level."""
    org = principal.organization_id
    today = date.today()
    bq = select(StockBatch, DrugCatalog.generic_name).join(
        DrugCatalog, DrugCatalog.id == StockBatch.drug_id).where(
        StockBatch.organization_id == org, StockBatch.quantity_on_hand > 0,
        StockBatch.status == "active", StockBatch.expiry_date <= today + timedelta(days=days))
    if branch_id:
        bq = bq.where(StockBatch.branch_id == branch_id)
    expiring = [{"batch_id": str(b.id), "generic_name": n, "batch_number": b.batch_number,
                 "expiry_date": b.expiry_date.isoformat(),
                 "days_left": (b.expiry_date - today).days,
                 "quantity_on_hand": b.quantity_on_hand,
                 "value_at_cost": float(money(Decimal(b.quantity_on_hand) * money(b.unit_cost)))}
                for b, n in db.execute(bq.order_by(StockBatch.expiry_date)).all()]
    stock = on_hand_by_drug(db, org, branch_id)
    low = [{"drug_id": str(p.drug_id), "generic_name": n, "on_hand": stock.get(p.drug_id, 0),
            "reorder_level": p.reorder_level}
           for p, n in db.execute(select(PharmacyProduct, DrugCatalog.generic_name).join(
               DrugCatalog, DrugCatalog.id == PharmacyProduct.drug_id).where(
               PharmacyProduct.organization_id == org, PharmacyProduct.is_active.is_(True),
               PharmacyProduct.reorder_level > 0)).all()
           if stock.get(p.drug_id, 0) <= p.reorder_level]
    return {"expiring": expiring, "low_stock": sorted(low, key=lambda r: r["on_hand"])}


@router.get("/reports/schedule-register")
def report_schedule_register(
    from_date: date | None = None,
    to_date: date | None = None,
    schedule: str = Query(default="h1", pattern="^(h|h1|x)$"),
    principal: Principal = Depends(require_permission("pharmacy.reports")),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    """DRAFT register of scheduled-drug sales (date, patient, prescriber, drug,
    batch, quantity). The legal register format must be confirmed by a
    qualified reviewer before production use (OWNER_DECISIONS B6)."""
    start, end = _range(from_date, to_date)
    org = principal.organization_id
    from ..models import User  # local import: avoids a wide import list for one report
    rows = db.execute(
        select(Invoice.issued_at, Invoice.invoice_number, Patient.full_name, Patient.uhid,
               User.full_name, DrugCatalog.generic_name, StockBatch.batch_number,
               InvoiceItem.quantity)
        .join(InvoiceItem, InvoiceItem.invoice_id == Invoice.id)
        .join(PharmacyProduct, and_(PharmacyProduct.drug_id == InvoiceItem.drug_id,
                                    PharmacyProduct.organization_id == org))
        .join(DrugCatalog, DrugCatalog.id == InvoiceItem.drug_id)
        .join(StockBatch, StockBatch.id == InvoiceItem.batch_id)
        .outerjoin(Patient, Patient.id == Invoice.patient_id)
        .outerjoin(Dispense, Dispense.id == Invoice.dispense_id)
        .outerjoin(Prescription, Prescription.id == Dispense.prescription_id)
        .outerjoin(User, User.id == Prescription.prescriber_user_id)
        .where(Invoice.organization_id == org, Invoice.invoice_kind == "pharmacy",
               Invoice.issued_at >= start, Invoice.issued_at < end,
               PharmacyProduct.schedule == schedule)
        .order_by(Invoice.issued_at)).all()
    return {"schedule": schedule, "draft": True,
            "notice": "Draft format: confirm the statutory register with a qualified reviewer.",
            "entries": [{"date": i.isoformat() if i else None, "invoice_number": num,
                         "patient": pn or "", "uhid": uh or "", "prescriber": pr or "",
                         "drug": dn, "batch_number": bn, "quantity": q}
                        for i, num, pn, uh, pr, dn, bn, q in rows]}
