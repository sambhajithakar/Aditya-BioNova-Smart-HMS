"use client";

/**
 * Emergency board (M9.4): register arrivals (identified or not), record triage with
 * vitals, treatment status, medico-legal case details, and the disposition. Staff
 * decide the triage level; the board only orders visits by what staff recorded.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PatientPicker } from "@/components/PatientPicker";
import { ApiError, api, type Admission, type Branch } from "@/lib/api";
import {
  ER_ARRIVAL, ER_CLOSED, VITAL_FIELDS, isClosed, minutesSince, triageColour, vitalsPayload,
  type ErVisit,
} from "@/lib/hospital";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

function msg(e: unknown): string {
  return e instanceof ApiError ? e.message : String(e);
}

function TriageBadge({ level }: { level: number | null }) {
  const { t } = useLang();
  return (
    <span className="badge" style={{ background: triageColour(level), color: "#fff" }}
      data-testid="triage-badge">
      {level ? t(`erLvl_${level}`) : t("erUntriaged")}
    </span>
  );
}

function RegisterForm({ branches, onDone }: { branches: Branch[]; onDone: (v: ErVisit) => void }) {
  const { t } = useLang();
  const [branchId, setBranchId] = useState("");
  const [patientId, setPatientId] = useState("");
  const [label, setLabel] = useState("");
  const [mode, setMode] = useState("walk_in");
  const [complaint, setComplaint] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (!branchId && branches[0]) setBranchId(branches[0].id); }, [branches, branchId]);
  const ok = branchId && complaint.trim().length >= 2 && (patientId || label.trim());
  return (
    <section className="card" aria-labelledby="er-reg">
      <h2 id="er-reg" style={{ marginTop: 0 }}>{t("erRegister")}</h2>
      <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
        <div className="field"><label htmlFor="er-branch">{t("erBranch")}</label>
          <select id="er-branch" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
            {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></div>
        <div className="field" style={{ minWidth: "16rem" }}><label htmlFor="er-patient">{t("erPatient")}</label>
          <PatientPicker id="er-patient" value={patientId} onChange={(id) => setPatientId(id)} /></div>
        <div className="field"><label htmlFor="er-label">{t("erUnidentified")}</label>
          <input id="er-label" value={label} disabled={!!patientId}
            onChange={(e) => setLabel(e.target.value)} /></div>
        <div className="field"><label htmlFor="er-mode">{t("erArrival")}</label>
          <select id="er-mode" value={mode} onChange={(e) => setMode(e.target.value)}>
            {ER_ARRIVAL.map((m) => <option key={m} value={m}>{t(`erArr_${m}`)}</option>)}</select></div>
        <div className="field" style={{ flex: 1, minWidth: "14rem" }}><label htmlFor="er-cc">{t("erComplaint")}</label>
          <input id="er-cc" value={complaint} onChange={(e) => setComplaint(e.target.value)} /></div>
        <button type="button" disabled={!ok || busy} onClick={async () => {
          setBusy(true); setErr(null);
          try {
            const v = await api.post<ErVisit>("/er/visits", {
              branch_id: branchId, patient_id: patientId || null,
              unidentified_label: patientId ? "" : label, arrival_mode: mode, chief_complaint: complaint,
            }, `er-${branchId}-${patientId || label}-${complaint}-${Date.now() >> 14}`);
            setPatientId(""); setLabel(""); setComplaint(""); onDone(v);
          } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
        }}>{t("erRegister")}</button>
      </div>
      {err && <p className="error" role="alert">{err}</p>}
    </section>
  );
}

function VisitDetail({ visitId, onChanged }: { visitId: string; onChanged: () => void }) {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("er.manage");
  const canBeds = can("bed.read");
  const [v, setV] = useState<ErVisit | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [level, setLevel] = useState("3");
  const [vit, setVit] = useState<Record<string, string>>({});
  const [triageNote, setTriageNote] = useState("");
  const [note, setNote] = useState("");
  const [mlc, setMlc] = useState({ mlc_number: "", police_station: "", details: "" });
  const [linkId, setLinkId] = useState("");
  const [disp, setDisp] = useState("discharged");
  const [dispNote, setDispNote] = useState("");
  const [admissions, setAdmissions] = useState<Admission[]>([]);
  const [admissionId, setAdmissionId] = useState("");

  const load = useCallback(async () => {
    try { setV(await api.get<ErVisit>(`/er/visits/${visitId}`)); setErr(null); } catch (e) { setErr(msg(e)); }
  }, [visitId]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (disp !== "admitted" || !v?.patient_id || !canBeds) return;
    void api.get<{ items: Admission[] }>("/ipd/admissions?status=admitted&limit=200")
      .then((r) => setAdmissions(r.items.filter((a) => a.patient_id === v.patient_id)))
      .catch(() => setAdmissions([]));
  }, [disp, v?.patient_id, canBeds]);

  async function act(path: string, body: unknown) {
    setErr(null);
    try { setV(await api.post<ErVisit>(`/er/visits/${visitId}/${path}`, body)); onChanged(); }
    catch (e) { setErr(msg(e)); }
  }

  if (!v) return err ? <p className="error" role="alert">{err}</p> : null;
  const closed = isClosed(v);
  return (
    <section className="card" data-testid="er-visit" aria-labelledby="er-visit-h">
      <h2 id="er-visit-h" style={{ marginTop: 0 }}>
        {v.er_number} — {v.patient_id ? `${v.patient_uhid} ${v.patient_name}` : v.unidentified_label}{" "}
        <TriageBadge level={v.triage_level} />{" "}
        {v.is_mlc && <span className="badge" style={{ background: "#5f3dc4", color: "#fff" }}>{t("erMlc")}</span>}
      </h2>
      <p>{t("erComplaint")}: {v.chief_complaint} · {t("erArrival")}: {t(`erArr_${v.arrival_mode}`)} ·{" "}
        {t("erStatus")}: <strong>{t(`erSt_${v.status}`)}</strong></p>
      {Object.keys(v.vitals).length > 0 && (
        <p className="muted">{VITAL_FIELDS.filter(([k]) => v.vitals[k] !== undefined)
          .map(([k, label]) => `${t(label)} ${v.vitals[k]}`).join(" · ")}</p>)}
      {v.is_mlc && <p className="notice">{t("erMlcNumber")}: {v.mlc_number || "—"} · {t("erPolice")}:{" "}
        {v.police_station || "—"} · {v.mlc_details}</p>}
      {closed && <p className="notice">{t("erClosed")} {v.disposition_note}</p>}
      {err && <p className="error" role="alert">{err}</p>}

      {canManage && !closed && (
        <>
          <fieldset><legend>{t("erTriageNow")}</legend>
            <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div className="field"><label htmlFor="tr-level">{t("erLevel")}</label>
                <select id="tr-level" value={level} onChange={(e) => setLevel(e.target.value)}>
                  {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{t(`erLvl_${n}`)}</option>)}</select></div>
              {VITAL_FIELDS.map(([k, label]) => (
                <div className="field" key={k} style={{ width: "6.5rem" }}><label htmlFor={`vit-${k}`}>{t(label)}</label>
                  <input id={`vit-${k}`} inputMode="decimal" value={vit[k] ?? ""}
                    onChange={(e) => setVit({ ...vit, [k]: e.target.value })} /></div>))}
              <div className="field"><label htmlFor="tr-note">{t("erNote")}</label>
                <input id="tr-note" value={triageNote} onChange={(e) => setTriageNote(e.target.value)} /></div>
              <button type="button" onClick={() => void act("triage", {
                level: Number(level), vitals: vitalsPayload(vit), note: triageNote })}>{t("erTriageNow")}</button>
            </div>
          </fieldset>
          <div className="row" style={{ gap: "0.4rem", marginTop: "0.5rem" }}>
            {(["in_treatment", "observation"] as const).map((s) => (
              <button key={s} type="button" className="secondary" disabled={v.status === s || v.triage_level === null}
                onClick={() => void act("status", { status: s })}>{t(`erSt_${s}`)}</button>))}
          </div>
          {!v.is_mlc && (
            <fieldset style={{ marginTop: "0.5rem" }}><legend>{t("erMarkMlc")}</legend>
              <p className="muted">{t("erMlcWarn")}</p>
              <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
                <div className="field"><label htmlFor="mlc-no">{t("erMlcNumber")}</label>
                  <input id="mlc-no" value={mlc.mlc_number} onChange={(e) => setMlc({ ...mlc, mlc_number: e.target.value })} /></div>
                <div className="field"><label htmlFor="mlc-ps">{t("erPolice")}</label>
                  <input id="mlc-ps" value={mlc.police_station} onChange={(e) => setMlc({ ...mlc, police_station: e.target.value })} /></div>
                <div className="field" style={{ flex: 1, minWidth: "16rem" }}><label htmlFor="mlc-d">{t("erMlcDetails")}</label>
                  <input id="mlc-d" value={mlc.details} onChange={(e) => setMlc({ ...mlc, details: e.target.value })} /></div>
                <button type="button" disabled={mlc.details.trim().length < 5}
                  onClick={() => void act("mlc", mlc)}>{t("erMarkMlc")}</button>
              </div>
            </fieldset>)}
          <fieldset style={{ marginTop: "0.5rem" }}><legend>{t("erDispose")}</legend>
            <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div className="field"><label htmlFor="disp">{t("erDispose")}</label>
                <select id="disp" value={disp} onChange={(e) => setDisp(e.target.value)}>
                  {ER_CLOSED.map((d) => <option key={d} value={d}>{t(`erSt_${d}`)}</option>)}</select></div>
              {disp === "admitted" && (
                <div className="field"><label htmlFor="disp-adm">{t("erAdmission")}</label>
                  <select id="disp-adm" value={admissionId} onChange={(e) => setAdmissionId(e.target.value)}>
                    <option value="">—</option>
                    {admissions.map((a) => <option key={a.id} value={a.id}>
                      {a.patient_uhid} · {new Date(a.admitted_at).toLocaleString()}</option>)}</select></div>)}
              <div className="field" style={{ flex: 1, minWidth: "16rem" }}><label htmlFor="disp-note">{t("erDisposeNote")}</label>
                <input id="disp-note" value={dispNote} onChange={(e) => setDispNote(e.target.value)} /></div>
              <button type="button" disabled={dispNote.trim().length < 3 || v.triage_level === null}
                onClick={() => void act("dispose", { disposition: disp, note: dispNote,
                  admission_id: disp === "admitted" ? admissionId || null : null })}>{t("erClose")}</button>
            </div>
          </fieldset>
        </>)}
      {canManage && !v.patient_id && (
        <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end", marginTop: "0.5rem" }}>
          <div className="field" style={{ minWidth: "16rem" }}><label htmlFor="er-link">{t("erLink")}</label>
            <PatientPicker id="er-link" value={linkId} onChange={(id) => setLinkId(id)} /></div>
          <button type="button" disabled={!linkId}
            onClick={() => void act("link-patient", { patient_id: linkId })}>{t("erLink")}</button>
        </div>)}
      {canManage && (
        <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end", marginTop: "0.5rem" }}>
          <div className="field" style={{ flex: 1 }}><label htmlFor="er-note">{t("erNote")}</label>
            <input id="er-note" value={note} onChange={(e) => setNote(e.target.value)} /></div>
          <button type="button" className="secondary" disabled={note.trim().length < 2}
            onClick={async () => { await act("notes", { text: note }); setNote(""); }}>{t("erAddNote")}</button>
        </div>)}
      <h3>{t("erTimeline")}</h3>
      <ol data-testid="er-timeline">{v.events.map((e) => (
        <li key={e.id}><span className="muted">{new Date(e.created_at).toLocaleString()}</span> — {e.text}</li>))}</ol>
    </section>
  );
}

function MlcRegister() {
  const { t } = useLang();
  const [from, setFrom] = useState(""); const [to, setTo] = useState("");
  const [rows, setRows] = useState<ErVisit[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  return (
    <section className="card" aria-labelledby="mlc-h" style={{ marginTop: "1rem" }}>
      <h2 id="mlc-h" style={{ marginTop: 0 }}>{t("erMlcRegister")}</h2>
      <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end" }}>
        <div className="field"><label htmlFor="mlc-from">{t("erFrom")}</label>
          <input id="mlc-from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
        <div className="field"><label htmlFor="mlc-to">{t("erTo")}</label>
          <input id="mlc-to" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
        <button type="button" className="secondary" onClick={async () => {
          const q = new URLSearchParams(); if (from) q.set("from", from); if (to) q.set("to", to);
          try { setRows(await api.get<ErVisit[]>(`/er/mlc-register?${q}`)); setErr(null); } catch (e) { setErr(msg(e)); }
        }}>{t("erMlcRegister")}</button>
      </div>
      {err && <p className="error" role="alert">{err}</p>}
      {rows && (rows.length === 0 ? <p className="muted">{t("erNoMlc")}</p> : (
        <table data-testid="mlc-register"><thead><tr><th scope="col">{t("erNumber")}</th><th scope="col">{t("erMlcNumber")}</th>
          <th scope="col">{t("erArrived")}</th><th scope="col">{t("erPatient")}</th><th scope="col">{t("erPolice")}</th>
          <th scope="col">{t("erStatus")}</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id}><td>{r.er_number}</td><td>{r.mlc_number || "—"}</td>
              <td>{new Date(r.arrived_at).toLocaleString()}</td>
              <td>{r.patient_id ? `${r.patient_uhid} ${r.patient_name}` : r.unidentified_label}</td>
              <td>{r.police_station || "—"}</td><td>{t(`erSt_${r.status}`)}</td></tr>))}</tbody></table>))}
    </section>
  );
}

function ErBody() {
  const { t } = useLang();
  const can = useCan();
  const canRegister = can("er.register");
  const [branches, setBranches] = useState<Branch[]>([]);
  const [board, setBoard] = useState<ErVisit[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setBoard(await api.get<ErVisit[]>("/er/board?include_closed_hours=12")); setError(null); }
    catch (e) { setError(msg(e)); }
  }, []);
  useEffect(() => { void load(); const id = setInterval(() => void load(), 30000); return () => clearInterval(id); }, [load]);
  useEffect(() => { if (canRegister) void api.get<Branch[]>("/branches").then(setBranches).catch(() => undefined); }, [canRegister]);

  return (
    <main className="page">
      <h1 style={{ marginTop: 0 }}>{t("erTitle")}</h1>
      <p className="notice">{t("erHelp")}</p>
      {canRegister && <RegisterForm branches={branches} onDone={(v) => { setSelected(v.id); void load(); }} />}
      {error && <p className="error" role="alert">{error}</p>}
      <section className="card" style={{ marginTop: "1rem" }} data-testid="er-board">
        {board.length === 0 ? <p className="muted">{t("erNoVisits")}</p> : (
          <table><thead><tr><th scope="col">{t("erLevel")}</th><th scope="col">{t("erNumber")}</th>
            <th scope="col">{t("erPatient")}</th><th scope="col">{t("erComplaint")}</th>
            <th scope="col">{t("erArrived")}</th><th scope="col">{t("erStatus")}</th><th scope="col" /></tr></thead>
            <tbody>{board.map((v) => (
              <tr key={v.id} style={isClosed(v) ? { opacity: 0.6 } : undefined}>
                <td><TriageBadge level={v.triage_level} /></td>
                <td>{v.er_number} {v.is_mlc && <span className="badge">{t("erMlc")}</span>}</td>
                <td>{v.patient_id ? `${v.patient_uhid} ${v.patient_name}` : v.unidentified_label}</td>
                <td>{v.chief_complaint}</td>
                <td>{new Date(v.arrived_at).toLocaleTimeString()} ({minutesSince(v.arrived_at)} min)</td>
                <td>{t(`erSt_${v.status}`)}</td>
                <td><button type="button" className="secondary" onClick={() => setSelected(v.id)}>{t("erOpen")}</button></td>
              </tr>))}</tbody></table>)}
      </section>
      {selected && <div style={{ marginTop: "1rem" }}><VisitDetail key={selected} visitId={selected} onChanged={() => void load()} /></div>}
      <MlcRegister />
    </main>
  );
}

export default function EmergencyPage() {
  return <AppShell active="emergency"><ErBody /></AppShell>;
}
