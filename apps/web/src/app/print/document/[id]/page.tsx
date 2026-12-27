"use client";

/**
 * Printable clinical document (M9.6): discharge summary, certificates, referral letter.
 * A4 through the browser's print pipeline (Save as PDF). Drafts and void documents
 * carry a watermark; only a signed document shows the doctor's name and registration.
 */
import { Suspense, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ApiError, Patient, api } from "@/lib/api";
import { DOC_FIELDS, DOC_PRINT_TITLES, type ClinicalDoc } from "@/lib/hospital";
import { pageCss } from "@/lib/print-paper";
import { onAuthFailure } from "@/lib/session";

type Label = { en: string; mr: string; hi: string };
const F: Record<string, Label> = {
  diagnosis: { en: "Diagnosis", mr: "निदान", hi: "निदान" },
  presenting_complaints: { en: "Presenting complaints", mr: "मुख्य तक्रारी", hi: "मुख्य शिकायतें" },
  history: { en: "History", mr: "इतिहास", hi: "इतिहास" },
  examination: { en: "Examination", mr: "तपासणी", hi: "जाँच" },
  investigations: { en: "Investigations", mr: "चाचण्या", hi: "जाँचें" },
  course_in_hospital: { en: "Course in hospital", mr: "रुग्णालयातील उपचारक्रम", hi: "अस्पताल में उपचार क्रम" },
  procedures: { en: "Procedures", mr: "प्रक्रिया", hi: "प्रक्रियाएँ" },
  condition_at_discharge: { en: "Condition at discharge", mr: "सुट्टीवेळची स्थिती", hi: "छुट्टी के समय स्थिति" },
  medications_on_discharge: { en: "Medicines on discharge", mr: "सुट्टीवेळची औषधे", hi: "छुट्टी पर दवाएँ" },
  advice: { en: "Advice", mr: "सल्ला", hi: "सलाह" },
  follow_up: { en: "Follow-up", mr: "पुन्हा तपासणी", hi: "फ़ॉलो-अप" },
  rest_from: { en: "Rest advised from", mr: "विश्रांती पासून", hi: "आराम से" },
  rest_to: { en: "Rest advised to", mr: "विश्रांती पर्यंत", hi: "आराम तक" },
  remarks: { en: "Remarks", mr: "शेरा", hi: "टिप्पणी" },
  fit_from: { en: "Fit from", mr: "पासून तंदुरुस्त", hi: "से स्वस्थ" },
  fit_for: { en: "Fit for", mr: "यासाठी तंदुरुस्त", hi: "इसके लिए स्वस्थ" },
  referred_to: { en: "Referred to", mr: "यांच्याकडे संदर्भित", hi: "को रेफ़र" },
  urgency: { en: "Urgency", mr: "तातडी", hi: "तात्कालिकता" },
  reason: { en: "Reason for referral", mr: "संदर्भाचे कारण", hi: "रेफ़रल का कारण" },
  clinical_summary: { en: "Clinical summary", mr: "वैद्यकीय सारांश", hi: "नैदानिक सारांश" },
  treatment_given: { en: "Treatment given", mr: "दिलेले उपचार", hi: "दिया गया उपचार" },
};
const L: Record<string, Label> = {
  patient: { en: "Patient", mr: "रुग्ण", hi: "मरीज़" },
  admitted: { en: "Admitted", mr: "दाखल", hi: "भर्ती" },
  discharged: { en: "Discharged", mr: "सुट्टी", hi: "छुट्टी" },
  signed: { en: "Signed by", mr: "स्वाक्षरी", hi: "हस्ताक्षरकर्ता" },
  reg: { en: "Reg. no.", mr: "नोंदणी क्र.", hi: "पंजीकरण सं." },
  draft: { en: "DRAFT — NOT VALID", mr: "मसुदा — वैध नाही", hi: "मसौदा — मान्य नहीं" },
  void: { en: "VOID", mr: "रद्द", hi: "रद्द" },
  footer: { en: "Valid only with the doctor's signature and registration number.",
    mr: "डॉक्टरांची स्वाक्षरी व नोंदणी क्रमांकासहच वैध.", hi: "डॉक्टर के हस्ताक्षर व पंजीकरण संख्या सहित ही मान्य।" },
  print: { en: "Print / Save as PDF", mr: "छापा / PDF जतन करा", hi: "प्रिंट / PDF सहेजें" },
};
const tri = (l: Label) => `${l.en} / ${l.mr} / ${l.hi}`;
const when = (s: string | null) => (s ? new Date(s).toLocaleString("en-IN") : "—");

function DocumentPrint() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [doc, setDoc] = useState<ClinicalDoc | null>(null);
  const [patient, setPatient] = useState<Patient | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => onAuthFailure(() => router.replace("/login")), [router]);
  useEffect(() => {
    const id = params?.id;
    if (!id) return;
    (async () => {
      try {
        const d = await api.get<ClinicalDoc>(`/documents/${id}`);
        setDoc(d); setPatient(await api.get<Patient>(`/patients/${d.patient_id}`));
      } catch (err) { setError(err instanceof ApiError ? err.message : "Load failed"); }
    })();
  }, [params?.id]);
  const css = PRINT_CSS + pageCss("a4");
  if (error) return <main className="print-sheet"><p className="error">{error}</p></main>;
  if (!doc || !patient) return <main className="print-sheet"><style>{css}</style><p>…</p></main>;
  const fields = Object.keys(DOC_FIELDS[doc.kind] ?? {}).filter((k) => (doc.content[k] ?? "").trim());
  return (
    <main className="print-sheet paper-a4" data-testid="document-print">
      <style>{css}</style>
      {doc.status !== "signed" && <div className="watermark" aria-hidden="true">
        {doc.status === "void" ? L.void.en : L.draft.en}</div>}
      <header className="print-head">
        <h1>{doc.organization_name}</h1>
        <div style={{ textAlign: "right" }}><p className="doc-title">{DOC_PRINT_TITLES[doc.kind]}</p><p>{doc.doc_number}</p></div>
      </header>
      {doc.status !== "signed" && <p className="banner">{tri(doc.status === "void" ? L.void : L.draft)}
        {doc.void_reason && ` — ${doc.void_reason}`}</p>}
      <section className="print-meta">
        <p><span className="tri">{tri(L.patient)}:</span> <strong>{patient.uhid} — {patient.full_name}</strong>
          {" · "}{patient.gender} / {patient.date_of_birth ?? "—"}</p>
        {doc.admitted_at && <p><span className="tri">{tri(L.admitted)}:</span> {when(doc.admitted_at)}
          {" · "}<span className="tri">{tri(L.discharged)}:</span> {when(doc.discharged_at)}</p>}
      </section>
      {fields.map((k) => (
        <section key={k} className="field-block">
          <h2>{F[k] ? tri(F[k]) : k}</h2>
          <p>{doc.content[k]}</p>
        </section>))}
      <footer className="print-foot">
        {doc.status === "signed" ? (
          <p><span className="tri">{tri(L.signed)}:</span> <strong>{doc.signer_name}</strong><br />
            <span className="tri">{tri(L.reg)}:</span> {doc.signer_registration} · {when(doc.signed_at)}</p>
        ) : <p className="tri">{tri(L.signed)}: ____________________</p>}
      </footer>
      <p className="tri note">{tri(L.footer)}</p>
      <div className="no-print" style={{ textAlign: "center", marginTop: "1rem" }}>
        <button type="button" onClick={() => window.print()}>{tri(L.print)}</button>
      </div>
    </main>
  );
}

const PRINT_CSS = `
  .print-sheet { font-family: Georgia, "Noto Serif", "Noto Serif Devanagari", serif; color: #101828;
    max-width: 800px; margin: 0 auto; padding: 1.5rem; background: #fff; position: relative; }
  .print-head { display: flex; justify-content: space-between; gap: 1rem;
    border-bottom: 3px double #1d3557; padding-bottom: 0.5rem; }
  .print-head h1 { font-size: 1.3rem; margin: 0; color: #1d3557; }
  .print-head p { margin: 0.1rem 0; }
  .doc-title { font-weight: bold; color: #1d3557; max-width: 24rem; }
  .tri { color: #486581; font-size: 0.85em; }
  .print-meta p { margin: 0.15rem 0; }
  .banner { text-align: center; font-weight: bold; color: #b42318; border: 2px solid #b42318; padding: 0.3rem; }
  .watermark { position: absolute; top: 40%; left: 0; right: 0; text-align: center; font-size: 4rem;
    color: rgba(180, 35, 24, 0.12); transform: rotate(-20deg); pointer-events: none; }
  .field-block h2 { font-size: 0.95rem; margin: 0.8rem 0 0.2rem; color: #1d3557; }
  .field-block p { margin: 0; white-space: pre-wrap; }
  .print-foot { margin-top: 2.5rem; display: flex; justify-content: flex-end;
    border-top: 1px solid #bcccdc; padding-top: 0.5rem; }
  .note { text-align: center; margin-top: 0.5rem; font-style: italic; }
  @media print { .no-print { display: none !important; } .print-sheet { max-width: none; padding: 0; } }
`;

export default function DocumentPrintPage() {
  return <Suspense fallback={null}><DocumentPrint /></Suspense>;
}
