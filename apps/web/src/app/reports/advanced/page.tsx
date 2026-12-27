"use client";

/**
 * Doctor performance and profit (M9.8). Management summaries on a cash basis —
 * not an audited statement. Needs report.finance and the advanced-reports edition.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ApiError, api } from "@/lib/api";
import { useLang } from "@/lib/lang";
import { rupees } from "@/lib/pharmacyBilling";

type DocRow = { user_id: string | null; name: string; consultations: number; patients: number;
  prescriptions_signed: number; avg_wait_minutes: number | null; avg_consult_minutes: number | null; revenue: number };
type Perf = { rows: DocRow[]; note: string };
type Profit = { streams: { stream: string; collected: number; refunded: number; net: number }[];
  revenue_net: number; pharmacy_cost_of_goods: number; gross_profit: number; expenses: number;
  expense_by_category: { category: string; total: number }[]; net_profit: number; basis: string };

function Body() {
  const { t } = useLang();
  const [from, setFrom] = useState(new Date(Date.now() - 30 * 864e5).toISOString().slice(0, 10));
  const [to, setTo] = useState(new Date().toISOString().slice(0, 10));
  const [perf, setPerf] = useState<Perf | null>(null);
  const [profit, setProfit] = useState<Profit | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    setErr(null);
    try {
      const q = `?from=${from}&to=${to}`;
      const [p, f] = await Promise.all([api.get<Perf>(`/reports/doctor-performance${q}`), api.get<Profit>(`/reports/profit${q}`)]);
      setPerf(p); setProfit(f);
    } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); }
  }, [from, to]);
  useEffect(() => { void load(); }, [load]);
  const num = (n: number | null) => (n === null ? "—" : n.toFixed(1));
  return (
    <main className="page">
      <h1 style={{ marginTop: 0 }}>{t("raTitle")}</h1>
      <div className="row" style={{ gap: "0.5rem", alignItems: "flex-end" }}>
        <div className="field"><label htmlFor="ra-from">{t("raFrom")}</label>
          <input id="ra-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
        <div className="field"><label htmlFor="ra-to">{t("raTo")}</label>
          <input id="ra-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
        <button type="button" className="secondary" onClick={() => void load()}>{t("raRefresh")}</button>
      </div>
      {err && <p className="error" role="alert">{err}</p>}
      {profit && (
        <section className="card" style={{ marginTop: "1rem" }} data-testid="ra-profit" aria-labelledby="ra-p">
          <h2 id="ra-p" style={{ marginTop: 0 }}>{t("raProfit")}</h2>
          <table><thead><tr><th scope="col">{t("raStream")}</th><th scope="col">{t("raCollected")}</th>
            <th scope="col">{t("raRefunded")}</th><th scope="col">{t("raNet")}</th></tr></thead>
            <tbody>{profit.streams.map((s) => <tr key={s.stream}><td>{t(`raStream_${s.stream}`)}</td>
              <td>{rupees(s.collected)}</td><td>{rupees(s.refunded)}</td><td>{rupees(s.net)}</td></tr>)}
              <tr><th scope="row">{t("raRevenueNet")}</th><td /><td /><td><strong>{rupees(profit.revenue_net)}</strong></td></tr>
              <tr><th scope="row">− {t("raCogs")}</th><td /><td /><td>{rupees(profit.pharmacy_cost_of_goods)}</td></tr>
              <tr><th scope="row">{t("raGross")}</th><td /><td /><td><strong>{rupees(profit.gross_profit)}</strong></td></tr>
              <tr><th scope="row">− {t("raExpenses")}</th><td /><td /><td>{rupees(profit.expenses)}</td></tr>
              <tr><th scope="row">{t("raNetProfit")}</th><td /><td /><td data-testid="ra-net"><strong>{rupees(profit.net_profit)}</strong></td></tr>
            </tbody></table>
          <p className="muted"><strong>{t("raBasis")}:</strong> {profit.basis}</p>
        </section>)}
      {perf && (
        <section className="card" style={{ marginTop: "1rem" }} data-testid="ra-doctors" aria-labelledby="ra-d">
          <h2 id="ra-d" style={{ marginTop: 0 }}>{t("raDoctors")}</h2>
          <table><thead><tr><th scope="col">{t("raDoctor")}</th><th scope="col">{t("raConsults")}</th>
            <th scope="col">{t("raPatients")}</th><th scope="col">{t("raRx")}</th><th scope="col">{t("raWait")}</th>
            <th scope="col">{t("raConsultMin")}</th><th scope="col">{t("raRevenue")}</th></tr></thead>
            <tbody>{perf.rows.map((r) => <tr key={r.user_id ?? "none"}><td>{r.name}</td><td>{r.consultations}</td>
              <td>{r.patients}</td><td>{r.prescriptions_signed}</td><td>{num(r.avg_wait_minutes)}</td>
              <td>{num(r.avg_consult_minutes)}</td><td>{rupees(r.revenue)}</td></tr>)}</tbody></table>
          <p className="muted">{perf.note}</p>
        </section>)}
    </main>
  );
}

export default function AdvancedReportsPage() {
  return <AppShell active="reports"><Body /></AppShell>;
}
