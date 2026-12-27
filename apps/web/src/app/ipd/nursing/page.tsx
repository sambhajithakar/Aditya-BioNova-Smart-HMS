"use client";

/**
 * Nursing chart (M9.5) for one admitted patient: the medication administration
 * record (orders written by a doctor, only stopped; every dose recorded
 * permanently), intake and output with the daily balance, and care plans.
 */
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { IpdTabs } from "@/components/IpdTabs";
import { ApiError, api, type Admission } from "@/lib/api";
import {
  IO_ROUTES, MAR_ROUTES, VITAL_FIELDS, signedMl, vitalsPayload, type CarePlan, type IcuObs, type IoDay,
  type MarOrder,
} from "@/lib/hospital";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

function msg(e: unknown): string {
  return e instanceof ApiError ? e.message : String(e);
}

function Mar({ admissionId }: { admissionId: string }) {
  const { t } = useLang();
  const can = useCan();
  const canPrescribe = can("mar.prescribe");
  const canGive = can("mar.administer");
  const [orders, setOrders] = useState<MarOrder[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [f, setF] = useState({ drug_name: "", dose: "", route: "oral", frequency: "", prn: false, instructions: "" });
  const [give, setGive] = useState<Record<string, { status: string; note: string }>>({});
  const [stop, setStop] = useState<Record<string, string>>({});
  const load = useCallback(async () => {
    try { setOrders(await api.get<MarOrder[]>(`/ipd/admissions/${admissionId}/mar`)); setErr(null); }
    catch (e) { setErr(msg(e)); }
  }, [admissionId]);
  useEffect(() => { void load(); }, [load]);
  async function run(fn: () => Promise<unknown>) {
    setErr(null);
    try { await fn(); await load(); } catch (e) { setErr(msg(e)); }
  }
  return (
    <section className="card" aria-labelledby="mar-h" data-testid="mar">
      <h2 id="mar-h" style={{ marginTop: 0 }}>{t("nuMar")}</h2>
      <p className="muted">{t("nuMarHelp")}</p>
      {err && <p className="error" role="alert">{err}</p>}
      {orders.length === 0 ? <p className="muted">{t("nuNoOrders")}</p> : (
        <table><thead><tr><th scope="col">{t("nuDrug")}</th><th scope="col">{t("nuDose")}</th>
          <th scope="col">{t("nuRoute")}</th><th scope="col">{t("nuFrequency")}</th><th scope="col">{t("nuLast")}</th>
          <th scope="col" /></tr></thead>
          <tbody>{orders.map((o) => {
            const g = give[o.id] ?? { status: "given", note: "" };
            const last = o.administrations[0];
            return (
              <tr key={o.id} style={o.status === "stopped" ? { opacity: 0.6 } : undefined}>
                <td><strong>{o.drug_name}</strong>{o.prn && ` (${t("nuPrn")})`}<br /><span className="muted">{o.instructions}</span>
                  {o.status === "stopped" && <div>{t("nuStopped")}: {o.stop_reason}</div>}</td>
                <td>{o.dose}</td><td>{t(`rt_${o.route}`)}</td><td>{o.frequency}</td>
                <td>{last ? `${t(`nu${last.status[0].toUpperCase()}${last.status.slice(1)}`)} ${new Date(last.administered_at).toLocaleString()}` : "—"}
                  <div className="muted">{o.administrations.length} ×</div></td>
                <td>{o.status === "active" && canGive && (
                  <div className="row" style={{ gap: "0.3rem", flexWrap: "wrap", alignItems: "flex-end" }}>
                    <div className="field"><label htmlFor={`gs-${o.id}`}>{t("erStatus")}</label>
                      <select id={`gs-${o.id}`} value={g.status} onChange={(e) => setGive({ ...give, [o.id]: { ...g, status: e.target.value } })}>
                        {["given", "held", "refused", "missed"].map((s) => (
                          <option key={s} value={s}>{t(`nu${s[0].toUpperCase()}${s.slice(1)}`)}</option>))}</select></div>
                    <div className="field"><label htmlFor={`gn-${o.id}`}>{t("nuReason")}</label>
                      <input id={`gn-${o.id}`} value={g.note} onChange={(e) => setGive({ ...give, [o.id]: { ...g, note: e.target.value } })} /></div>
                    <button type="button" disabled={g.status !== "given" && g.note.trim().length < 3}
                      onClick={() => void run(async () => {
                        await api.post(`/ipd/mar/${o.id}/administer`, { status: g.status, note: g.note },
                          `mar-${o.id}-${o.administrations.length}`);
                        setGive({ ...give, [o.id]: { status: "given", note: "" } });
                      })}>{t("nuRecordDose")}</button>
                  </div>)}
                  {o.status === "active" && canPrescribe && (
                    <div className="row" style={{ gap: "0.3rem", alignItems: "flex-end", marginTop: "0.3rem" }}>
                      <div className="field"><label htmlFor={`st-${o.id}`}>{t("nuStopReason")}</label>
                        <input id={`st-${o.id}`} value={stop[o.id] ?? ""} onChange={(e) => setStop({ ...stop, [o.id]: e.target.value })} /></div>
                      <button type="button" className="secondary" disabled={(stop[o.id] ?? "").trim().length < 3}
                        onClick={() => void run(() => api.post(`/ipd/mar/${o.id}/stop`, { reason: stop[o.id] }))}>{t("nuStop")}</button>
                    </div>)}</td>
              </tr>);
          })}</tbody></table>)}
      {canPrescribe && (
        <fieldset style={{ marginTop: "0.5rem" }}><legend>{t("nuPrescribe")}</legend>
          <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field"><label htmlFor="mo-drug">{t("nuDrug")}</label>
              <input id="mo-drug" value={f.drug_name} onChange={(e) => setF({ ...f, drug_name: e.target.value })} /></div>
            <div className="field"><label htmlFor="mo-dose">{t("nuDose")}</label>
              <input id="mo-dose" value={f.dose} onChange={(e) => setF({ ...f, dose: e.target.value })} /></div>
            <div className="field"><label htmlFor="mo-route">{t("nuRoute")}</label>
              <select id="mo-route" value={f.route} onChange={(e) => setF({ ...f, route: e.target.value })}>
                {MAR_ROUTES.map((r) => <option key={r} value={r}>{t(`rt_${r}`)}</option>)}</select></div>
            <div className="field"><label htmlFor="mo-freq">{t("nuFrequency")}</label>
              <input id="mo-freq" value={f.frequency} onChange={(e) => setF({ ...f, frequency: e.target.value })} /></div>
            <label><input type="checkbox" checked={f.prn} onChange={(e) => setF({ ...f, prn: e.target.checked })} /> {t("nuPrn")}</label>
            <div className="field" style={{ flex: 1 }}><label htmlFor="mo-ins">{t("nuInstructions")}</label>
              <input id="mo-ins" value={f.instructions} onChange={(e) => setF({ ...f, instructions: e.target.value })} /></div>
            <button type="button" disabled={f.drug_name.trim().length < 2 || !f.dose.trim() || !f.frequency.trim()}
              onClick={() => void run(async () => {
                await api.post(`/ipd/admissions/${admissionId}/mar`, f);
                setF({ drug_name: "", dose: "", route: "oral", frequency: "", prn: false, instructions: "" });
              })}>{t("nuPrescribe")}</button>
          </div>
        </fieldset>)}
    </section>
  );
}

function IntakeOutput({ admissionId }: { admissionId: string }) {
  const { t } = useLang();
  const can = useCan();
  const canWrite = can("nursing.write");
  const [days, setDays] = useState<IoDay[]>([]);
  const [kind, setKind] = useState<"intake" | "output">("intake");
  const [route, setRoute] = useState("oral");
  const [ml, setMl] = useState("");
  const [note, setNote] = useState("");
  const [voidReason, setVoidReason] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setDays(await api.get<IoDay[]>(`/ipd/admissions/${admissionId}/io`)); setErr(null); } catch (e) { setErr(msg(e)); }
  }, [admissionId]);
  useEffect(() => { void load(); }, [load]);
  return (
    <section className="card" aria-labelledby="io-h" data-testid="io" style={{ marginTop: "1rem" }}>
      <h2 id="io-h" style={{ marginTop: 0 }}>{t("nuIo")}</h2>
      {err && <p className="error" role="alert">{err}</p>}
      {canWrite && (
        <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
          <div className="field"><label htmlFor="io-kind">{t("nuKind")}</label>
            <select id="io-kind" value={kind} onChange={(e) => {
              const k = e.target.value as "intake" | "output"; setKind(k); setRoute(IO_ROUTES[k][0]);
            }}><option value="intake">{t("nuIntake")}</option><option value="output">{t("nuOutput")}</option></select></div>
          <div className="field"><label htmlFor="io-route">{t("nuRoute")}</label>
            <select id="io-route" value={route} onChange={(e) => setRoute(e.target.value)}>
              {IO_ROUTES[kind].map((r) => <option key={r} value={r}>{t(`rt_${r}`)}</option>)}</select></div>
          <div className="field" style={{ width: "8rem" }}><label htmlFor="io-ml">{t("nuVolume")}</label>
            <input id="io-ml" inputMode="numeric" value={ml} onChange={(e) => setMl(e.target.value)} /></div>
          <div className="field"><label htmlFor="io-note">{t("erNote")}</label>
            <input id="io-note" value={note} onChange={(e) => setNote(e.target.value)} /></div>
          <button type="button" disabled={!(Number(ml) >= 1 && Number(ml) <= 10000)} onClick={async () => {
            setErr(null);
            try { await api.post(`/ipd/admissions/${admissionId}/io`, { kind, route, volume_ml: Number(ml), note });
              setMl(""); setNote(""); await load(); } catch (e) { setErr(msg(e)); }
          }}>{t("nuAddIo")}</button>
        </div>)}
      {days.length === 0 ? <p className="muted">{t("nuNoIo")}</p> : days.map((d) => (
        <div key={d.date} style={{ marginTop: "0.6rem" }}>
          <h3 style={{ margin: "0.3rem 0" }} data-testid="io-day">{d.date}: {t("nuIntake")} {d.intake_ml} ml · {t("nuOutput")}{" "}
            {d.output_ml} ml · {t("nuBalance")} <strong>{signedMl(d.balance_ml)}</strong></h3>
          <table><tbody>{d.entries.map((e) => (
            <tr key={e.id} style={e.status === "void" ? { textDecoration: "line-through", opacity: 0.6 } : undefined}>
              <td>{new Date(e.recorded_at).toLocaleTimeString()}</td><td>{t(e.kind === "intake" ? "nuIntake" : "nuOutput")}</td>
              <td>{t(`rt_${e.route}`)}</td><td>{e.volume_ml} ml</td><td>{e.note}{e.void_reason && ` (${e.void_reason})`}</td>
              <td>{canWrite && e.status === "active" && (
                <span className="row" style={{ gap: "0.3rem" }}>
                  <input aria-label={`${t("nuVoidReason")} ${e.volume_ml} ml`} value={voidReason[e.id] ?? ""}
                    onChange={(x) => setVoidReason({ ...voidReason, [e.id]: x.target.value })} />
                  <button type="button" className="secondary" disabled={(voidReason[e.id] ?? "").trim().length < 3}
                    onClick={async () => {
                      try { await api.post(`/ipd/io/${e.id}/void`, { reason: voidReason[e.id] }); await load(); }
                      catch (x) { setErr(msg(x)); }
                    }}>{t("nuVoid")}</button></span>)}</td></tr>))}</tbody></table>
        </div>))}
    </section>
  );
}

function CarePlans({ admissionId }: { admissionId: string }) {
  const { t } = useLang();
  const can = useCan();
  const canWrite = can("nursing.write");
  const [plans, setPlans] = useState<CarePlan[]>([]);
  const [f, setF] = useState({ problem: "", goal: "", interventions: "" });
  const [ev, setEv] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setPlans(await api.get<CarePlan[]>(`/ipd/admissions/${admissionId}/care-plans`)); setErr(null); }
    catch (e) { setErr(msg(e)); }
  }, [admissionId]);
  useEffect(() => { void load(); }, [load]);
  async function patch(id: string, body: unknown) {
    setErr(null);
    try { await api.patch(`/ipd/care-plans/${id}`, body); await load(); } catch (e) { setErr(msg(e)); }
  }
  return (
    <section className="card" aria-labelledby="cp-h" data-testid="care-plans" style={{ marginTop: "1rem" }}>
      <h2 id="cp-h" style={{ marginTop: 0 }}>{t("nuCarePlans")}</h2>
      {err && <p className="error" role="alert">{err}</p>}
      {plans.length === 0 ? <p className="muted">{t("nuNoPlans")}</p> : plans.map((p) => (
        <div key={p.id} className="card" style={{ marginBottom: "0.5rem", opacity: p.status === "resolved" ? 0.7 : 1 }}>
          <strong>{p.problem}</strong> {p.status === "resolved" && <span className="badge">{t("nuResolved")}</span>}
          <div>{t("nuGoal")}: {p.goal}</div><div>{t("nuInterventions")}: {p.interventions}</div>
          {p.evaluation && <div>{t("nuEvaluation")}: {p.evaluation}</div>}
          {canWrite && p.status === "active" && (
            <div className="row" style={{ gap: "0.3rem", alignItems: "flex-end", marginTop: "0.3rem" }}>
              <div className="field" style={{ flex: 1 }}><label htmlFor={`ev-${p.id}`}>{t("nuEvaluation")}</label>
                <input id={`ev-${p.id}`} value={ev[p.id] ?? p.evaluation} onChange={(e) => setEv({ ...ev, [p.id]: e.target.value })} /></div>
              <button type="button" className="secondary" onClick={() => void patch(p.id, { evaluation: ev[p.id] ?? p.evaluation })}>
                {t("nuSaveEval")}</button>
              <button type="button" onClick={() => void patch(p.id, { evaluation: ev[p.id] ?? p.evaluation, status: "resolved" })}>
                {t("nuResolve")}</button>
            </div>)}
        </div>))}
      {canWrite && (
        <fieldset><legend>{t("nuAddPlan")}</legend>
          <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            {(["problem", "goal", "interventions"] as const).map((k) => (
              <div className="field" key={k} style={{ flex: 1, minWidth: "12rem" }}>
                <label htmlFor={`cp-${k}`}>{t(`nu${k[0].toUpperCase()}${k.slice(1)}`)}</label>
                <input id={`cp-${k}`} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>))}
            <button type="button" disabled={Object.values(f).some((v) => v.trim().length < 3)} onClick={async () => {
              setErr(null);
              try { await api.post(`/ipd/admissions/${admissionId}/care-plans`, f);
                setF({ problem: "", goal: "", interventions: "" }); await load(); } catch (e) { setErr(msg(e)); }
            }}>{t("nuAddPlan")}</button>
          </div>
        </fieldset>)}
    </section>
  );
}

const ICU_EXTRA = [["map_mmhg", "icuMap"], ["cvp_cm_h2o", "icuCvp"], ["urine_ml_h", "icuUrine"]] as const;
const VENT = [["fio2_pct", "icuFio2"], ["peep_cm_h2o", "icuPeep"], ["tidal_volume_ml", "icuTv"], ["rate", "icuRate"]] as const;

function IcuSheet({ admissionId }: { admissionId: string }) {
  const { t } = useLang();
  const can = useCan();
  const canChart = can("icu.chart");
  const [rows, setRows] = useState<IcuObs[]>([]);
  const [vit, setVit] = useState<Record<string, string>>({});
  const [vent, setVent] = useState<Record<string, string>>({});
  const [inf, setInf] = useState({ drug: "", rate: "", unit: "" });
  const [note, setNote] = useState("");
  const [voidReason, setVoidReason] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setRows(await api.get<IcuObs[]>(`/ipd/admissions/${admissionId}/icu-observations`)); setErr(null); }
    catch (e) { setErr(msg(e)); }
  }, [admissionId]);
  useEffect(() => { void load(); }, [load]);
  const cols = [...VITAL_FIELDS, ...ICU_EXTRA];
  return (
    <section className="card" aria-labelledby="icu-h" data-testid="icu-sheet" style={{ marginTop: "1rem" }}>
      <h2 id="icu-h" style={{ marginTop: 0 }}>{t("icuTitle")}</h2>
      <p className="muted">{t("icuHelp")}</p>
      {err && <p className="error" role="alert">{err}</p>}
      {canChart && (
        <div className="row" style={{ gap: "0.3rem", flexWrap: "wrap", alignItems: "flex-end" }}>
          {cols.map(([k, label]) => (
            <div className="field" key={k} style={{ width: "6rem" }}><label htmlFor={`icu-${k}`}>{t(label)}</label>
              <input id={`icu-${k}`} inputMode="decimal" value={vit[k] ?? ""} onChange={(e) => setVit({ ...vit, [k]: e.target.value })} /></div>))}
          <div className="field" style={{ width: "7rem" }}><label htmlFor="icu-mode">{t("icuVentMode")}</label>
            <input id="icu-mode" value={vent.mode ?? ""} onChange={(e) => setVent({ ...vent, mode: e.target.value })} /></div>
          {VENT.map(([k, label]) => (
            <div className="field" key={k} style={{ width: "6rem" }}><label htmlFor={`icu-${k}`}>{t(label)}</label>
              <input id={`icu-${k}`} inputMode="numeric" value={vent[k] ?? ""} onChange={(e) => setVent({ ...vent, [k]: e.target.value })} /></div>))}
          <div className="field"><label htmlFor="icu-inf">{t("icuInfusion")}</label>
            <span className="row" style={{ gap: "0.2rem" }}>
              <input id="icu-inf" aria-label="drug" value={inf.drug} onChange={(e) => setInf({ ...inf, drug: e.target.value })} />
              <input aria-label="rate" style={{ width: "4rem" }} value={inf.rate} onChange={(e) => setInf({ ...inf, rate: e.target.value })} />
              <input aria-label="unit" style={{ width: "6rem" }} value={inf.unit} onChange={(e) => setInf({ ...inf, unit: e.target.value })} /></span></div>
          <div className="field"><label htmlFor="icu-note">{t("erNote")}</label>
            <input id="icu-note" value={note} onChange={(e) => setNote(e.target.value)} /></div>
          <button type="button" onClick={async () => {
            setErr(null);
            const vitals: Record<string, number> = { ...vitalsPayload(vit) };
            for (const [k] of ICU_EXTRA) if ((vit[k] ?? "").trim() !== "") vitals[k] = Number(vit[k]);
            const ventilator: Record<string, string | number> = {};
            if ((vent.mode ?? "").trim()) ventilator.mode = vent.mode.trim();
            for (const [k] of VENT) if ((vent[k] ?? "").trim() !== "") ventilator[k] = Number(vent[k]);
            const infusions = inf.drug.trim() ? [{ drug: inf.drug, rate: Number(inf.rate || 0), unit: inf.unit || "ml/h" }] : [];
            try {
              await api.post(`/ipd/admissions/${admissionId}/icu-observations`, { vitals, ventilator, infusions, note });
              setVit({}); setVent({}); setInf({ drug: "", rate: "", unit: "" }); setNote(""); await load();
            } catch (e) { setErr(msg(e)); }
          }}>{t("icuAdd")}</button>
        </div>)}
      {rows.length === 0 ? <p className="muted">{t("icuNone")}</p> : (
        <div style={{ overflowX: "auto" }}><table><thead><tr><th scope="col">{t("icuTime")}</th>
          {cols.map(([k, label]) => <th scope="col" key={k}>{t(label)}</th>)}
          <th scope="col">{t("icuVentMode")}</th><th scope="col">{t("icuFio2")}</th><th scope="col">{t("icuPeep")}</th>
          <th scope="col">{t("icuInfusion")}</th><th scope="col">{t("erNote")}</th><th scope="col" /></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} style={r.status === "void" ? { textDecoration: "line-through", opacity: 0.6 } : undefined}>
              <td>{new Date(r.observed_at).toLocaleString()}</td>
              {cols.map(([k]) => <td key={k}>{r.vitals[k] ?? ""}</td>)}
              <td>{r.ventilator.mode ?? ""}</td><td>{r.ventilator.fio2_pct ?? ""}</td><td>{r.ventilator.peep_cm_h2o ?? ""}</td>
              <td>{r.infusions.map((i) => `${i.drug} ${i.rate} ${i.unit}`).join("; ")}</td>
              <td>{r.note}{r.void_reason && ` (${r.void_reason})`}</td>
              <td>{canChart && r.status === "active" && (
                <span className="row" style={{ gap: "0.2rem" }}>
                  <input aria-label={`${t("nuVoidReason")} ${new Date(r.observed_at).toLocaleTimeString()}`}
                    value={voidReason[r.id] ?? ""} onChange={(e) => setVoidReason({ ...voidReason, [r.id]: e.target.value })} />
                  <button type="button" className="secondary" disabled={(voidReason[r.id] ?? "").trim().length < 3}
                    onClick={async () => {
                      try { await api.post(`/ipd/icu-observations/${r.id}/void`, { reason: voidReason[r.id] }); await load(); }
                      catch (e) { setErr(msg(e)); }
                    }}>{t("nuVoid")}</button></span>)}</td>
            </tr>))}</tbody></table></div>)}
    </section>
  );
}

function NursingBody() {
  const { t } = useLang();
  const params = useSearchParams();
  const [admissions, setAdmissions] = useState<Admission[]>([]);
  const [admissionId, setAdmissionId] = useState(params.get("admission") ?? "");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    void api.get<{ items: Admission[] }>("/ipd/admissions?status=admitted&limit=200")
      .then((r) => setAdmissions(r.items)).catch((e) => setError(msg(e)));
  }, []);
  return (
    <main className="page">
      <IpdTabs active="/ipd/nursing" />
      <h1 style={{ marginTop: 0 }}>{t("nuTitle")}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="field" style={{ maxWidth: "28rem" }}><label htmlFor="nu-adm">{t("nuChoose")}</label>
        <select id="nu-adm" value={admissionId} onChange={(e) => setAdmissionId(e.target.value)}>
          <option value="">—</option>
          {admissions.map((a) => <option key={a.id} value={a.id}>{a.patient_uhid} — {a.patient_full_name}</option>)}
        </select></div>
      {!admissionId ? <p className="muted">{t("nuNoAdmission")}</p> : (
        <div style={{ marginTop: "1rem" }} key={admissionId}>
          <Mar admissionId={admissionId} />
          <IntakeOutput admissionId={admissionId} />
          <CarePlans admissionId={admissionId} />
          <IcuSheet admissionId={admissionId} />
        </div>)}
    </main>
  );
}

export default function NursingPage() {
  return <AppShell active="ipd"><Suspense fallback={null}><NursingBody /></Suspense></AppShell>;
}
