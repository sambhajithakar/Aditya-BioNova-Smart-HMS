"use client";

/**
 * Pharmacy purchasing (M9.1): supplier master, purchase orders and goods
 * receipts (GRN). A GRN creates priced stock batches (MRP, selling price,
 * barcode) and is immutable once saved; a wrong receipt is corrected by an
 * adjustment, never by editing it.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PharmacyTabs } from "@/components/PharmacyTabs";
import { ApiError, Branch, Drug, PageOf, api } from "@/lib/api";
import { useIdempotencyKey, useInFlight } from "@/lib/idempotency";
import { useLang } from "@/lib/lang";
import { defaultBranchId, useMe } from "@/lib/me";
import { GST_RATES, PurchaseOrder, Supplier, rupees } from "@/lib/pharmacyBilling";

type PoLine = { drug_id: string; quantity: string; rate: string; gst_rate: number };
type GrnLine = {
  drug_id: string; purchase_order_item_id?: string; batch_number: string; expiry_date: string;
  quantity: string; free_quantity: string; purchase_rate: string; gst_rate: number; mrp: string;
  selling_price: string; barcode: string;
};
type Grn = { id: string; grn_number: string; supplier_invoice_no: string; total: number; created_at: string };

const blankGrn = (drug = ""): GrnLine => ({
  drug_id: drug, batch_number: "", expiry_date: "", quantity: "", free_quantity: "0",
  purchase_rate: "", gst_rate: 12, mrp: "", selling_price: "0", barcode: "",
});

function PurchasingBody() {
  const { t } = useLang();
  const me = useMe();
  const { busy, run } = useInFlight();
  const grnKey = useIdempotencyKey();
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branchId, setBranchId] = useState("");
  const [drugs, setDrugs] = useState<Drug[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [pos, setPos] = useState<PurchaseOrder[]>([]);
  const [grns, setGrns] = useState<Grn[]>([]);
  const [sup, setSup] = useState({ name: "", gstin: "", drug_licence_no: "", phone: "" });
  const [poSupplier, setPoSupplier] = useState("");
  const [poLines, setPoLines] = useState<PoLine[]>([]);
  const [grnSupplier, setGrnSupplier] = useState("");
  const [grnPo, setGrnPo] = useState("");
  const [grnInvoice, setGrnInvoice] = useState("");
  const [grnLines, setGrnLines] = useState<GrnLine[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [b, d, s, p, g] = await Promise.all([
        api.get<Branch[]>("/branches"),
        api.get<Drug[]>("/prescriptions/drugs?limit=200"),
        api.get<Supplier[]>("/pharmacy/suppliers"),
        api.get<PageOf<PurchaseOrder>>("/pharmacy/purchase-orders?limit=50"),
        api.get<PageOf<Grn>>("/pharmacy/grns?limit=50"),
      ]);
      const active = b.filter((x) => x.status === "active");
      setBranches(active);
      setBranchId((prev) => prev || defaultBranchId(me, active));
      setDrugs(d);
      setSuppliers(s);
      setPos(p.items);
      setGrns(g.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [me]);

  useEffect(() => { void load(); }, [load]);

  const fail = (err: unknown) => setError(err instanceof ApiError ? err.message : String(err));
  const ok = (msg: string) => { setError(null); setNotice(msg); };

  async function addSupplier() {
    await run(async () => {
      try {
        await api.post("/pharmacy/suppliers", sup);
        setSup({ name: "", gstin: "", drug_licence_no: "", phone: "" });
        ok(t("phSaved"));
        await load();
      } catch (err) { fail(err); }
    });
  }

  async function createPo() {
    await run(async () => {
      try {
        await api.post("/pharmacy/purchase-orders", {
          branch_id: branchId, supplier_id: poSupplier,
          items: poLines.map((l) => ({ drug_id: l.drug_id, quantity: Number(l.quantity),
            rate: Number(l.rate) || 0, gst_rate: l.gst_rate })),
        });
        setPoLines([]);
        ok(t("phSaved"));
        await load();
      } catch (err) { fail(err); }
    });
  }

  async function poAction(id: string, action: "order" | "cancel") {
    await run(async () => {
      try {
        await api.post(`/pharmacy/purchase-orders/${id}/${action}`, {});
        ok(t("phSaved"));
        await load();
      } catch (err) { fail(err); }
    });
  }

  function pickPo(id: string) {
    setGrnPo(id);
    const po = pos.find((p) => p.id === id);
    if (!po) return;
    setGrnSupplier(po.supplier_id);
    setGrnLines(po.items.filter((i) => i.received_quantity < i.quantity).map((i) => ({
      ...blankGrn(i.drug_id), purchase_order_item_id: i.id,
      quantity: String(i.quantity - i.received_quantity), purchase_rate: String(i.rate),
      gst_rate: i.gst_rate,
    })));
  }

  async function saveGrn() {
    await run(async () => {
      try {
        await grnKey.run((k) => api.post("/pharmacy/grns", {
          branch_id: branchId, supplier_id: grnSupplier, supplier_invoice_no: grnInvoice,
          ...(grnPo ? { purchase_order_id: grnPo } : {}),
          items: grnLines.map((l) => ({
            drug_id: l.drug_id, batch_number: l.batch_number.trim(), expiry_date: l.expiry_date,
            quantity: Number(l.quantity), free_quantity: Number(l.free_quantity) || 0,
            purchase_rate: Number(l.purchase_rate) || 0, gst_rate: l.gst_rate,
            mrp: Number(l.mrp) || 0, selling_price: Number(l.selling_price) || 0,
            barcode: l.barcode.trim(),
            ...(l.purchase_order_item_id ? { purchase_order_item_id: l.purchase_order_item_id } : {}),
          })),
        }, k));
        setGrnLines([]);
        setGrnPo("");
        setGrnInvoice("");
        ok(t("phSaved"));
        await load();
      } catch (err) { fail(err); }
    });
  }

  const setGrnLine = (i: number, patch: Partial<GrnLine>) =>
    setGrnLines((prev) => prev.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const drugName = (id: string) => drugs.find((d) => d.id === id)?.generic_name ?? id.slice(0, 8);

  return (
    <main className="page">
      <PharmacyTabs active="/pharmacy/purchasing" />
      {error && <p className="error" role="alert" data-testid="purch-error">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      <div className="field">
        <label htmlFor="pu-branch">{t("branch")}</label>
        <select id="pu-branch" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
          {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
      </div>

      <section className="card">
        <h2 style={{ marginTop: 0 }}>{t("phSuppliers")}</h2>
        <ul data-testid="suppliers">
          {suppliers.map((s) => (
            <li key={s.id}>{s.name}{s.gstin && <> · {t("phGstin")} {s.gstin}</>}
              {s.drug_licence_no && <> · {t("phDrugLicence")} {s.drug_licence_no}</>}</li>
          ))}
        </ul>
        <div className="row">
          <input aria-label={t("phSupplierName")} placeholder={t("phSupplierName")} value={sup.name}
            onChange={(e) => setSup({ ...sup, name: e.target.value })} />
          <input aria-label={t("phGstin")} placeholder={t("phGstin")} value={sup.gstin} maxLength={15}
            onChange={(e) => setSup({ ...sup, gstin: e.target.value.toUpperCase() })} />
          <input aria-label={t("phDrugLicence")} placeholder={t("phDrugLicence")} value={sup.drug_licence_no}
            onChange={(e) => setSup({ ...sup, drug_licence_no: e.target.value })} />
          <input aria-label={t("phPhone")} placeholder={t("phPhone")} value={sup.phone}
            onChange={(e) => setSup({ ...sup, phone: e.target.value })} />
          <button type="button" disabled={busy || sup.name.trim().length < 2}
            onClick={() => void addSupplier()}>{t("phAddSupplier")}</button>
        </div>
      </section>

      <section className="card" style={{ marginTop: "1rem" }}>
        <h2 style={{ marginTop: 0 }}>{t("phPOs")}</h2>
        {pos.length === 0 ? <p className="muted">{t("phNone")}</p> : (
          <table data-testid="pos-table">
            <thead><tr><th scope="col">PO</th><th scope="col">{t("phSupplierName")}</th>
              <th scope="col">{t("phTotal")}</th><th scope="col">{t("phStatus")}</th><th scope="col" /></tr></thead>
            <tbody>
              {pos.map((p) => (
                <tr key={p.id}>
                  <td>{p.po_number}</td><td>{p.supplier_name}</td><td>{rupees(p.estimated_total)}</td>
                  <td><span className="badge">{t(`phPOStatus_${p.status}`)}</span></td>
                  <td>
                    {p.status === "draft" && (
                      <button type="button" className="secondary" disabled={busy}
                        onClick={() => void poAction(p.id, "order")}>{t("phMarkOrdered")}</button>
                    )}
                    {(p.status === "draft" || p.status === "ordered") && (
                      <button type="button" className="secondary" disabled={busy}
                        onClick={() => void poAction(p.id, "cancel")}>{t("phCancel")}</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <h3>{t("phNewPO")}</h3>
        <select aria-label={t("phSupplierName")} value={poSupplier} onChange={(e) => setPoSupplier(e.target.value)}>
          <option value="">—</option>
          {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        {poLines.map((l, i) => (
          <div className="row" key={i}>
            <select aria-label={t("phDrug")} value={l.drug_id}
              onChange={(e) => setPoLines((p) => p.map((x, j) => j === i ? { ...x, drug_id: e.target.value } : x))}>
              {drugs.map((d) => <option key={d.id} value={d.id}>{d.generic_name}</option>)}
            </select>
            <input aria-label={t("phQty")} type="number" min={1} placeholder={t("phQty")} value={l.quantity}
              onChange={(e) => setPoLines((p) => p.map((x, j) => j === i ? { ...x, quantity: e.target.value } : x))} />
            <input aria-label={t("phRate")} type="number" min={0} step="0.01" placeholder={t("phRate")} value={l.rate}
              onChange={(e) => setPoLines((p) => p.map((x, j) => j === i ? { ...x, rate: e.target.value } : x))} />
            <select aria-label={t("phGstRate")} value={l.gst_rate}
              onChange={(e) => setPoLines((p) => p.map((x, j) => j === i ? { ...x, gst_rate: Number(e.target.value) } : x))}>
              {GST_RATES.map((r) => <option key={r} value={r}>{r}%</option>)}
            </select>
          </div>
        ))}
        <div className="row" style={{ gap: "0.5rem" }}>
          <button type="button" className="secondary"
            onClick={() => setPoLines((p) => [...p, { drug_id: drugs[0]?.id ?? "", quantity: "", rate: "", gst_rate: 12 }])}>
            {t("phAddLine")}
          </button>
          <button type="button" disabled={busy || !poSupplier || poLines.length === 0}
            onClick={() => void createPo()}>{t("phCreatePO")}</button>
        </div>
      </section>

      <section className="card" style={{ marginTop: "1rem" }}>
        <h2 style={{ marginTop: 0 }}>{t("phReceive")}</h2>
        <div className="row">
          <div className="field">
            <label htmlFor="grn-po">{t("phAgainstPO")}</label>
            <select id="grn-po" value={grnPo} onChange={(e) => pickPo(e.target.value)}>
              <option value="">{t("phNoPO")}</option>
              {pos.filter((p) => p.status === "ordered" || p.status === "partial").map((p) => (
                <option key={p.id} value={p.id}>{p.po_number} · {p.supplier_name}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="grn-sup">{t("phSupplierName")}</label>
            <select id="grn-sup" value={grnSupplier} onChange={(e) => setGrnSupplier(e.target.value)}>
              <option value="">—</option>
              {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="grn-inv">{t("phSupplierInvoice")}</label>
            <input id="grn-inv" value={grnInvoice} maxLength={40} onChange={(e) => setGrnInvoice(e.target.value)} />
          </div>
        </div>
        {grnLines.map((l, i) => (
          <fieldset key={i} className="card" style={{ marginTop: "0.5rem" }} data-testid={`grn-line-${i}`}>
            <legend>{drugName(l.drug_id)}</legend>
            <div className="row">
              {!l.purchase_order_item_id && (
                <select aria-label={t("phDrug")} value={l.drug_id} onChange={(e) => setGrnLine(i, { drug_id: e.target.value })}>
                  {drugs.map((d) => <option key={d.id} value={d.id}>{d.generic_name}</option>)}
                </select>
              )}
              <input aria-label={t("phBatchNo")} placeholder={t("phBatchNo")} value={l.batch_number}
                onChange={(e) => setGrnLine(i, { batch_number: e.target.value })} />
              <input aria-label={t("phExpiry")} type="date" value={l.expiry_date}
                onChange={(e) => setGrnLine(i, { expiry_date: e.target.value })} />
              <input aria-label={t("phQty")} type="number" min={1} placeholder={t("phQty")} value={l.quantity}
                onChange={(e) => setGrnLine(i, { quantity: e.target.value })} />
              <input aria-label={t("phFree")} type="number" min={0} placeholder={t("phFree")} value={l.free_quantity}
                onChange={(e) => setGrnLine(i, { free_quantity: e.target.value })} />
              <input aria-label={t("phRate")} type="number" min={0} step="0.01" placeholder={t("phRate")}
                value={l.purchase_rate} onChange={(e) => setGrnLine(i, { purchase_rate: e.target.value })} />
              <select aria-label={t("phGstRate")} value={l.gst_rate} onChange={(e) => setGrnLine(i, { gst_rate: Number(e.target.value) })}>
                {GST_RATES.map((r) => <option key={r} value={r}>{r}%</option>)}
              </select>
              <input aria-label={t("phMrp")} type="number" min={0} step="0.01" placeholder={t("phMrp")} value={l.mrp}
                onChange={(e) => setGrnLine(i, { mrp: e.target.value })} />
              <input aria-label={t("phSellingPrice")} title={t("phSellingPrice")} type="number" min={0} step="0.01"
                value={l.selling_price} onChange={(e) => setGrnLine(i, { selling_price: e.target.value })} />
              <input aria-label={t("phBarcode")} placeholder={t("phBarcode")} value={l.barcode}
                onChange={(e) => setGrnLine(i, { barcode: e.target.value })} />
              <button type="button" className="secondary"
                onClick={() => setGrnLines((p) => p.filter((_, j) => j !== i))}>{t("phRemove")}</button>
            </div>
          </fieldset>
        ))}
        <div className="row" style={{ gap: "0.5rem", marginTop: "0.5rem" }}>
          <button type="button" className="secondary"
            onClick={() => setGrnLines((p) => [...p, blankGrn(drugs[0]?.id ?? "")])}>{t("phAddLine")}</button>
          <button type="button" disabled={busy || !grnSupplier || grnLines.length === 0}
            onClick={() => void saveGrn()} data-testid="grn-save">{t("phSaveGRN")}</button>
        </div>
        <h3>{t("phGRNs")}</h3>
        {grns.length === 0 ? <p className="muted">{t("phNone")}</p> : (
          <ul data-testid="grns">
            {grns.map((g) => (
              <li key={g.id}>{g.grn_number} · {new Date(g.created_at).toLocaleDateString()} ·{" "}
                {g.supplier_invoice_no || "—"} · {rupees(g.total)}</li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}

export default function PharmacyPurchasingPage() {
  return (
    <AppShell active="pharmacy">
      <PurchasingBody />
    </AppShell>
  );
}
