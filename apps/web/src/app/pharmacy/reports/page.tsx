"use client";

/**
 * Pharmacy reports (M9.1): sales (net of returns), GST by rate, HSN summary,
 * profit by medicine at batch cost, purchases by supplier, stock alerts, and
 * the DRAFT Schedule H1 register (needs a qualified reviewer before use).
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PharmacyTabs } from "@/components/PharmacyTabs";
import { ApiError, api } from "@/lib/api";
import { useLang } from "@/lib/lang";
import { rupees } from "@/lib/pharmacyBilling";

type SalesReport = {
  from_date: string;
  to_date: string;
  days: { date: string; bills: number; gross: number; returns: number; net: number; tax: number }[];
  payment_methods: { method: string; amount: number }[];
  refunds: number;
  gst: { rate: number; taxable: number; tax: number; cgst: number; sgst: number }[];
  totals: { bills: number; gross: number; returns: number; net: number };
};
type HsnRow = { hsn_code: string; rate: number; quantity: number; taxable: number; tax: number;
  cgst: number; sgst: number };
type Profit = { lines: { drug_id: string; generic_name: string; units: number; revenue: number;
  cost: number; margin: number; margin_pct: number }[]; revenue: number; cost: number; margin: number };
type Purchases = { suppliers: { supplier: string; receipts: number; taxable: number; tax: number;
  total: number }[]; total: number };
type Alerts = {
  expiring: { batch_id: string; generic_name: string; batch_number: string; expiry_date: string;
    days_left: number; quantity_on_hand: number; value_at_cost: number }[];
  low_stock: { drug_id: string; generic_name: string; on_hand: number; reorder_level: number }[];
};
type Register = { entries: { date: string | null; invoice_number: string; patient: string; uhid: string;
  prescriber: string; drug: string; batch_number: string; quantity: number }[] };

const today = () => new Date().toISOString().slice(0, 10);
const monthStart = () => `${today().slice(0, 8)}01`;

function ReportsBody() {
  const { t } = useLang();
  const [from, setFrom] = useState(monthStart());
  const [to, setTo] = useState(today());
  const [sales, setSales] = useState<SalesReport | null>(null);
  const [hsn, setHsn] = useState<HsnRow[]>([]);
  const [profit, setProfit] = useState<Profit | null>(null);
  const [purchases, setPurchases] = useState<Purchases | null>(null);
  const [alerts, setAlerts] = useState<Alerts | null>(null);
  const [register, setRegister] = useState<Register | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    const q = `from_date=${from}&to_date=${to}`;
    try {
      const [s, h, p, pu, a, r] = await Promise.all([
        api.get<SalesReport>(`/pharmacy/reports/sales?${q}`),
        api.get<HsnRow[]>(`/pharmacy/reports/hsn?${q}`),
        api.get<Profit>(`/pharmacy/reports/profit?${q}`),
        api.get<Purchases>(`/pharmacy/reports/purchases?${q}`),
        api.get<Alerts>("/pharmacy/reports/stock-alerts?days=90"),
        api.get<Register>(`/pharmacy/reports/schedule-register?${q}&schedule=h1`),
      ]);
      setSales(s); setHsn(h); setProfit(p); setPurchases(pu); setAlerts(a); setRegister(r);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [from, to]);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { void load(); }, []);

  return (
    <main className="page">
      <PharmacyTabs active="/pharmacy/reports" />
      <h1 style={{ marginTop: 0 }}>{t("phReportsTitle")}</h1>
      <div className="row">
        <div className="field">
          <label htmlFor="rep-from">{t("phFrom")}</label>
          <input id="rep-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="rep-to">{t("phTo")}</label>
          <input id="rep-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </div>
        <button type="button" style={{ alignSelf: "end" }} onClick={() => void load()}>{t("phRun")}</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}

      {sales && (
        <section className="card" data-testid="report-sales">
          <p>
            {t("phBills")} <strong>{sales.totals.bills}</strong> · {t("phGross")}{" "}
            <strong>{rupees(sales.totals.gross)}</strong> · {t("phReturned")} {rupees(sales.totals.returns)}
            {" · "}{t("phNet")} <strong>{rupees(sales.totals.net)}</strong> · {t("phRefunds")}{" "}
            {rupees(sales.refunds)}
          </p>
          <h3>{t("phByMethod")}</h3>
          <p>{sales.payment_methods.map((m) => `${t(`phMethod_${m.method}`)} ${rupees(m.amount)}`).join(" · ") || "—"}</p>
          <h3>{t("phGstSummary")}</h3>
          <table>
            <thead><tr><th scope="col">{t("phGstRate")}</th><th scope="col">{t("phTaxable")}</th>
              <th scope="col">{t("phCgst")}</th><th scope="col">{t("phSgst")}</th><th scope="col">{t("phGst")}</th></tr></thead>
            <tbody>
              {sales.gst.map((g) => (
                <tr key={g.rate}><td>{g.rate}%</td><td>{rupees(g.taxable)}</td><td>{rupees(g.cgst)}</td>
                  <td>{rupees(g.sgst)}</td><td>{rupees(g.tax)}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="card" style={{ marginTop: "1rem" }}>
        <h2 style={{ marginTop: 0 }}>{t("phHsnSummary")}</h2>
        {hsn.length === 0 ? <p className="muted">{t("phNone")}</p> : (
          <table data-testid="report-hsn">
            <thead><tr><th scope="col">{t("phHsn")}</th><th scope="col">{t("phGstRate")}</th>
              <th scope="col">{t("phUnits")}</th><th scope="col">{t("phTaxable")}</th><th scope="col">{t("phGst")}</th></tr></thead>
            <tbody>
              {hsn.map((h) => (
                <tr key={`${h.hsn_code}-${h.rate}`}><td>{h.hsn_code}</td><td>{h.rate}%</td><td>{h.quantity}</td>
                  <td>{rupees(h.taxable)}</td><td>{rupees(h.tax)}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {profit && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2 style={{ marginTop: 0 }}>{t("phProfit")}</h2>
          <p>{t("phRevenue")} {rupees(profit.revenue)} · {t("phCost")} {rupees(profit.cost)} ·{" "}
            {t("phMargin")} <strong>{rupees(profit.margin)}</strong></p>
          {profit.lines.length > 0 && (
            <table data-testid="report-profit">
              <thead><tr><th scope="col">{t("phDrug")}</th><th scope="col">{t("phUnits")}</th>
                <th scope="col">{t("phRevenue")}</th><th scope="col">{t("phCost")}</th><th scope="col">{t("phMargin")}</th></tr></thead>
              <tbody>
                {profit.lines.map((l) => (
                  <tr key={l.drug_id}><td>{l.generic_name}</td><td>{l.units}</td><td>{rupees(l.revenue)}</td>
                    <td>{rupees(l.cost)}</td><td>{rupees(l.margin)} ({l.margin_pct}%)</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {purchases && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2 style={{ marginTop: 0 }}>{t("phPurchases")}</h2>
          {purchases.suppliers.length === 0 ? <p className="muted">{t("phNone")}</p> : (
            <table>
              <thead><tr><th scope="col">{t("phSupplierName")}</th><th scope="col">{t("phGRNs")}</th>
                <th scope="col">{t("phTaxable")}</th><th scope="col">{t("phGst")}</th><th scope="col">{t("phTotal")}</th></tr></thead>
              <tbody>
                {purchases.suppliers.map((s) => (
                  <tr key={s.supplier}><td>{s.supplier}</td><td>{s.receipts}</td><td>{rupees(s.taxable)}</td>
                    <td>{rupees(s.tax)}</td><td>{rupees(s.total)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {alerts && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2 style={{ marginTop: 0 }}>{t("phAlerts")}</h2>
          <h3>{t("phExpiring")}</h3>
          {alerts.expiring.length === 0 ? <p className="muted">{t("phNone")}</p> : (
            <ul data-testid="report-expiring">
              {alerts.expiring.map((a) => (
                <li key={a.batch_id}>{a.generic_name} · {a.batch_number} · {a.expiry_date} ·{" "}
                  {t("phDaysLeft")} {a.days_left} · {t("phOnHand")} {a.quantity_on_hand} · {rupees(a.value_at_cost)}</li>
              ))}
            </ul>
          )}
          <h3>{t("phLowStock")}</h3>
          {alerts.low_stock.length === 0 ? <p className="muted">{t("phNone")}</p> : (
            <ul data-testid="report-low">
              {alerts.low_stock.map((a) => (
                <li key={a.drug_id}>{a.generic_name} · {t("phOnHand")} {a.on_hand} · {t("phReorder")} {a.reorder_level}</li>
              ))}
            </ul>
          )}
        </section>
      )}

      {register && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2 style={{ marginTop: 0 }}>{t("phRegister")}</h2>
          <p className="notice">{t("phRegisterNotice")}</p>
          {register.entries.length === 0 ? <p className="muted">{t("phNone")}</p> : (
            <table data-testid="report-register">
              <thead><tr><th scope="col">{t("phDate")}</th><th scope="col">{t("phInvoice")}</th>
                <th scope="col">{t("phPatient")}</th><th scope="col">{t("phPrescriber")}</th>
                <th scope="col">{t("phDrug")}</th><th scope="col">{t("phBatch")}</th><th scope="col">{t("phQty")}</th></tr></thead>
              <tbody>
                {register.entries.map((e, i) => (
                  <tr key={i}><td>{e.date ? new Date(e.date).toLocaleDateString() : "—"}</td><td>{e.invoice_number}</td>
                    <td>{e.uhid} {e.patient}</td><td>{e.prescriber}</td><td>{e.drug}</td>
                    <td>{e.batch_number}</td><td>{e.quantity}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </main>
  );
}

export default function PharmacyReportsPage() {
  return (
    <AppShell active="pharmacy">
      <ReportsBody />
    </AppShell>
  );
}
