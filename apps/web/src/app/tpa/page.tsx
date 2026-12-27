"use client";

/**
 * Insurance and TPA (M9.6): payers, patient policies, and a claim per admission moving
 * through pre-authorisation, queries, submission and settlement. Tracking only — no
 * insurer or TPA portal is connected; staff record what the payer decided.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PatientPicker } from "@/components/PatientPicker";
import { ApiError, api, type Admission } from "@/lib/api";
import {
  CLAIM_AMOUNT_STATUSES, CLAIM_NOTE_STATUSES, type Claim, type Payer, type Policy,
} from "@/lib/hospital";
import { rupees } from "@/lib/ipdBilling";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

const KINDS = ["insurer", "tpa", "government_scheme", "corporate"] as const;

function msg(e: unknown): string {
  return e instanceof ApiError ? e.message : String(e);
}
const money = (n: number | null) => (n === null ? "—" : rupees(n));

function ClaimDetail({ id, onChanged }: { id: string; onChanged: () => void }) {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("tpa.manage");
  const [c, setC] = useState<Claim | null>(null);
  const [to, setTo] = useState("");
  const [amount, setAmount] = useState("");
  const [ref, setRef] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { void api.get<Claim>(`/tpa/claims/${id}`).then((x) => { setC(x); setRef(x.payer_reference); })
    .catch((e) => setErr(msg(e))); }, [id]);
  useEffect(() => { if (c) setTo(c.next_statuses[0] ?? ""); }, [c]);
  if (!c) return err ? <p className="error" role="alert">{err}</p> : null;
  const needsAmount = CLAIM_AMOUNT_STATUSES.has(to) && !(to === "preauth_requested" && c.estimated_amount !== null);
  const needsNote = CLAIM_NOTE_STATUSES.has(to);
  return (
    <section className="card" data-testid="claim-detail" style={{ marginTop: "1rem" }} aria-labelledby="cl-h">
      <h2 id="cl-h" style={{ marginTop: 0 }}>{c.claim_number} — {c.patient_uhid} {c.patient_name} ·{" "}
        <span className="badge">{t(`cl_${c.status}`)}</span></h2>
      <p>{c.payer_name} · {t("tpaPolicyNo")} {c.policy_number}{c.payer_reference && ` · ${t("tpaPayerRef")} ${c.payer_reference}`}</p>
      <p>{t("tpaEstimate")}: {money(c.estimated_amount)} · {t("tpaApproved")}: {money(c.preauth_approved_amount)} ·{" "}
        {t("tpaClaimed")}: {money(c.claimed_amount)} · {t("tpaSettled")}: {money(c.settled_amount)} ·{" "}
        {t("tpaDeduction")}: {money(c.deduction_amount)}</p>
      <ol>{c.events.map((e, i) => (
        <li key={i}>{new Date(e.created_at).toLocaleString()} — {t(`cl_${e.from_status}`)} → {t(`cl_${e.to_status}`)}
          {e.amount !== null && ` · ${rupees(e.amount)}`}{e.note && ` · ${e.note}`}</li>))}</ol>
      {err && <p className="error" role="alert">{err}</p>}
      {canManage && c.next_statuses.length > 0 && (
        <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
          <div className="field"><label htmlFor="cl-to">{t("erStatus")}</label>
            <select id="cl-to" value={to} onChange={(e) => setTo(e.target.value)}>
              {c.next_statuses.map((s) => <option key={s} value={s}>{t(`cl_${s}`)}</option>)}</select></div>
          {CLAIM_AMOUNT_STATUSES.has(to) && <div className="field" style={{ width: "9rem" }}>
            <label htmlFor="cl-amt">{t("tpaAmount")}</label>
            <input id="cl-amt" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></div>}
          <div className="field"><label htmlFor="cl-ref">{t("tpaPayerRef")}</label>
            <input id="cl-ref" value={ref} onChange={(e) => setRef(e.target.value)} /></div>
          <div className="field" style={{ flex: 1, minWidth: "14rem" }}><label htmlFor="cl-note">{t("erNote")}</label>
            <input id="cl-note" value={note} onChange={(e) => setNote(e.target.value)} /></div>
          <button type="button" disabled={!to || (needsAmount && !(Number(amount) >= 0 && amount.trim()))
            || (needsNote && note.trim().length < 3)} onClick={async () => {
            setErr(null);
            try {
              setC(await api.post<Claim>(`/tpa/claims/${c.id}/transition`, { to_status: to,
                amount: amount.trim() ? Number(amount) : null, payer_reference: ref, note }));
              setAmount(""); setNote(""); onChanged();
            } catch (e) { setErr(msg(e)); }
          }}>{t("tpaMoveTo")}</button>
        </div>)}
    </section>
  );
}

function TpaBody() {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("tpa.manage");
  const canBeds = can("bed.read");
  const [payers, setPayers] = useState<Payer[]>([]);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [pf, setPf] = useState({ name: "", kind: "tpa", contact: "" });
  const [patientId, setPatientId] = useState("");
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [admissions, setAdmissions] = useState<Admission[]>([]);
  const [pol, setPol] = useState({ payer_id: "", policy_number: "", member_id: "", valid_to: "", sum_insured: "" });
  const [cl, setCl] = useState({ policy_id: "", admission_id: "", diagnosis: "", estimated_amount: "" });
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      const [p, c] = await Promise.all([api.get<Payer[]>("/tpa/payers"), api.get<Claim[]>("/tpa/claims")]);
      setPayers(p); setClaims(c); setErr(null);
    } catch (e) { setErr(msg(e)); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const loadPatient = useCallback(async () => {
    if (!patientId) { setPolicies([]); setAdmissions([]); return; }
    try {
      setPolicies(await api.get<Policy[]>(`/tpa/policies?patient_id=${patientId}`));
      if (canBeds) setAdmissions((await api.get<{ items: Admission[] }>("/ipd/admissions?limit=200")).items
        .filter((a) => a.patient_id === patientId));
    } catch (e) { setErr(msg(e)); }
  }, [patientId, canBeds]);
  useEffect(() => { void loadPatient(); }, [loadPatient]);
  async function run(fn: () => Promise<unknown>) {
    setErr(null);
    try { await fn(); } catch (e) { setErr(msg(e)); }
  }
  return (
    <main className="page">
      <h1 style={{ marginTop: 0 }}>{t("tpaTitle")}</h1>
      <p className="notice">{t("tpaHelp")}</p>
      {err && <p className="error" role="alert">{err}</p>}
      <section className="card" aria-labelledby="tpa-payers">
        <h2 id="tpa-payers" style={{ marginTop: 0 }}>{t("tpaPayers")}</h2>
        <p>{payers.map((p) => `${p.name} (${t(`tpaK_${p.kind}`)})`).join(" · ") || "—"}</p>
        {canManage && (
          <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field"><label htmlFor="py-name">{t("tpaPayerName")}</label>
              <input id="py-name" value={pf.name} onChange={(e) => setPf({ ...pf, name: e.target.value })} /></div>
            <div className="field"><label htmlFor="py-kind">{t("tpaPayerKind")}</label>
              <select id="py-kind" value={pf.kind} onChange={(e) => setPf({ ...pf, kind: e.target.value })}>
                {KINDS.map((k) => <option key={k} value={k}>{t(`tpaK_${k}`)}</option>)}</select></div>
            <div className="field"><label htmlFor="py-contact">{t("tpaContact")}</label>
              <input id="py-contact" value={pf.contact} onChange={(e) => setPf({ ...pf, contact: e.target.value })} /></div>
            <button type="button" disabled={pf.name.trim().length < 2} onClick={() => void run(async () => {
              await api.post("/tpa/payers", pf); setPf({ name: "", kind: "tpa", contact: "" }); await load();
            })}>{t("tpaAddPayer")}</button>
          </div>)}
      </section>
      <section className="card" style={{ marginTop: "1rem" }} aria-labelledby="tpa-pol">
        <h2 id="tpa-pol" style={{ marginTop: 0 }}>{t("tpaPolicies")}</h2>
        <div className="field" style={{ maxWidth: "26rem" }}><label htmlFor="tpa-patient">{t("erPatient")}</label>
          <PatientPicker id="tpa-patient" value={patientId} onChange={(id) => setPatientId(id)} /></div>
        {patientId && (<>
          <ul>{policies.map((p) => <li key={p.id}>{p.payer_name} · {p.policy_number}
            {p.valid_to && ` · ${t("tpaValidTo")} ${p.valid_to}`}{p.sum_insured !== null && ` · ${rupees(p.sum_insured)}`}</li>)}</ul>
          {canManage && (
            <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div className="field"><label htmlFor="pl-payer">{t("tpaPayers")}</label>
                <select id="pl-payer" value={pol.payer_id} onChange={(e) => setPol({ ...pol, payer_id: e.target.value })}>
                  <option value="">—</option>{payers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></div>
              <div className="field"><label htmlFor="pl-no">{t("tpaPolicyNo")}</label>
                <input id="pl-no" value={pol.policy_number} onChange={(e) => setPol({ ...pol, policy_number: e.target.value })} /></div>
              <div className="field"><label htmlFor="pl-mem">{t("tpaMemberId")}</label>
                <input id="pl-mem" value={pol.member_id} onChange={(e) => setPol({ ...pol, member_id: e.target.value })} /></div>
              <div className="field"><label htmlFor="pl-to">{t("tpaValidTo")}</label>
                <input id="pl-to" type="date" value={pol.valid_to} onChange={(e) => setPol({ ...pol, valid_to: e.target.value })} /></div>
              <div className="field" style={{ width: "9rem" }}><label htmlFor="pl-sum">{t("tpaSumInsured")}</label>
                <input id="pl-sum" inputMode="decimal" value={pol.sum_insured} onChange={(e) => setPol({ ...pol, sum_insured: e.target.value })} /></div>
              <button type="button" disabled={!pol.payer_id || pol.policy_number.trim().length < 2}
                onClick={() => void run(async () => {
                  await api.post("/tpa/policies", { patient_id: patientId, payer_id: pol.payer_id,
                    policy_number: pol.policy_number, member_id: pol.member_id, valid_to: pol.valid_to || null,
                    sum_insured: pol.sum_insured ? Number(pol.sum_insured) : null });
                  setPol({ payer_id: "", policy_number: "", member_id: "", valid_to: "", sum_insured: "" });
                  await loadPatient();
                })}>{t("tpaAddPolicy")}</button>
            </div>)}
          {canManage && policies.length > 0 && (
            <fieldset style={{ marginTop: "0.5rem" }}><legend>{t("tpaOpenClaim")}</legend>
              <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
                <div className="field"><label htmlFor="oc-pol">{t("tpaPolicyNo")}</label>
                  <select id="oc-pol" value={cl.policy_id} onChange={(e) => setCl({ ...cl, policy_id: e.target.value })}>
                    <option value="">—</option>{policies.map((p) => <option key={p.id} value={p.id}>{p.payer_name} · {p.policy_number}</option>)}</select></div>
                <div className="field"><label htmlFor="oc-adm">{t("docAdmission")}</label>
                  <select id="oc-adm" value={cl.admission_id} onChange={(e) => setCl({ ...cl, admission_id: e.target.value })}>
                    <option value="">—</option>{admissions.map((a) => <option key={a.id} value={a.id}>
                      {new Date(a.admitted_at).toLocaleDateString()} · {a.reason}</option>)}</select></div>
                <div className="field"><label htmlFor="oc-dx">{t("df_diagnosis")}</label>
                  <input id="oc-dx" value={cl.diagnosis} onChange={(e) => setCl({ ...cl, diagnosis: e.target.value })} /></div>
                <div className="field" style={{ width: "9rem" }}><label htmlFor="oc-est">{t("tpaEstimate")}</label>
                  <input id="oc-est" inputMode="decimal" value={cl.estimated_amount} onChange={(e) => setCl({ ...cl, estimated_amount: e.target.value })} /></div>
                <button type="button" disabled={!cl.policy_id || !cl.admission_id} onClick={() => void run(async () => {
                  const c = await api.post<Claim>("/tpa/claims", { ...cl,
                    estimated_amount: cl.estimated_amount ? Number(cl.estimated_amount) : null });
                  setSelected(c.id); await load();
                })}>{t("tpaOpenClaim")}</button>
              </div>
            </fieldset>)}
        </>)}
      </section>
      <section className="card" style={{ marginTop: "1rem" }} data-testid="claims">
        <h2 style={{ marginTop: 0 }}>{t("tpaClaims")}</h2>
        {claims.length === 0 ? <p className="muted">{t("tpaNoClaims")}</p> : (
          <table><thead><tr><th scope="col">{t("tpaClaimNo")}</th><th scope="col">{t("erPatient")}</th>
            <th scope="col">{t("tpaPayers")}</th><th scope="col">{t("erStatus")}</th><th scope="col">{t("tpaApproved")}</th>
            <th scope="col">{t("tpaSettled")}</th><th scope="col" /></tr></thead>
            <tbody>{claims.map((c) => (
              <tr key={c.id}><td>{c.claim_number}</td><td>{c.patient_uhid} {c.patient_name}</td><td>{c.payer_name}</td>
                <td>{t(`cl_${c.status}`)}</td><td>{money(c.preauth_approved_amount)}</td><td>{money(c.settled_amount)}</td>
                <td><button type="button" className="secondary" onClick={() => setSelected(c.id)}>{t("erOpen")}</button></td></tr>))}
            </tbody></table>)}
      </section>
      {selected && <ClaimDetail key={selected} id={selected} onChanged={() => void load()} />}
    </main>
  );
}

export default function TpaPage() {
  return <AppShell active="tpa"><TpaBody /></AppShell>;
}
