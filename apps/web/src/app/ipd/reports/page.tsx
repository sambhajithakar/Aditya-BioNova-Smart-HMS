"use client";

/**
 * IPD reports (M9.2): revenue from final bills in a date range (split by
 * charge category), advances, and what is outstanding (open stays against
 * their advance; settled bills with a balance due). A DRAFT for the
 * hospital's accountant, not a statutory return.
 */
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { IpdTabs } from "@/components/IpdTabs";
import { ApiError, api } from "@/lib/api";
import { rupees } from "@/lib/ipdBilling";
import { useLang } from "@/lib/lang";

type Revenue = {
  from: string; to: string; invoices: number; gross: number; discount: number; tax: number;
  billed: number; credited: number; net: number; collected: number; outstanding: number;
  by_category: { category: string; taxable: number; tax: number }[];
  advances_received: number; advances_refunded: number;
};
type Outstanding = {
  open_stays: { admission_id: string; patient_name: string; patient_uhid: string; status: string;
    running_total: number; advance: number; balance: number; unpriced_wards: string[] }[];
  settled_with_balance: { invoice_id: string; invoice_number: string; patient_name: string;
    patient_uhid: string; balance_due: number }[];
  open_balance: number; settled_balance: number;
};

const today = () => new Date().toISOString().slice(0, 10);
const monthStart = () => `${today().slice(0, 8)}01`;

function ReportsBody() {
  const { t } = useLang();
  const [from, setFrom] = useState(monthStart());
  const [to, setTo] = useState(today());
  const [rev, setRev] = useState<Revenue | null>(null);
  const [out, setOut] = useState<Outstanding | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [r, o] = await Promise.all([
        api.get<Revenue>(`/ipd/reports/revenue?from=${from}&to=${to}`),
        api.get<Outstanding>("/ipd/reports/outstanding"),
      ]);
      setRev(r); setOut(o);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [from, to]);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { void load(); }, []);

  return (
    <main className="page">
      <IpdTabs active="/ipd/reports" />
      <h1 style={{ marginTop: 0 }}>{t("ipdReportsTitle")}</h1>
      <p className="notice">{t("ipdDraftReport")}</p>
      <div className="row" style={{ gap: "0.75rem", alignItems: "flex-end" }}>
        <div className="field">
          <label htmlFor="r-from">{t("ipdFrom")}</label>
          <input id="r-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="r-to">{t("ipdTo")}</label>
          <input id="r-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </div>
        <button type="button" onClick={() => void load()}>{t("ipdShow")}</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}

      {rev && (
        <section className="card" style={{ marginTop: "1rem" }} data-testid="ipd-revenue">
          <table>
            <tbody>
              <tr><th scope="row">{t("ipdInvoices")}</th><td>{rev.invoices}</td></tr>
              <tr><th scope="row">{t("ipdSubtotal")}</th><td>{rupees(rev.gross)}</td></tr>
              <tr><th scope="row">{t("ipdDiscount")}</th><td>−{rupees(rev.discount)}</td></tr>
              <tr><th scope="row">{t("ipdTax")}</th><td>{rupees(rev.tax)}</td></tr>
              <tr><th scope="row">{t("ipdBilled")}</th><td><strong>{rupees(rev.billed)}</strong></td></tr>
              <tr><th scope="row">{t("ipdCredited")}</th><td>−{rupees(rev.credited)}</td></tr>
              <tr><th scope="row">{t("ipdNet")}</th><td>{rupees(rev.net)}</td></tr>
              <tr><th scope="row">{t("ipdCollected")}</th><td>{rupees(rev.collected)}</td></tr>
              <tr><th scope="row">{t("ipdOutstanding")}</th><td><strong>{rupees(rev.outstanding)}</strong></td></tr>
              <tr><th scope="row">{t("ipdAdvancesReceived")}</th><td>{rupees(rev.advances_received)}</td></tr>
              <tr><th scope="row">{t("ipdAdvancesRefunded")}</th><td>{rupees(rev.advances_refunded)}</td></tr>
            </tbody>
          </table>
          {rev.by_category.length > 0 && (
            <table style={{ marginTop: "0.75rem" }}>
              <thead><tr><th scope="col">{t("ipdCategory")}</th><th scope="col">{t("ipdAmount")}</th>
                <th scope="col">{t("ipdTax")}</th></tr></thead>
              <tbody>
                {rev.by_category.map((c) => (
                  <tr key={c.category}><td>{t(`ipdCat_${c.category}`)}</td><td>{rupees(c.taxable)}</td>
                    <td>{rupees(c.tax)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {out && (
        <div className="row" style={{ gap: "1rem", alignItems: "flex-start", flexWrap: "wrap", marginTop: "1rem" }}>
          <section className="card" style={{ flex: "1 1 24rem" }} data-testid="ipd-open-stays">
            <h3 style={{ marginTop: 0 }}>{t("ipdOpenStays")}</h3>
            <table>
              <thead><tr><th scope="col">{t("ipdPatient")}</th><th scope="col">{t("ipdTotal")}</th>
                <th scope="col">{t("ipdAdvance")}</th><th scope="col">{t("ipdBalance")}</th></tr></thead>
              <tbody>
                {out.open_stays.map((r) => (
                  <tr key={r.admission_id}>
                    <td><Link href={`/ipd/billing/${r.admission_id}`}>{r.patient_uhid} — {r.patient_name}</Link></td>
                    <td>{rupees(r.running_total)}{r.unpriced_wards.length ? " *" : ""}</td>
                    <td>{rupees(r.advance)}</td><td>{rupees(r.balance)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p><strong>{t("ipdBalance")}: {rupees(out.open_balance)}</strong></p>
          </section>
          <section className="card" style={{ flex: "1 1 24rem" }}>
            <h3 style={{ marginTop: 0 }}>{t("ipdSettledDue")}</h3>
            <table>
              <thead><tr><th scope="col">{t("ipdFinalBill")}</th><th scope="col">{t("ipdPatient")}</th>
                <th scope="col">{t("ipdBalanceDue")}</th></tr></thead>
              <tbody>
                {out.settled_with_balance.map((r) => (
                  <tr key={r.invoice_id}><td>{r.invoice_number}</td>
                    <td>{r.patient_uhid} — {r.patient_name}</td><td>{rupees(r.balance_due)}</td></tr>
                ))}
              </tbody>
            </table>
            <p><strong>{t("ipdBalanceDue")}: {rupees(out.settled_balance)}</strong></p>
          </section>
        </div>
      )}
    </main>
  );
}

export default function IpdReportsPage() {
  return (
    <AppShell active="ipd">
      <ReportsBody />
    </AppShell>
  );
}
