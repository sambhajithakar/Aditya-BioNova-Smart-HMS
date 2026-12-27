"use client";

/**
 * Waiting-room display (M9.8): large token numbers for a TV, refreshed every 10 s.
 * Opened from the queue page on a staff login (kiosk). Shows token, doctor and the
 * patient's initials only — never a full name.
 */
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ApiError, api } from "@/lib/api";
import { useLang } from "@/lib/lang";
import { onAuthFailure } from "@/lib/session";

type Row = { token_number: number; status: string; doctor_name: string; patient_initials: string };
type Display = { branch_name: string; service_date: string; now_serving: Row[]; waiting: Row[];
  waiting_count: number; generated_at: string };

function DisplayBody() {
  const { t } = useLang();
  const router = useRouter();
  const branch = useSearchParams().get("branch") ?? "";
  const [d, setD] = useState<Display | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => onAuthFailure(() => router.replace("/login")), [router]);
  useEffect(() => {
    if (!/^[0-9a-f-]{36}$/.test(branch)) { setErr("branch?"); return; }
    let live = true;
    const tick = async () => {
      try { const x = await api.get<Display>(`/opd/queue-display?branch_id=${branch}`); if (live) { setD(x); setErr(null); } }
      catch (e) { if (live) setErr(e instanceof ApiError ? e.message : String(e)); }
    };
    void tick();
    const id = window.setInterval(tick, 10_000);
    return () => { live = false; window.clearInterval(id); };
  }, [branch]);
  return (
    <main className="queue-display" data-testid="queue-display">
      <style>{CSS}</style>
      <header><h1>{d?.branch_name ?? ""}</h1>
        <span>{d ? new Date(d.generated_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) : ""}</span></header>
      {err && <p className="qd-err" role="alert">{err}</p>}
      {d && (<>
        <h2>{t("qdTitle")}</h2>
        {d.now_serving.length === 0 ? <p className="qd-wait">{t("qdNoneServing")}</p> : (
          <div className="qd-serving" aria-live="polite">{d.now_serving.map((r) => (
            <div key={r.token_number} className={`qd-card ${r.status}`}>
              <span className="qd-token">{r.token_number}</span>
              <span>{r.doctor_name}</span>
              <span className="qd-st">{r.status === "called" ? t("qdCalled") : t("qdInConsult")}</span>
            </div>))}</div>)}
        <h2>{t("qdWaiting")}</h2>
        <p className="qd-list">{d.waiting.map((r) => <span key={r.token_number}>{r.token_number}
          <small> {r.patient_initials}</small></span>)}
          {d.waiting_count > d.waiting.length && <span>+{d.waiting_count - d.waiting.length} {t("qdMore")}</span>}</p>
      </>)}
    </main>
  );
}

const CSS = `
  .queue-display { min-height: 100vh; background: #0b3a5d; color: #fff; padding: 2rem; font-size: 1.4rem; }
  .queue-display header { display: flex; justify-content: space-between; align-items: baseline; }
  .queue-display h1 { margin: 0; font-size: 2.4rem; }
  .queue-display h2 { font-size: 1.6rem; color: #9fd3ff; margin: 1.5rem 0 0.5rem; }
  .qd-serving { display: flex; gap: 1.2rem; flex-wrap: wrap; }
  .qd-card { background: #fff; color: #0b3a5d; border-radius: 12px; padding: 1rem 1.6rem; display: flex;
    flex-direction: column; min-width: 14rem; }
  .qd-card.called { outline: 6px solid #ffd166; }
  .qd-token { font-size: 5rem; font-weight: 700; line-height: 1; }
  .qd-st { font-weight: 600; }
  .qd-list { display: flex; gap: 1.2rem; flex-wrap: wrap; font-size: 2.2rem; font-weight: 600; }
  .qd-list small { font-size: 1rem; opacity: 0.8; }
  .qd-wait, .qd-err { font-size: 1.8rem; }
`;

export default function QueueDisplayPage() {
  return <Suspense fallback={null}><DisplayBody /></Suspense>;
}
