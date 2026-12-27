"use client";

/**
 * Operation theatre (M9.4): theatres, the day's schedule, booking without overlap,
 * the WHO surgical safety checklist (every item confirmed, in order, permanent),
 * and theatre notes. The checklist records what the team confirmed; it does not
 * replace the team's own verification.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PatientPicker } from "@/components/PatientPicker";
import { ApiError, api, type Branch } from "@/lib/api";
import {
  ANAESTHESIA, OT_CHECKLIST, OT_NOTE_TYPES, allConfirmed, localToIso, type OtBooking, type OtRoom,
} from "@/lib/hospital";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

function msg(e: unknown): string {
  return e instanceof ApiError ? e.message : String(e);
}

function today(): string {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function Rooms({ rooms, onDone }: { rooms: OtRoom[]; onDone: () => void }) {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("ot.manage");
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branchId, setBranchId] = useState("");
  const [code, setCode] = useState(""); const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (canManage) void api.get<Branch[]>("/branches").then((b) => { setBranches(b); if (b[0]) setBranchId(b[0].id); })
      .catch(() => undefined);
  }, [canManage]);
  return (
    <section className="card" aria-labelledby="ot-rooms">
      <h2 id="ot-rooms" style={{ marginTop: 0 }}>{t("otRooms")}</h2>
      <p>{rooms.map((r) => `${r.code} — ${r.name}`).join(" · ") || "—"}</p>
      {canManage && (
        <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end", flexWrap: "wrap" }}>
          <div className="field"><label htmlFor="room-branch">{t("erBranch")}</label>
            <select id="room-branch" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
              {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></div>
          <div className="field"><label htmlFor="room-code">{t("otCode")}</label>
            <input id="room-code" value={code} onChange={(e) => setCode(e.target.value)} /></div>
          <div className="field"><label htmlFor="room-name">{t("otName")}</label>
            <input id="room-name" value={name} onChange={(e) => setName(e.target.value)} /></div>
          <button type="button" disabled={!branchId || !code.trim() || !name.trim()} onClick={async () => {
            setErr(null);
            try { await api.post("/ot/rooms", { branch_id: branchId, code, name }); setCode(""); setName(""); onDone(); }
            catch (e) { setErr(msg(e)); }
          }}>{t("otAddRoom")}</button>
        </div>)}
      {err && <p className="error" role="alert">{err}</p>}
    </section>
  );
}

function BookForm({ rooms, day, onDone }: { rooms: OtRoom[]; day: string; onDone: (b: OtBooking) => void }) {
  const { t } = useLang();
  const [f, setF] = useState({ room_id: "", patient_id: "", procedure_name: "", surgeon_name: "",
    anaesthetist_name: "", anaesthesia_type: "general", start: `${day}T09:00`, end: `${day}T10:00` });
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (!f.room_id && rooms[0]) setF((x) => ({ ...x, room_id: rooms[0].id })); }, [rooms, f.room_id]);
  const ok = f.room_id && f.patient_id && f.procedure_name.trim().length >= 2 && f.surgeon_name.trim() && f.end > f.start;
  return (
    <section className="card" aria-labelledby="ot-book" style={{ marginTop: "1rem" }}>
      <h2 id="ot-book" style={{ marginTop: 0 }}>{t("otBook")}</h2>
      <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end", flexWrap: "wrap" }}>
        <div className="field"><label htmlFor="bk-room">{t("otRoom")}</label>
          <select id="bk-room" value={f.room_id} onChange={(e) => setF({ ...f, room_id: e.target.value })}>
            {rooms.filter((r) => r.is_active).map((r) => <option key={r.id} value={r.id}>{r.code}</option>)}</select></div>
        <div className="field" style={{ minWidth: "16rem" }}><label htmlFor="bk-patient">{t("erPatient")}</label>
          <PatientPicker id="bk-patient" value={f.patient_id} onChange={(id) => setF({ ...f, patient_id: id })} /></div>
        <div className="field"><label htmlFor="bk-proc">{t("otProcedure")}</label>
          <input id="bk-proc" value={f.procedure_name} onChange={(e) => setF({ ...f, procedure_name: e.target.value })} /></div>
        <div className="field"><label htmlFor="bk-surg">{t("otSurgeon")}</label>
          <input id="bk-surg" value={f.surgeon_name} onChange={(e) => setF({ ...f, surgeon_name: e.target.value })} /></div>
        <div className="field"><label htmlFor="bk-an">{t("otAnaesthetist")}</label>
          <input id="bk-an" value={f.anaesthetist_name} onChange={(e) => setF({ ...f, anaesthetist_name: e.target.value })} /></div>
        <div className="field"><label htmlFor="bk-type">{t("otAnaesthesia")}</label>
          <select id="bk-type" value={f.anaesthesia_type} onChange={(e) => setF({ ...f, anaesthesia_type: e.target.value })}>
            {ANAESTHESIA.map((a) => <option key={a} value={a}>{t(`otAn_${a}`)}</option>)}</select></div>
        <div className="field"><label htmlFor="bk-start">{t("otStart")}</label>
          <input id="bk-start" type="datetime-local" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></div>
        <div className="field"><label htmlFor="bk-end">{t("otEnd")}</label>
          <input id="bk-end" type="datetime-local" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></div>
        <button type="button" disabled={!ok} onClick={async () => {
          setErr(null);
          try {
            const b = await api.post<OtBooking>("/ot/bookings", {
              room_id: f.room_id, patient_id: f.patient_id, procedure_name: f.procedure_name,
              surgeon_name: f.surgeon_name, anaesthetist_name: f.anaesthetist_name,
              anaesthesia_type: f.anaesthesia_type, scheduled_start: localToIso(f.start),
              scheduled_end: localToIso(f.end) });
            onDone(b);
          } catch (e) { setErr(msg(e)); }
        }}>{t("otBookBtn")}</button>
      </div>
      {err && <p className="error" role="alert">{err}</p>}
    </section>
  );
}

function Checklist({ booking, onSaved }: { booking: OtBooking; onSaved: (b: OtBooking) => void }) {
  const { t } = useLang();
  const phase = booking.next_checklist;
  const [ticks, setTicks] = useState<Record<string, boolean>>({});
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setTicks({}); setNote(""); }, [phase]);
  if (!phase) return null;
  const blocked = phase === "sign_out" && booking.status !== "in_progress";
  return (
    <fieldset data-testid="ot-checklist"><legend>{t(`otPh_${phase}`)}</legend>
      <p className="muted">{t("otAllItems")}</p>
      {OT_CHECKLIST[phase].map((k) => (
        <div key={k}><label><input type="checkbox" checked={ticks[k] === true}
          onChange={(e) => setTicks({ ...ticks, [k]: e.target.checked })} /> {t(`ck_${k}`)}</label></div>))}
      <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end", marginTop: "0.4rem" }}>
        <div className="field" style={{ flex: 1 }}><label htmlFor="ck-note">{t("erNote")}</label>
          <input id="ck-note" value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <button type="button" disabled={blocked || !allConfirmed(phase, ticks)} onClick={async () => {
          setErr(null);
          try { onSaved(await api.post<OtBooking>(`/ot/bookings/${booking.id}/checklist`, { phase, items: ticks, note })); }
          catch (e) { setErr(msg(e)); }
        }}>{t("otRecordPhase")}</button>
      </div>
      {err && <p className="error" role="alert">{err}</p>}
    </fieldset>
  );
}

function BookingDetail({ id, onChanged }: { id: string; onChanged: () => void }) {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("ot.manage");
  const [b, setB] = useState<OtBooking | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [noteType, setNoteType] = useState("operative");
  const [noteText, setNoteText] = useState("");
  const [reason, setReason] = useState("");
  useEffect(() => { void api.get<OtBooking>(`/ot/bookings/${id}`).then(setB).catch((e) => setErr(msg(e))); }, [id]);
  async function act(path: string, body: unknown = {}) {
    setErr(null);
    try { setB(await api.post<OtBooking>(`/ot/bookings/${id}/${path}`, body)); onChanged(); } catch (e) { setErr(msg(e)); }
  }
  if (!b) return err ? <p className="error" role="alert">{err}</p> : null;
  const done = new Set(b.checklists.map((c) => c.phase));
  return (
    <section className="card" data-testid="ot-booking" aria-labelledby="ot-b-h" style={{ marginTop: "1rem" }}>
      <h2 id="ot-b-h" style={{ marginTop: 0 }}>{b.room_code} · {b.procedure_name} — {b.patient_uhid} {b.patient_name}</h2>
      <p>{new Date(b.scheduled_start).toLocaleString()} – {new Date(b.scheduled_end).toLocaleTimeString()} ·{" "}
        {t("otSurgeon")}: {b.surgeon_name} · {t("otAnaesthesia")}: {t(`otAn_${b.anaesthesia_type}`)} ·{" "}
        <strong>{t(`otSt_${b.status}`)}</strong></p>
      {b.cancel_reason && <p className="notice">{b.cancel_reason}</p>}
      <h3>{t("otChecklist")}</h3>
      <ul>{Object.keys(OT_CHECKLIST).map((p) => (
        <li key={p}>{done.has(p) ? "✓" : "○"} {t(`otPh_${p}`)}{done.has(p) && ` — ${t("otDone")} ${new Date(
          b.checklists.find((c) => c.phase === p)!.completed_at).toLocaleTimeString()}`}</li>))}</ul>
      {err && <p className="error" role="alert">{err}</p>}
      {canManage && b.status !== "cancelled" && b.status !== "completed" && <Checklist booking={b} onSaved={(x) => { setB(x); onChanged(); }} />}
      {canManage && (
        <div className="row" style={{ gap: "0.4rem", marginTop: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
          {b.status === "scheduled" && <button type="button" disabled={!done.has("sign_in") || !done.has("time_out")}
            onClick={() => void act("start")}>{t("otStartCase")}</button>}
          {b.status === "in_progress" && <button type="button" disabled={!done.has("sign_out")}
            onClick={() => void act("complete")}>{t("otCompleteCase")}</button>}
          {b.status === "scheduled" && (<>
            <div className="field"><label htmlFor="ot-cx">{t("otCancelReason")}</label>
              <input id="ot-cx" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
            <button type="button" className="secondary" disabled={reason.trim().length < 3}
              onClick={() => void act("cancel", { reason })}>{t("otCancel")}</button></>)}
        </div>)}
      <h3>{t("otNotes")}</h3>
      {b.op_notes.map((n) => (
        <div key={n.id} className="card" style={{ marginBottom: "0.4rem" }}>
          <strong>{t(`otNt_${n.note_type}`)}</strong> <span className="muted">{new Date(n.created_at).toLocaleString()}</span>
          <p style={{ whiteSpace: "pre-wrap", margin: 0 }}>{n.text}</p></div>))}
      {canManage && (b.status === "in_progress" || b.status === "completed") && (
        <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end", flexWrap: "wrap" }}>
          <div className="field"><label htmlFor="ot-nt">{t("otNoteType")}</label>
            <select id="ot-nt" value={noteType} onChange={(e) => setNoteType(e.target.value)}>
              {OT_NOTE_TYPES.map((n) => <option key={n} value={n}>{t(`otNt_${n}`)}</option>)}</select></div>
          <div className="field" style={{ flex: 1, minWidth: "18rem" }}><label htmlFor="ot-ntext">{t("erNote")}</label>
            <textarea id="ot-ntext" rows={3} value={noteText} onChange={(e) => setNoteText(e.target.value)} /></div>
          <button type="button" disabled={noteText.trim().length < 3} onClick={async () => {
            await act("notes", { note_type: noteType, text: noteText }); setNoteText("");
          }}>{t("otSaveNote")}</button>
        </div>)}
    </section>
  );
}

function OtBody() {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("ot.manage");
  const [rooms, setRooms] = useState<OtRoom[]>([]);
  const [day, setDay] = useState(today());
  const [cases, setCases] = useState<OtBooking[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const loadRooms = useCallback(async () => {
    try { setRooms(await api.get<OtRoom[]>("/ot/rooms")); } catch (e) { setError(msg(e)); }
  }, []);
  const loadCases = useCallback(async () => {
    try { setCases(await api.get<OtBooking[]>(`/ot/schedule?day=${day}`)); setError(null); } catch (e) { setError(msg(e)); }
  }, [day]);
  useEffect(() => { void loadRooms(); }, [loadRooms]);
  useEffect(() => { void loadCases(); }, [loadCases]);
  return (
    <main className="page">
      <h1 style={{ marginTop: 0 }}>{t("otTitle")}</h1>
      <p className="notice">{t("otHelp")}</p>
      <Rooms rooms={rooms} onDone={() => void loadRooms()} />
      {canManage && rooms.length > 0 && <BookForm rooms={rooms} day={day} onDone={(b) => { setSelected(b.id); void loadCases(); }} />}
      {error && <p className="error" role="alert">{error}</p>}
      <section className="card" style={{ marginTop: "1rem" }} data-testid="ot-schedule">
        <div className="row" style={{ gap: "0.4rem", alignItems: "flex-end" }}>
          <h2 style={{ margin: 0 }}>{t("otSchedule")}</h2>
          <div className="field"><label htmlFor="ot-day">{t("otDay")}</label>
            <input id="ot-day" type="date" value={day} onChange={(e) => setDay(e.target.value)} /></div>
        </div>
        {cases.length === 0 ? <p className="muted">{t("otNoCases")}</p> : (
          <table><thead><tr><th scope="col">{t("otStart")}</th><th scope="col">{t("otRoom")}</th>
            <th scope="col">{t("erPatient")}</th><th scope="col">{t("otProcedure")}</th><th scope="col">{t("otSurgeon")}</th>
            <th scope="col">{t("erStatus")}</th><th scope="col" /></tr></thead>
            <tbody>{cases.map((c) => (
              <tr key={c.id}><td>{new Date(c.scheduled_start).toLocaleTimeString()}–{new Date(c.scheduled_end).toLocaleTimeString()}</td>
                <td>{c.room_code}</td><td>{c.patient_uhid} {c.patient_name}</td><td>{c.procedure_name}</td>
                <td>{c.surgeon_name}</td>
                <td>{t(`otSt_${c.status}`)}{c.next_checklist && c.status !== "cancelled" ? ` · ${t(`otPh_${c.next_checklist}`)}` : ""}</td>
                <td><button type="button" className="secondary" onClick={() => setSelected(c.id)}>{t("erOpen")}</button></td></tr>))}</tbody></table>)}
      </section>
      {selected && <BookingDetail key={selected} id={selected} onChanged={() => void loadCases()} />}
    </main>
  );
}

export default function OtPage() {
  return <AppShell active="ot"><OtBody /></AppShell>;
}
