"use client";

/** Lab analytics (M9.3): volume, turnaround, critical results and revenue. */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { LabTabs } from "@/components/LabTabs";
import { ApiError, api } from "@/lib/api";
import { rupees } from "@/lib/ipdBilling";
import type { LabAnalytics } from "@/lib/labCommercial";
import { useLang } from "@/lib/lang";

const today = () => new Date().toISOString().slice(0, 10);
const monthStart = () => `${today().slice(0, 8)}01`;

function ReportsBody() {
  const { t } = useLang();
  const [from, setFrom] = useState(monthStart());
  const [to, setTo] = useState(today());
  const [data, setData] = useState<LabAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async (f: string, tt: string) => {
    try { setData(await api.get<LabAnalytics>(`/lab/reports/analytics?from=${f}&to=${tt}`)); setError(null); }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  }, []);
  useEffect(() => { void load(monthStart(), today()); }, [load]);

  return (
    <main className="page">
      <LabTabs active="/lab/reports" />
      <h1 style={{ marginTop: 0 }}>{t("labReportsTitle")}</h1>
      <p className="notice">{t("labDraftReport")}</p>
      <div className="row" style={{ gap: "0.75rem", alignItems: "flex-end" }}>
        <div className="field"><label htmlFor="l-from">{t("labFrom")}</label>
          <input id="l-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
        <div className="field"><label htmlFor="l-to">{t("labTo")}</label>
          <input id="l-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
        <button type="button" onClick={() => void load(from, to)}>{t("labShow")}</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <div className="row" style={{ gap: "1rem", alignItems: "flex-start", flexWrap: "wrap", marginTop: "1rem" }}>
          <section className="card" style={{ flex: "1 1 22rem" }} data-testid="lab-analytics">
            <table><tbody>
              <tr><th scope="row">{t("labOrdersCount")}</th><td>{data.orders}</td></tr>
              <tr><th scope="row">{t("labReleased")}</th><td>{data.released_results}</td></tr>
              <tr><th scope="row">{t("labMedianTat")}</th><td>{data.median_tat_hours ?? "—"}</td></tr>
              <tr><th scope="row">{t("labCriticalCount")}</th><td>{data.critical_results}</td></tr>
              <tr><th scope="row">{t("labCriticalOpen")}</th><td>{data.critical_unacknowledged}</td></tr>
              <tr><th scope="row">{t("labInvoices")}</th><td>{data.lab_invoices}</td></tr>
              <tr><th scope="row">{t("labRevenue")}</th><td><strong>{rupees(data.lab_revenue)}</strong></td></tr>
            </tbody></table>
          </section>
          <section className="card" style={{ flex: "1 1 22rem" }}>
            <h3 style={{ marginTop: 0 }}>{t("labTopTests")}</h3>
            <table>
              <thead><tr><th scope="col">{t("labTest")}</th><th scope="col">{t("labCount")}</th></tr></thead>
              <tbody>{data.top_tests.map((r) => (
                <tr key={r.code}><td>{r.code} — {r.name}</td><td>{r.count}</td></tr>))}</tbody>
            </table>
          </section>
        </div>)}
    </main>
  );
}

export default function LabReportsPage() {
  return <AppShell active="lab"><ReportsBody /></AppShell>;
}
