"use client";

/**
 * Critical lab results (M9.3): stay listed until someone records who was told
 * and how. The acknowledgement is an immutable record.
 */
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { LabTabs } from "@/components/LabTabs";
import { ApiError, api } from "@/lib/api";
import type { CriticalRow } from "@/lib/labCommercial";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

function AckForm({ row, onDone }: { row: CriticalRow; onDone: () => void }) {
  const { t } = useLang();
  const [to, setTo] = useState(""); const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end", flexWrap: "wrap" }}>
      <div className="field"><label htmlFor={`to-${row.result_id}`}>{t("labCommunicatedTo")}</label>
        <input id={`to-${row.result_id}`} value={to} onChange={(e) => setTo(e.target.value)} /></div>
      <div className="field"><label htmlFor={`nt-${row.result_id}`}>{t("labNote")}</label>
        <input id={`nt-${row.result_id}`} value={note} onChange={(e) => setNote(e.target.value)} /></div>
      <button type="button" disabled={to.trim().length < 2} onClick={async () => {
        setErr(null);
        try { await api.post(`/lab/results/${row.result_id}/acknowledge`, { communicated_to: to, note }); onDone(); }
        catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); }
      }}>{t("labAcknowledge")}</button>
      {err && <span className="error" role="alert">{err}</span>}
    </div>
  );
}

function CriticalBody() {
  const { t } = useLang();
  const can = useCan();
  const canAck = can("lab.critical_ack");
  const [state, setState] = useState<"open" | "all">("open");
  const [rows, setRows] = useState<CriticalRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setRows(await api.get<CriticalRow[]>(`/lab/critical?state=${state}`)); setError(null); }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  }, [state]);
  useEffect(() => { void load(); }, [load]);

  return (
    <main className="page">
      <LabTabs active="/lab/critical" />
      <h1 style={{ marginTop: 0 }}>{t("labCriticalTitle")}</h1>
      <p className="notice">{t("labCriticalHelp")}</p>
      <div className="row" style={{ gap: "0.5rem" }}>
        {(["open", "all"] as const).map((s) => (
          <button key={s} type="button" className={state === s ? "" : "secondary"}
            aria-pressed={state === s} onClick={() => setState(s)}>
            {t(s === "open" ? "labOpen" : "labAll")}</button>))}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <section className="card" style={{ marginTop: "1rem" }} data-testid="lab-critical">
        {rows.length === 0 ? <p className="muted">{t("labNoCritical")}</p> : (
          <table>
            <thead><tr><th scope="col">{t("labPatient")}</th><th scope="col">{t("labTest")}</th>
              <th scope="col">{t("labValue")}</th><th scope="col">{t("labRange")}</th><th scope="col" /></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.result_id}>
                <td>{r.uhid} — {r.patient_name}<br /><span className="muted">{new Date(r.created_at).toLocaleString()}</span></td>
                <td>{r.test_code} — {r.test_name}</td>
                <td><strong className="error">{r.value_numeric ?? r.value_text} {r.unit}</strong></td>
                <td>{r.reference_range}</td>
                <td>{r.acknowledged_at
                  ? <span>{t("labAcknowledged")}: {r.communicated_to} ({new Date(r.acknowledged_at).toLocaleString()})</span>
                  : canAck ? <AckForm row={r} onDone={() => void load()} /> : null}
                  <div><Link href={`/print/lab/${r.order_id}`}>{t("labPrintReport")}</Link></div></td>
              </tr>))}</tbody>
          </table>)}
      </section>
    </main>
  );
}

export default function LabCriticalPage() {
  return <AppShell active="lab"><CriticalBody /></AppShell>;
}
