"use client";

/**
 * Pharmacy counter (M9.1): bill a sale in one step.
 *
 * Pick the customer (walk-in name, registered patient, or a signed
 * prescription), add medicines by barcode, batch number or name, set a
 * discount and the payments (cash, UPI, card or split), and save. The server
 * then does everything in one transaction: dispenses (FEFO or the scanned
 * batch), creates the GST tax invoice, records the payments, and returns the
 * figures this page shows and prints. Totals here are an estimate until saved.
 */
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PatientPicker } from "@/components/PatientPicker";
import { PharmacyTabs } from "@/components/PharmacyTabs";
import { ApiError, Branch, PageOf, Prescription, api } from "@/lib/api";
import { useIdempotencyKey, useInFlight } from "@/lib/idempotency";
import { useLang } from "@/lib/lang";
import { defaultBranchId, useMe } from "@/lib/me";
import {
  Lookup,
  LookupBatch,
  NEEDS_RX,
  PAY_METHODS,
  Product,
  Sale,
  estimateTotal,
  rupees,
} from "@/lib/pharmacyBilling";

type Mode = "walkin" | "patient" | "rx";
type Line = {
  drugId: string;
  name: string;
  schedule: string;
  quantity: number;
  batch: LookupBatch | null; // null = FEFO
  batches: LookupBatch[];
};
type Pay = { method: (typeof PAY_METHODS)[number]; amount: string };

function SaleBody() {
  const { t } = useLang();
  const me = useMe();
  const key = useIdempotencyKey();
  const { busy, run } = useInFlight();
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branchId, setBranchId] = useState("");
  const [mode, setMode] = useState<Mode>("walkin");
  const [customer, setCustomer] = useState("");
  const [patientId, setPatientId] = useState("");
  const [rxList, setRxList] = useState<Prescription[]>([]);
  const [rxId, setRxId] = useState("");
  const [code, setCode] = useState("");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Product[]>([]);
  const [lines, setLines] = useState<Line[]>([]);
  const [discount, setDiscount] = useState("0");
  const [pays, setPays] = useState<Pay[]>([{ method: "cash", amount: "" }]);
  const [error, setError] = useState<string | null>(null);
  const [sale, setSale] = useState<Sale | null>(null);

  useEffect(() => {
    api.get<Branch[]>("/branches").then((list) => {
      const active = list.filter((b) => b.status === "active");
      setBranches(active);
      setBranchId((prev) => prev || defaultBranchId(me, active));
    }).catch(() => setBranches([]));
    api.get<PageOf<Prescription>>("/prescriptions?rx_status=signed&limit=50")
      .then((p) => setRxList(p.items)).catch(() => setRxList([]));
  }, [me]);

  const addFromLookup = useCallback((found: Lookup, matched: string | null) => {
    const p = found.product;
    const batches = found.batches.filter((b) => b.branch_id === branchId);
    setLines((prev) => {
      if (prev.some((l) => l.drugId === p.drug_id)) return prev;
      return [...prev, {
        drugId: p.drug_id, name: p.generic_name, schedule: p.schedule, quantity: 1,
        batch: batches.find((b) => b.batch_id === matched) ?? null, batches,
      }];
    });
  }, [branchId]);

  async function scan() {
    setError(null);
    if (!code.trim()) return;
    try {
      const found = await api.get<Lookup>(
        `/pharmacy/lookup?code=${encodeURIComponent(code.trim())}&branch_id=${branchId}`);
      addFromLookup(found, found.matched_batch_id);
      setCode("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }

  async function search(q: string) {
    setQuery(q);
    if (q.trim().length < 2) return setResults([]);
    try {
      setResults(await api.get<Product[]>(
        `/pharmacy/products?q=${encodeURIComponent(q.trim())}&branch_id=${branchId}&limit=8`));
    } catch {
      setResults([]);
    }
  }

  async function addProduct(p: Product) {
    setQuery("");
    setResults([]);
    try {
      // a product's batches: look up by its first sellable batch, else add it unpriced
      const rows = await api.get<PageOf<{ batch_number: string }>>(
        `/pharmacy/stock/batches?drug_id=${p.drug_id}&branch_id=${branchId}&limit=1`);
      if (rows.items[0]) {
        const found = await api.get<Lookup>(`/pharmacy/lookup?code=${encodeURIComponent(
          rows.items[0].batch_number)}&branch_id=${branchId}`);
        return addFromLookup({ ...found, product: p }, null);
      }
    } catch {
      /* fall through: added without batches, the server will refuse if out of stock */
    }
    addFromLookup({ product: p, matched_batch_id: null, batches: [] }, null);
  }

  const priced = lines.map((l) => {
    const price = l.batch ? l.batch.unit_price : (l.batches[0]?.unit_price ?? null);
    return { quantity: l.quantity, unitPrice: price };
  });
  const estimate = estimateTotal(priced, Number(discount) || 0);
  const needsRx = mode !== "rx" && lines.some((l) => NEEDS_RX.has(l.schedule));

  function setLine(i: number, patch: Partial<Line>) {
    setLines((prev) => prev.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  }

  async function submit() {
    setError(null);
    if (lines.length === 0) return setError(t("phEmptyCart"));
    const payments = pays.filter((p) => Number(p.amount) > 0)
      .map((p) => ({ method: p.method, amount: Number(p.amount) }));
    const body: Record<string, unknown> = {
      branch_id: branchId,
      items: lines.map((l) => ({
        drug_id: l.drugId, quantity: l.quantity, ...(l.batch ? { batch_id: l.batch.batch_id } : {}),
      })),
      discount: Number(discount) || 0,
      payments,
    };
    if (mode === "walkin") body.customer_name = customer.trim();
    if (mode === "patient") body.patient_id = patientId;
    if (mode === "rx") body.prescription_id = rxId;
    await run(async () => {
      try {
        const out = await key.run((k) => api.post<Sale>("/pharmacy/sales", body, k));
        setSale(out);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  function reset() {
    key.reset();
    setSale(null);
    setLines([]);
    setDiscount("0");
    setPays([{ method: "cash", amount: "" }]);
    setCustomer("");
    setPatientId("");
    setRxId("");
  }

  if (sale) {
    return (
      <main className="page">
        <PharmacyTabs active="/pharmacy/sale" />
        <section className="card" data-testid="sale-done">
          <h1 style={{ marginTop: 0 }}>
            {t("phBilled").replace("{number}", sale.invoice.invoice_number)}
          </h1>
          <p>
            {sale.patient_name} · {t("phTotal")} <strong>{rupees(sale.invoice.total)}</strong>
            {" · "}{t("phGst")} {rupees(sale.invoice.tax_total)} · {t("phPaid")}{" "}
            {rupees(sale.invoice.amount_paid)}
            {sale.balance_due > 0 && <> · {t("phBalance")} {rupees(sale.balance_due)}</>}
          </p>
          <div className="row" style={{ gap: "0.5rem" }}>
            <Link className="secondary" href={`/print/pharmacy/${sale.invoice.id}?paper=a4`}
              target="_blank">{t("phPrintA4")}</Link>
            <Link className="secondary" href={`/print/pharmacy/${sale.invoice.id}?paper=80mm`}
              target="_blank">{t("phPrint80")}</Link>
            <Link className="secondary" href={`/pharmacy/sales/${sale.invoice.id}`}>
              {t("phOpen")}
            </Link>
            <button type="button" onClick={reset} data-testid="sale-new">{t("phNewSale")}</button>
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className="page">
      <PharmacyTabs active="/pharmacy/sale" />
      <h1 style={{ marginTop: 0 }}>{t("phSaleTitle")}</h1>
      {error && <p className="error" role="alert" data-testid="sale-error">{error}</p>}
      <section className="card">
        <div className="row">
          <div className="field">
            <label htmlFor="sale-branch">{t("branch")}</label>
            <select id="sale-branch" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
              {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="sale-mode">{t("phCustomer")}</label>
            <select id="sale-mode" value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
              <option value="walkin">{t("phWalkIn")}</option>
              <option value="patient">{t("phPatient")}</option>
              <option value="rx">{t("phRx")}</option>
            </select>
          </div>
          {mode === "walkin" && (
            <div className="field grow">
              <label htmlFor="sale-customer">{t("phWalkInName")}</label>
              <input id="sale-customer" value={customer} maxLength={120}
                onChange={(e) => setCustomer(e.target.value)} />
            </div>
          )}
          {mode === "rx" && (
            <div className="field grow">
              <label htmlFor="sale-rx">{t("phRx")}</label>
              <select id="sale-rx" value={rxId} onChange={(e) => setRxId(e.target.value)}>
                <option value="">{t("phRxNone")}</option>
                {rxList.map((r) => (
                  <option key={r.id} value={r.id}>
                    {new Date(r.signed_at ?? r.created_at).toLocaleDateString()} · {r.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
        {mode === "patient" && (
          <PatientPicker id="sale-patient" value={patientId} onChange={(id) => setPatientId(id)} />
        )}
      </section>

      <section className="card" style={{ marginTop: "1rem" }}>
        <div className="row">
          <div className="field grow">
            <label htmlFor="sale-scan">{t("phScan")}</label>
            <input id="sale-scan" value={code} autoComplete="off"
              onChange={(e) => setCode(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void scan(); } }} />
          </div>
          <button type="button" className="secondary" style={{ alignSelf: "end" }}
            onClick={() => void scan()}>{t("phFind")}</button>
          <div className="field grow">
            <label htmlFor="sale-search">{t("phAddDrug")}</label>
            <input id="sale-search" value={query} placeholder={t("phSearch")}
              onChange={(e) => void search(e.target.value)} />
          </div>
        </div>
        {results.length > 0 && (
          <ul className="card" style={{ listStyle: "none", padding: "0.4rem" }} data-testid="sale-results">
            {results.map((p) => (
              <li key={p.drug_id}>
                <button type="button" className="secondary" onClick={() => void addProduct(p)}>
                  + {p.generic_name} · {t("phOnHand")} {p.on_hand}
                </button>
              </li>
            ))}
          </ul>
        )}
        {lines.length > 0 && (
          <div className="table-wrap">
            <table data-testid="sale-lines">
              <thead>
                <tr>
                  <th scope="col">{t("phDrug")}</th>
                  <th scope="col">{t("phBatch")}</th>
                  <th scope="col">{t("phQty")}</th>
                  <th scope="col">{t("phPrice")}</th>
                  <th scope="col">{t("phAmount")}</th>
                  <th scope="col" />
                </tr>
              </thead>
              <tbody>
                {lines.map((l, i) => {
                  const price = priced[i].unitPrice;
                  return (
                    <tr key={l.drugId}>
                      <td>
                        {l.name}
                        {NEEDS_RX.has(l.schedule) && (
                          <span className="badge" style={{ marginLeft: "0.4rem" }}>
                            {t("phNeedsRx").replace("{schedule}", l.schedule.toUpperCase())}
                          </span>
                        )}
                      </td>
                      <td>
                        <select aria-label={t("phBatch")} value={l.batch?.batch_id ?? ""}
                          onChange={(e) => setLine(i, {
                            batch: l.batches.find((b) => b.batch_id === e.target.value) ?? null })}>
                          <option value="">{t("phFefo")}</option>
                          {l.batches.map((b) => (
                            <option key={b.batch_id} value={b.batch_id}>
                              {b.batch_number} · {t("phExpiry")} {b.expiry_date} · {b.quantity_on_hand}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <input aria-label={t("phQty")} type="number" min={1} style={{ width: "5rem" }}
                          value={l.quantity}
                          onChange={(e) => setLine(i, { quantity: Math.max(1, Number(e.target.value) || 1) })} />
                      </td>
                      <td>{price === null ? <span className="muted">{t("phNotPriced")}</span> : rupees(price)}</td>
                      <td>{price === null ? "—" : rupees(price * l.quantity)}</td>
                      <td>
                        <button type="button" className="secondary"
                          onClick={() => setLines((prev) => prev.filter((_, j) => j !== i))}>
                          {t("phRemove")}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {needsRx && <p className="notice">{t("phNeedsRx").replace("{schedule}", "H/H1/X")}</p>}
      </section>

      <section className="card" style={{ marginTop: "1rem" }}>
        <div className="row">
          <div className="field">
            <label htmlFor="sale-discount">{t("phDiscount")}</label>
            <input id="sale-discount" type="number" min={0} step="0.01" value={discount}
              onChange={(e) => setDiscount(e.target.value)} />
          </div>
          <p style={{ alignSelf: "end" }} data-testid="sale-estimate">
            {t("phEstimate")}: <strong>{estimate === null ? "—" : rupees(estimate)}</strong>
          </p>
        </div>
        <h3>{t("phPayments")}</h3>
        {pays.map((p, i) => (
          <div className="row" key={i}>
            <select aria-label={t("phPayments")} value={p.method}
              onChange={(e) => setPays((prev) => prev.map((x, j) => j === i
                ? { ...x, method: e.target.value as Pay["method"] } : x))}>
              {PAY_METHODS.map((m) => <option key={m} value={m}>{t(`phMethod_${m}`)}</option>)}
            </select>
            <input aria-label={t("phAmount")} type="number" min={0} step="0.01" value={p.amount}
              data-testid={`pay-amount-${i}`}
              placeholder={estimate !== null && i === 0 ? String(estimate) : ""}
              onChange={(e) => setPays((prev) => prev.map((x, j) => j === i
                ? { ...x, amount: e.target.value } : x))} />
          </div>
        ))}
        {pays.length < 3 && (
          <button type="button" className="secondary"
            onClick={() => setPays((prev) => [...prev, { method: "upi", amount: "" }])}>
            {t("phAddPayment")}
          </button>
        )}
        {mode === "walkin" && <p className="muted">{t("phWalkInFull")}</p>}
        <div style={{ marginTop: "0.75rem" }}>
          <button type="button" disabled={busy || lines.length === 0} onClick={() => void submit()}
            data-testid="sale-submit">
            {t("phBill")}
          </button>
        </div>
      </section>
    </main>
  );
}

export default function PharmacySalePage() {
  return (
    <AppShell active="pharmacy">
      <SaleBody />
    </AppShell>
  );
}
