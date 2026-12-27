"use client";

/**
 * IPD billing desk (M9.2): stays in the hospital, discharged stays waiting
 * for settlement, settled stays; and the discounts waiting for approval
 * (visible to holders of ipd.discount_approve).
 */
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { IpdTabs } from "@/components/IpdTabs";
import { ApiError, api } from "@/lib/api";
import { useInFlight } from "@/lib/idempotency";
import { Discount, WorklistRow, rupees } from "@/lib/ipdBilling";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

const FILTERS = ["all", "admitted", "to_settle", "settled"] as const;
type PendingDiscount = Discount & { admission_id: string; patient_name: string; patient_uhid: string };

function BillingDesk() {
  const { t } = useLang();
  const canApprove = useCan()("ipd.discount_approve");
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("admitted");
  const [rows, setRows] = useState<WorklistRow[] | null>(null);
  const [pending, setPending] = useState<PendingDiscount[]>([]);
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useInFlight();

  const load = useCallback(async () => {
    setError(null);
    try {
      setRows(await api.get<WorklistRow[]>(`/ipd/billing/admissions?status=${filter}&limit=100`));
      if (canApprove) {
        setPending(await api.get<PendingDiscount[]>("/ipd/discounts/pending"));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [filter, canApprove]);

  useEffect(() => { void load(); }, [load]);

  async function decide(id: string, approve: boolean) {
    await run(async () => {
      try {
        await api.post(`/ipd/discounts/${id}/decide`, { approve, note: "" });
        await load();
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  return (
    <main className="page">
      <IpdTabs active="/ipd/billing" />
      <h1 style={{ marginTop: 0 }}>{t("ipdBillingTitle")}</h1>
      <div className="row" role="group" aria-label={t("ipdStatus")} style={{ gap: "0.5rem" }}>
        {FILTERS.map((f) => (
          <button key={f} type="button" className={f === filter ? "" : "secondary"}
            aria-pressed={f === filter} onClick={() => setFilter(f)}>
            {t(`ipdFilter_${f}`)}
          </button>
        ))}
      </div>
      {error && <p className="error" role="alert">{error}</p>}

      {pending.length > 0 && (
        <section className="card" style={{ marginTop: "1rem" }} data-testid="ipd-pending-discounts">
          <h3 style={{ marginTop: 0 }}>{t("ipdPendingDiscounts")}</h3>
          <table>
            <thead><tr><th scope="col">{t("ipdPatient")}</th><th scope="col">{t("ipdAmount")}</th>
              <th scope="col">{t("ipdReason")}</th><th scope="col" /></tr></thead>
            <tbody>
              {pending.map((d) => (
                <tr key={d.id}>
                  <td><Link href={`/ipd/billing/${d.admission_id}`}>{d.patient_uhid} — {d.patient_name}</Link></td>
                  <td>{rupees(d.amount)}</td>
                  <td>{d.reason}</td>
                  <td className="row" style={{ gap: "0.4rem" }}>
                    <button type="button" disabled={busy} onClick={() => decide(d.id, true)}>{t("ipdApprove")}</button>
                    <button type="button" className="secondary" disabled={busy}
                      onClick={() => decide(d.id, false)}>{t("ipdReject")}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="card" style={{ marginTop: "1rem" }}>
        {rows === null ? <p>…</p> : rows.length === 0 ? <p>{t("ipdNoStays")}</p> : (
          <table data-testid="ipd-worklist">
            <thead>
              <tr>
                <th scope="col">{t("ipdPatient")}</th>
                <th scope="col">{t("ipdWardBed")}</th>
                <th scope="col">{t("ipdAdmitted")}</th>
                <th scope="col">{t("ipdStatus")}</th>
                <th scope="col">{t("ipdFinalBill")}</th>
                <th scope="col" />
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.admission_id}>
                  <td>{r.patient_uhid} — {r.patient_name}</td>
                  <td>{r.ward} / {r.bed}</td>
                  <td>{new Date(r.admitted_at).toLocaleString("en-IN")}</td>
                  <td>{t(`ipdStatus_${r.status}`)}</td>
                  <td>
                    {r.invoice_number
                      ? `${r.invoice_number}${r.balance_due ? ` · ${t("ipdBalanceDue")} ${rupees(r.balance_due)}` : ""}`
                      : "—"}
                  </td>
                  <td><Link href={`/ipd/billing/${r.admission_id}`}>{t("ipdOpenBill")}</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}

export default function IpdBillingPage() {
  return (
    <AppShell active="ipd">
      <BillingDesk />
    </AppShell>
  );
}
