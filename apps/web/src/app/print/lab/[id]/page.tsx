"use client";

/**
 * Printable lab report (M9.3), A4, through the browser's print pipeline
 * (Save as PDF). The route takes the LAB ORDER id. Only RELEASED results are
 * printed — results still waiting for verification never reach paper.
 * Labels are trilingual. The format is a draft until a pathologist has
 * reviewed it.
 */
import { Suspense, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ApiError, Branch, LabOrderDetail, LabTest, Me, Patient, api } from "@/lib/api";
import { pageCss } from "@/lib/print-paper";
import { onAuthFailure } from "@/lib/session";

type Label = { en: string; mr: string; hi: string };
const L: Record<string, Label> = {
  title: { en: "LABORATORY REPORT", mr: "प्रयोगशाळा अहवाल", hi: "प्रयोगशाला रिपोर्ट" },
  patient: { en: "Patient", mr: "रुग्ण", hi: "मरीज़" },
  sexAge: { en: "Sex / DOB", mr: "लिंग / जन्मतारीख", hi: "लिंग / जन्मतिथि" },
  ordered: { en: "Ordered", mr: "मागणी", hi: "ऑर्डर" },
  test: { en: "Test", mr: "चाचणी", hi: "जांच" },
  result: { en: "Result", mr: "निकाल", hi: "परिणाम" },
  unit: { en: "Unit", mr: "एकक", hi: "इकाई" },
  range: { en: "Reference range", mr: "संदर्भ मर्यादा", hi: "संदर्भ सीमा" },
  flag: { en: "Flag", mr: "चिन्ह", hi: "चिह्न" },
  released: { en: "Released", mr: "प्रसिद्ध", hi: "जारी" },
  none: { en: "No released results on this order yet.", mr: "या ऑर्डरवर अजून प्रसिद्ध निकाल नाहीत.",
    hi: "इस ऑर्डर पर अभी कोई जारी परिणाम नहीं।" },
  only: { en: "Only verified and released results are printed.", mr: "फक्त तपासलेले व प्रसिद्ध निकाल छापले जातात.",
    hi: "केवल सत्यापित और जारी परिणाम प्रिंट होते हैं।" },
  signature: { en: "Pathologist / Lab in-charge", mr: "पॅथॉलॉजिस्ट / लॅब प्रमुख", hi: "पैथोलॉजिस्ट / लैब प्रभारी" },
  print: { en: "Print / Save as PDF", mr: "छापा / PDF जतन करा", hi: "प्रिंट / PDF सहेजें" },
  draft: { en: "Draft report format — pending review by the pathologist. Interpret with the clinical picture.",
    mr: "मसुदा अहवाल स्वरूप — पॅथॉलॉजिस्टची तपासणी बाकी. क्लिनिकल स्थितीसह अर्थ लावा.",
    hi: "मसौदा रिपोर्ट प्रारूप — पैथोलॉजिस्ट की समीक्षा लंबित। नैदानिक स्थिति के साथ व्याख्या करें।" },
};
const FLAG: Record<string, string> = { normal: "", low: "L", high: "H", abnormal: "A", critical: "CRITICAL" };
const tri = (l: Label) => `${l.en} / ${l.mr} / ${l.hi}`;
const when = (s: string | null) => (s ? new Date(s).toLocaleString("en-IN") : "—");

function LabReportPrint() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [order, setOrder] = useState<LabOrderDetail | null>(null);
  const [patient, setPatient] = useState<Patient | null>(null);
  const [tests, setTests] = useState<Map<string, LabTest>>(new Map());
  const [orgName, setOrgName] = useState("");
  const [branch, setBranch] = useState<Branch & { address?: string | null; phone?: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => onAuthFailure(() => router.replace("/login")), [router]);
  useEffect(() => {
    const id = params?.id;
    if (!id) return;
    (async () => {
      try {
        const o = await api.get<LabOrderDetail>(`/lab/orders/${id}`);
        const [p, me, catalog, branches] = await Promise.all([
          api.get<Patient>(`/patients/${o.patient_id}`), api.get<Me>("/auth/me"),
          api.get<LabTest[]>("/lab/tests"),
          api.get<(Branch & { address?: string | null })[]>("/branches")]);
        setOrder(o); setPatient(p); setOrgName(me.organization.name);
        setTests(new Map(catalog.map((t) => [t.id, t])));
        setBranch(branches.find((b) => b.id === o.branch_id) ?? null);
      } catch (err) { setError(err instanceof ApiError ? err.message : "Load failed"); }
    })();
  }, [params?.id]);

  const css = PRINT_CSS + pageCss("a4");
  if (error) return <main className="print-sheet"><p className="error">{error}</p></main>;
  if (!order || !patient) return <main className="print-sheet"><style>{css}</style><p>…</p></main>;
  const released = order.results.filter((r) => r.status === "released");

  return (
    <main className="print-sheet paper-a4" data-testid="lab-report-print">
      <style>{css}</style>
      <header className="print-head">
        <div>
          <h1>{orgName}</h1>
          {branch && <p>{branch.name}{branch.address ? ` · ${branch.address}` : ""}</p>}
          {branch?.phone && <p>☎ {branch.phone}</p>}
        </div>
        <div style={{ textAlign: "right" }}>
          <p className="doc-title">{tri(L.title)}</p>
          <p>#{order.id.slice(0, 8).toUpperCase()}</p>
        </div>
      </header>
      <section className="print-meta">
        <p><span className="tri">{tri(L.patient)}:</span> <strong>{patient.uhid} — {patient.full_name}</strong></p>
        <p><span className="tri">{tri(L.sexAge)}:</span> {patient.gender} / {patient.date_of_birth ?? "—"}
          {" · "}<span className="tri">{tri(L.ordered)}:</span> {when(order.created_at)}</p>
      </section>
      {released.length === 0 ? <p>{tri(L.none)}</p> : (
        <table className="print-table">
          <thead><tr><th scope="col">{tri(L.test)}</th><th scope="col">{L.result.en}</th>
            <th scope="col">{L.unit.en}</th><th scope="col">{L.range.en}</th><th scope="col">{L.flag.en}</th>
            <th scope="col">{L.released.en}</th></tr></thead>
          <tbody>{released.map((r) => (
            <tr key={r.id} className={r.flag === "critical" ? "crit" : undefined}>
              <td>{tests.get(r.test_id)?.name ?? r.test_id}</td>
              <td><strong>{r.value_numeric ?? r.value_text}</strong></td><td>{r.unit}</td>
              <td>{r.reference_range}</td><td><strong>{FLAG[r.flag] ?? r.flag}</strong></td>
              <td>{when(r.released_at)}</td>
            </tr>))}</tbody>
        </table>)}
      <p className="tri">{tri(L.only)}</p>
      <footer className="print-foot"><p className="tri">{tri(L.signature)}</p></footer>
      <p className="tri draft-note">{tri(L.draft)}</p>
      <div className="no-print" style={{ textAlign: "center", marginTop: "1rem" }}>
        <button type="button" onClick={() => window.print()}>{tri(L.print)}</button>
      </div>
    </main>
  );
}

const PRINT_CSS = `
  .print-sheet { font-family: Georgia, "Noto Serif", "Noto Serif Devanagari", serif; color: #101828;
    max-width: 800px; margin: 0 auto; padding: 1.5rem; background: #fff; }
  .print-head { display: flex; justify-content: space-between; gap: 1rem;
    border-bottom: 3px double #1d3557; padding-bottom: 0.5rem; }
  .print-head h1 { font-size: 1.3rem; margin: 0; color: #1d3557; }
  .print-head p { margin: 0.1rem 0; }
  .doc-title { font-weight: bold; color: #1d3557; }
  .tri { color: #486581; font-size: 0.85em; }
  .print-meta p { margin: 0.15rem 0; }
  .print-table { width: 100%; border-collapse: collapse; margin-top: 0.6rem; }
  .print-table th, .print-table td { border: 1px solid #bcccdc; padding: 0.3rem 0.4rem;
    text-align: left; font-size: 0.9rem; }
  .print-table th { background: #f0f4f8; }
  .print-table tr.crit td { background: #fde8e8; }
  .print-foot { margin-top: 2.5rem; display: flex; justify-content: flex-end;
    border-top: 1px solid #bcccdc; padding-top: 0.5rem; }
  .draft-note { text-align: center; margin-top: 0.5rem; font-style: italic; }
  @media print { .no-print { display: none !important; } .print-sheet { max-width: none; padding: 0; } }
`;

export default function LabReportPrintPage() {
  return <Suspense fallback={null}><LabReportPrint /></Suspense>;
}
