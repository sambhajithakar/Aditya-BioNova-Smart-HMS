"use client";

/**
 * Clinical documents (M9.6): discharge summaries, sick-leave and fitness certificates and
 * referral letters. Staff write the content; a doctor signs with their registration number;
 * a signed document is frozen and can only be voided with a reason.
 */
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PatientPicker } from "@/components/PatientPicker";
import { ApiError, api, type Admission } from "@/lib/api";
import { DOC_DATE_FIELDS, DOC_FIELDS, DOC_KINDS, docMissing, type ClinicalDoc } from "@/lib/hospital";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

function msg(e: unknown): string {
  return e instanceof ApiError ? e.message : String(e);
}

function Editor({ doc, onSaved }: { doc: ClinicalDoc; onSaved: (d: ClinicalDoc) => void }) {
  const { t } = useLang();
  const can = useCan();
  const canWrite = can("document.write");
  const canSign = can("document.sign");
  const [content, setContent] = useState<Record<string, string>>(doc.content);
  const [reg, setReg] = useState("");
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setContent(doc.content); }, [doc]);
  const editable = doc.status === "draft" && canWrite;
  const missing = docMissing(doc.kind, content);
  async function run(fn: () => Promise<ClinicalDoc>) {
    setErr(null);
    try { onSaved(await fn()); } catch (e) { setErr(msg(e)); }
  }
  return (
    <section className="card" data-testid="doc-editor" style={{ marginTop: "1rem" }} aria-labelledby="doc-h">
      <h2 id="doc-h" style={{ marginTop: 0 }}>{doc.doc_number} · {t(`docK_${doc.kind}`)} —{" "}
        <span className="badge">{t(`docSt_${doc.status}`)}</span></h2>
      {doc.status === "signed" && <p>{t("docSignedBy")}: {doc.signer_name} ({doc.signer_registration}),{" "}
        {new Date(doc.signed_at as string).toLocaleString()}</p>}
      {doc.status === "void" && <p className="notice">{t("docSt_void")}: {doc.void_reason}</p>}
      {Object.entries(DOC_FIELDS[doc.kind]).map(([k, req]) => (
        <div className="field" key={k}>
          <label htmlFor={`df-${k}`}>{t(`df_${k}`)}{req && ` (${t("docRequired")})`}</label>
          {DOC_DATE_FIELDS.has(k)
            ? <input id={`df-${k}`} type="date" value={content[k] ?? ""} disabled={!editable}
                onChange={(e) => setContent({ ...content, [k]: e.target.value })} />
            : <textarea id={`df-${k}`} rows={k === "course_in_hospital" || k === "clinical_summary" ? 4 : 2}
                value={content[k] ?? ""} disabled={!editable}
                onChange={(e) => setContent({ ...content, [k]: e.target.value })} />}
        </div>))}
      {err && <p className="error" role="alert">{err}</p>}
      <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
        {editable && <button type="button" className="secondary"
          onClick={() => void run(() => api.patch<ClinicalDoc>(`/documents/${doc.id}`, { content }))}>{t("docSaveDraft")}</button>}
        {doc.status === "draft" && canSign && (<>
          <div className="field"><label htmlFor="doc-reg">{t("docRegNo")}</label>
            <input id="doc-reg" value={reg} onChange={(e) => setReg(e.target.value)} /></div>
          <button type="button" disabled={reg.trim().length < 3 || missing.length > 0} onClick={() => void run(async () => {
            await api.patch<ClinicalDoc>(`/documents/${doc.id}`, { content });
            return api.post<ClinicalDoc>(`/documents/${doc.id}/sign`, { registration_number: reg });
          })}>{t("docSign")}</button></>)}
        {doc.status !== "void" && canSign && (<>
          <div className="field"><label htmlFor="doc-void">{t("docVoidReason")}</label>
            <input id="doc-void" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
          <button type="button" className="secondary" disabled={reason.trim().length < 3}
            onClick={() => void run(() => api.post<ClinicalDoc>(`/documents/${doc.id}/void`, { reason }))}>{t("docVoid")}</button></>)}
        <Link href={`/print/document/${doc.id}`} target="_blank">{t("docPrint")}</Link>
      </div>
      {doc.status === "draft" && missing.length > 0 && (
        <p className="muted">{t("docMissing")}: {missing.map((k) => t(`df_${k}`)).join(", ")}</p>)}
    </section>
  );
}

function DocumentsBody() {
  const { t } = useLang();
  const can = useCan();
  const canWrite = can("document.write");
  const canBeds = can("bed.read");
  const [patientId, setPatientId] = useState("");
  const [docs, setDocs] = useState<ClinicalDoc[]>([]);
  const [open, setOpen] = useState<ClinicalDoc | null>(null);
  const [kind, setKind] = useState("sick_leave_certificate");
  const [admissions, setAdmissions] = useState<Admission[]>([]);
  const [admissionId, setAdmissionId] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    if (!patientId) { setDocs([]); return; }
    try { setDocs(await api.get<ClinicalDoc[]>(`/documents?patient_id=${patientId}`)); setErr(null); }
    catch (e) { setErr(msg(e)); }
  }, [patientId]);
  useEffect(() => { void load(); setOpen(null); }, [load]);
  useEffect(() => {
    if (!patientId || !canBeds) { setAdmissions([]); return; }
    void api.get<{ items: Admission[] }>("/ipd/admissions?limit=200")
      .then((r) => setAdmissions(r.items.filter((a) => a.patient_id === patientId))).catch(() => setAdmissions([]));
  }, [patientId, canBeds]);
  return (
    <main className="page">
      <h1 style={{ marginTop: 0 }}>{t("docTitle")}</h1>
      <p className="notice">{t("docHelp")}</p>
      <div className="field" style={{ maxWidth: "26rem" }}><label htmlFor="doc-patient">{t("erPatient")}</label>
        <PatientPicker id="doc-patient" value={patientId} onChange={(id) => setPatientId(id)} /></div>
      {err && <p className="error" role="alert">{err}</p>}
      {patientId && canWrite && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <div className="row" style={{ gap: "0.5rem", alignItems: "flex-end", flexWrap: "wrap" }}>
            <div className="field"><label htmlFor="doc-kind">{t("docKind")}</label>
              <select id="doc-kind" value={kind} onChange={(e) => setKind(e.target.value)}>
                {DOC_KINDS.map((k) => <option key={k} value={k}>{t(`docK_${k}`)}</option>)}</select></div>
            <div className="field"><label htmlFor="doc-adm">{t("docAdmission")}</label>
              <select id="doc-adm" value={admissionId} onChange={(e) => setAdmissionId(e.target.value)}>
                <option value="">—</option>
                {admissions.map((a) => <option key={a.id} value={a.id}>
                  {new Date(a.admitted_at).toLocaleDateString()} · {a.reason} ({a.status})</option>)}</select></div>
            <button type="button" disabled={kind === "discharge_summary" && !admissionId} onClick={async () => {
              setErr(null);
              try {
                const d = await api.post<ClinicalDoc>("/documents", { patient_id: patientId, kind,
                  admission_id: admissionId || null, content: {} });
                setOpen(d); await load();
              } catch (e) { setErr(msg(e)); }
            }}>{t("docNew")}</button>
          </div>
        </section>)}
      {patientId && (
        <section className="card" style={{ marginTop: "1rem" }} data-testid="doc-list">
          {docs.length === 0 ? <p className="muted">{t("docNone")}</p> : (
            <table><thead><tr><th scope="col">{t("docNumber")}</th><th scope="col">{t("docKind")}</th>
              <th scope="col">{t("erStatus")}</th><th scope="col">{t("erArrived")}</th><th scope="col" /></tr></thead>
              <tbody>{docs.map((d) => (
                <tr key={d.id}><td>{d.doc_number}</td><td>{t(`docK_${d.kind}`)}</td><td>{t(`docSt_${d.status}`)}</td>
                  <td>{new Date(d.created_at).toLocaleString()}</td>
                  <td><button type="button" className="secondary" onClick={() => setOpen(d)}>{t("erOpen")}</button></td></tr>))}
              </tbody></table>)}
        </section>)}
      {open && <Editor key={open.id + open.status} doc={open} onSaved={(d) => { setOpen(d); void load(); }} />}
    </main>
  );
}

export default function DocumentsPage() {
  return <AppShell active="documents"><DocumentsBody /></AppShell>;
}
