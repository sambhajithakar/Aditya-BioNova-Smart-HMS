"use client";

/**
 * Patient portal (M9.8): sign in with the registered mobile number and a one-time
 * code, then see your own appointments (book / cancel), signed prescriptions,
 * released lab results, signed certificates and summaries, and bills.
 * Read-only apart from booking; payment stays at the hospital desk.
 */
import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { LANGS } from "@/lib/i18n";
import { useLang } from "@/lib/lang";
import { rupees } from "@/lib/pharmacyBilling";
import {
  PortalError, portalFetch, portalToken, safeSlug, setPortalToken, slotsByHour,
  type PortalAppointment, type PortalDoc, type PortalInvoice, type PortalLab, type PortalMe,
  type PortalRx, type PortalSlot,
} from "@/lib/portal";

const TABS = ["appointments", "prescriptions", "lab", "documents", "bills"] as const;
type Tab = (typeof TABS)[number];
const TAB_KEY: Record<Tab, string> = { appointments: "ptTabAppointments", prescriptions: "ptTabPrescriptions",
  lab: "ptTabLab", documents: "ptTabDocuments", bills: "ptTabBills" };
const when = (s: string | null) => (s ? new Date(s).toLocaleString("en-IN") : "—");
const msg = (e: unknown) => (e instanceof PortalError ? e.message : String(e));

function SignIn({ slug, onIn }: { slug: string; onIn: () => void }) {
  const { t } = useLang();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <section className="card narrow" aria-labelledby="pt-sign">
      <h2 id="pt-sign" style={{ marginTop: 0 }}>{t("ptTitle")}</h2>
      <p>{t("ptIntro")}</p>
      <div className="field"><label htmlFor="pt-phone">{t("ptPhone")}</label>
        <input id="pt-phone" inputMode="tel" autoComplete="tel" value={phone}
          onChange={(e) => setPhone(e.target.value)} /></div>
      <button type="button" disabled={phone.replace(/\D/g, "").length < 10} onClick={async () => {
        setErr(null);
        try { await portalFetch(slug, "/otp", { method: "POST", body: JSON.stringify({ phone }) }); setSent(true); }
        catch (e) { setErr(msg(e)); }
      }}>{t("ptSendCode")}</button>
      {sent && (<>
        <p role="status">{t("ptCodeSent")}</p>
        <div className="field"><label htmlFor="pt-code">{t("ptCode")}</label>
          <input id="pt-code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} /></div>
        <button type="button" disabled={code.length !== 6} onClick={async () => {
          setErr(null);
          try {
            const r = await portalFetch<{ token: string }>(slug, "/verify",
              { method: "POST", body: JSON.stringify({ phone, code }) });
            setPortalToken(slug, r.token); onIn();
          } catch (e) { setErr(msg(e)); }
        }}>{t("ptVerify")}</button></>)}
      {err && <p className="error" role="alert">{err}</p>}
    </section>
  );
}

function Appointments({ slug, me, patientId }: { slug: string; me: PortalMe; patientId: string }) {
  const { t } = useLang();
  const [rows, setRows] = useState<PortalAppointment[]>([]);
  const [branch, setBranch] = useState(me.branches[0]?.id ?? "");
  const [day, setDay] = useState(new Date(Date.now() + 864e5).toISOString().slice(0, 10));
  const [slots, setSlots] = useState<PortalSlot[]>([]);
  const [reason, setReason] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setRows((await portalFetch<PortalAppointment[]>(slug, "/appointments")).filter((a) => a.patient_id === patientId)); }
    catch (e) { setErr(msg(e)); }
  }, [slug, patientId]);
  const loadSlots = useCallback(async () => {
    if (!branch || !day) return;
    try { setSlots(await portalFetch<PortalSlot[]>(slug, `/slots?branch_id=${branch}&date=${day}`)); }
    catch (e) { setErr(msg(e)); }
  }, [slug, branch, day]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { void loadSlots(); }, [loadSlots]);
  const groups = slotsByHour(slots);
  return (<>
    <section className="card" aria-labelledby="pt-book">
      <h3 id="pt-book" style={{ marginTop: 0 }}>{t("ptBook")}</h3>
      <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
        <div className="field"><label htmlFor="pt-branch">{t("ptBranch")}</label>
          <select id="pt-branch" value={branch} onChange={(e) => setBranch(e.target.value)}>
            {me.branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></div>
        <div className="field"><label htmlFor="pt-day">{t("ptDate")}</label>
          <input id="pt-day" type="date" value={day} onChange={(e) => setDay(e.target.value)} /></div>
        <div className="field" style={{ flex: 1, minWidth: "12rem" }}><label htmlFor="pt-reason">{t("ptReason")}</label>
          <input id="pt-reason" value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} /></div>
      </div>
      {groups.length === 0 ? <p className="muted">{t("ptNoSlots")}</p> : (
        <div data-testid="pt-slots">{groups.map(([h, ss]) => (
          <p key={h} className="row" style={{ gap: "0.3rem", flexWrap: "wrap" }}>
            {ss.map((s) => (
              <button key={s.starts_at} type="button" className="secondary" onClick={async () => {
                setErr(null); setNote(null);
                try {
                  await portalFetch(slug, "/appointments", { method: "POST", body: JSON.stringify({
                    patient_id: patientId, branch_id: branch, starts_at: s.starts_at, reason }) });
                  setNote(t("ptBooked")); setReason(""); await load(); await loadSlots();
                } catch (e) { setErr(msg(e)); }
              }}>{t("ptBookAt")} {new Date(s.starts_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</button>))}
          </p>))}</div>)}
      {note && <p role="status" className="notice">{note}</p>}
      {err && <p className="error" role="alert">{err}</p>}
    </section>
    <section className="card" style={{ marginTop: "1rem" }} data-testid="pt-appointments">
      {rows.length === 0 ? <p className="muted">{t("ptNoAppointments")}</p> : (
        <ul>{rows.map((a) => (
          <li key={a.id}>{when(a.starts_at)} · {a.branch_name} · <strong>{t(`ptAppt_${a.status}`)}</strong>
            {a.reason && ` · ${a.reason}`}{" "}
            {a.status === "scheduled" && new Date(a.starts_at) > new Date() && (
              <button type="button" className="secondary" onClick={async () => {
                try { await portalFetch(slug, `/appointments/${a.id}/cancel`, { method: "POST" }); await load(); await loadSlots(); }
                catch (e) { setErr(msg(e)); }
              }}>{t("ptCancel")}</button>)}</li>))}</ul>)}
    </section>
  </>);
}

function Records({ slug, tab, patientId }: { slug: string; tab: Exclude<Tab, "appointments">; patientId: string }) {
  const { t } = useLang();
  const [data, setData] = useState<unknown[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const path = { prescriptions: "prescriptions", lab: "lab-results", documents: "documents", bills: "invoices" }[tab];
  useEffect(() => {
    setData(null);
    portalFetch<unknown[]>(slug, `/patients/${patientId}/${path}`).then(setData).catch((e) => setErr(msg(e)));
  }, [slug, patientId, path]);
  if (err) return <p className="error" role="alert">{err}</p>;
  if (!data) return <p>…</p>;
  if (data.length === 0) return <p className="muted">{t("ptNone")}</p>;
  if (tab === "prescriptions") return (<>{(data as PortalRx[]).map((r) => (
    <section key={r.id} className="card" style={{ marginBottom: "0.8rem" }}>
      <p><strong>{when(r.signed_at)}</strong> · {t("ptDoctor")}: {r.prescriber_name}</p>
      {r.diagnosis_text && <p>{t("ptDiagnosis")}: {r.diagnosis_text}</p>}
      <table><thead><tr><th scope="col">{t("ptMedicine")}</th><th scope="col">{t("ptHowToTake")}</th></tr></thead>
        <tbody>{r.items.map((i, n) => <tr key={n}><td>{i.drug}</td>
          <td>{i.dose} · {i.route} · {i.frequency} · {i.duration_days} {t("ptDays")}{i.instructions && ` · ${i.instructions}`}</td></tr>)}</tbody></table>
      {r.advice && <p>{t("ptAdvice")}: {r.advice}</p>}
      {r.follow_up && <p>{t("ptFollowUp")}: {r.follow_up}</p>}
    </section>))}</>);
  if (tab === "lab") return (<>
    <p className="notice">{t("ptLabNote")}</p>
    <table><thead><tr><th scope="col">{t("ptTest")}</th><th scope="col">{t("ptResult")}</th>
      <th scope="col">{t("ptRange")}</th><th scope="col">{t("ptDate")}</th></tr></thead>
      <tbody>{(data as PortalLab[]).map((r, n) => <tr key={n}><td>{r.test_name}</td>
        <td><strong>{r.value}</strong> {r.unit}{r.flag && r.flag !== "normal" && ` (${r.flag})`}</td>
        <td>{r.reference_range}</td><td>{when(r.released_at)}</td></tr>)}</tbody></table></>);
  if (tab === "documents") return (<>{(data as PortalDoc[]).map((d) => (
    <section key={d.id} className="card" style={{ marginBottom: "0.8rem" }}>
      <p><strong>{t(`docK_${d.kind}`)}</strong> · {d.doc_number} · {t("ptSignedBy")} {d.signer_name}, {when(d.signed_at)}</p>
      <dl>{Object.entries(d.content).filter(([, v]) => v).map(([k, v]) => (
        <div key={k}><dt>{t(`df_${k}`)}</dt><dd style={{ whiteSpace: "pre-wrap" }}>{v}</dd></div>))}</dl>
    </section>))}</>);
  return (<>
    <p className="notice">{t("ptPayAtDesk")}</p>
    <table><thead><tr><th scope="col">{t("ptBillNo")}</th><th scope="col">{t("ptDate")}</th><th scope="col">{t("ptTotal")}</th>
      <th scope="col">{t("ptPaid")}</th><th scope="col">{t("ptBalance")}</th></tr></thead>
      <tbody>{(data as PortalInvoice[]).map((i) => <tr key={i.id}><td>{i.invoice_number}</td><td>{when(i.issued_at)}</td>
        <td>{rupees(i.total)}</td><td>{rupees(i.amount_paid)}</td><td><strong>{rupees(i.balance)}</strong></td></tr>)}</tbody></table></>);
}

export default function PortalPage() {
  const params = useParams<{ slug: string }>();
  const slug = safeSlug(params?.slug ?? "");
  const { t, lang, setLang } = useLang();
  const [orgName, setOrgName] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [me, setMe] = useState<PortalMe | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [patientId, setPatientId] = useState("");
  const [tab, setTab] = useState<Tab>("appointments");
  useEffect(() => {
    if (!slug) { setMissing(true); return; }
    portalFetch<{ name: string }>(slug, "").then((o) => setOrgName(o.name)).catch(() => setMissing(true));
    setSignedIn(!!portalToken(slug));
  }, [slug]);
  useEffect(() => {
    if (!slug || !signedIn) return;
    portalFetch<PortalMe>(slug, "/me").then((m) => { setMe(m); setPatientId(m.patients[0]?.id ?? ""); })
      .catch(() => { setPortalToken(slug, null); setSignedIn(false); });
  }, [slug, signedIn]);
  return (<>
    <header className="app-header">
      <span className="brand">{orgName ?? t("ptTitle")}</span>
      <span className="spacer" />
      <span className="lang-switch" role="group" aria-label="Language">
        {LANGS.map((l) => <button key={l.code} type="button" aria-pressed={lang === l.code}
          onClick={() => setLang(l.code)}>{l.native}</button>)}</span>
      {signedIn && slug && <button type="button" className="secondary" onClick={async () => {
        await portalFetch(slug, "/logout", { method: "POST" }).catch(() => undefined);
        setPortalToken(slug, null); setSignedIn(false); setMe(null);
      }}>{t("ptSignOut")}</button>}
    </header>
    <main className="page" data-testid="portal">
      {missing && <p className="error" role="alert">{t("ptNotFound")}</p>}
      {!missing && slug && !signedIn && <SignIn slug={slug} onIn={() => setSignedIn(true)} />}
      {slug && signedIn && me && (me.patients.length === 0 ? <p className="notice">{t("ptNoPatients")}</p> : (<>
        <div className="row" style={{ gap: "0.5rem", alignItems: "flex-end", flexWrap: "wrap" }}>
          <div className="field"><label htmlFor="pt-patient">{t("ptPatient")}</label>
            <select id="pt-patient" value={patientId} onChange={(e) => setPatientId(e.target.value)}>
              {me.patients.map((p) => <option key={p.id} value={p.id}>{p.full_name} ({p.uhid})</option>)}</select></div>
          <span className="muted">{me.phone_masked}</span>
        </div>
        <nav className="tabs" role="tablist" style={{ margin: "0.8rem 0", display: "flex", gap: "0.3rem", flexWrap: "wrap" }}>
          {TABS.map((k) => <button key={k} type="button" role="tab" aria-selected={tab === k}
            className={tab === k ? undefined : "secondary"} onClick={() => setTab(k)}>{t(TAB_KEY[k])}</button>)}
        </nav>
        {tab === "appointments"
          ? <Appointments key={patientId} slug={slug} me={me} patientId={patientId} />
          : <Records key={patientId + tab} slug={slug} tab={tab} patientId={patientId} />}
        <p className="muted" style={{ marginTop: "1rem" }}>{t("ptPrivacy")}</p>
      </>))}
    </main>
  </>);
}
