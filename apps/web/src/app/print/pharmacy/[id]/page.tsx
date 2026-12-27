"use client";

/**
 * Printable pharmacy GST tax invoice (M9.1): A4 sheet or 80 mm thermal roll
 * (`?paper=a4|80mm`), through the browser's print pipeline (Save as PDF).
 *
 * Labels are trilingual (English, Marathi, Hindi). Every figure comes from the
 * server (GET /pharmacy/sales/{id}): HSN, batch and expiry, MRP, rate, taxable
 * value, CGST/SGST, credit notes and payments. The format is a DRAFT until the
 * clinic's accountant has reviewed it (OWNER_DECISIONS A6), and it says so.
 */
import { Suspense, useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { ApiError, Branch, Me, api } from "@/lib/api";
import { Sale, netTotal, rupees } from "@/lib/pharmacyBilling";
import { Paper, pageCss, useRollLength } from "@/lib/print-paper";
import { onAuthFailure } from "@/lib/session";

type Label = { en: string; mr: string; hi: string };
const L: Record<string, Label> = {
  title: { en: "TAX INVOICE", mr: "कर बीजक", hi: "टैक्स इनवॉइस" },
  bill: { en: "Bill of supply / Cash memo", mr: "रोख पावती", hi: "नकद मेमो" },
  customer: { en: "Customer", mr: "ग्राहक", hi: "ग्राहक" },
  date: { en: "Date", mr: "दिनांक", hi: "तिथि" },
  item: { en: "Medicine", mr: "औषध", hi: "दवा" },
  hsn: { en: "HSN", mr: "एचएसएन", hi: "एचएसएन" },
  batch: { en: "Batch / Exp", mr: "बॅच / मुदत", hi: "बैच / समाप्ति" },
  qty: { en: "Qty", mr: "नग", hi: "मात्रा" },
  mrp: { en: "MRP", mr: "एमआरपी", hi: "एमआरपी" },
  rate: { en: "Rate", mr: "दर", hi: "दर" },
  taxable: { en: "Taxable", mr: "करपात्र", hi: "कर योग्य" },
  gst: { en: "GST", mr: "जीएसटी", hi: "जीएसटी" },
  amount: { en: "Amount", mr: "रक्कम", hi: "राशि" },
  discount: { en: "Discount", mr: "सूट", hi: "छूट" },
  total: { en: "Total (incl. GST)", mr: "एकूण (जीएसटीसह)", hi: "कुल (जीएसटी सहित)" },
  returned: { en: "Returned (credit notes)", mr: "परत (क्रेडिट नोट)", hi: "वापसी (क्रेडिट नोट)" },
  net: { en: "Net payable", mr: "निव्वळ देय", hi: "शुद्ध देय" },
  paid: { en: "Paid", mr: "भरले", hi: "भुगतान" },
  balance: { en: "Balance due", mr: "थकबाकी", hi: "शेष" },
  summary: { en: "GST summary", mr: "जीएसटी सारांश", hi: "जीएसटी सारांश" },
  signature: { en: "Pharmacist", mr: "फार्मासिस्ट", hi: "फ़ार्मासिस्ट" },
  print: { en: "Print / Save as PDF", mr: "छापा / PDF जतन करा", hi: "प्रिंट / PDF सहेजें" },
  draft: {
    en: "Draft invoice format — pending review by the clinic's accountant.",
    mr: "मसुदा बीजक स्वरूप — लेखापालाची तपासणी बाकी.",
    hi: "मसौदा इनवॉइस प्रारूप — लेखाकार की समीक्षा लंबित.",
  },
};
const tri = (l: Label) => `${l.en} / ${l.mr} / ${l.hi}`;

function PharmacyInvoice() {
  const params = useParams<{ id: string }>();
  const search = useSearchParams();
  const router = useRouter();
  const paper: Paper = search?.get("paper") === "80mm" ? "80mm" : "a4";
  const [sale, setSale] = useState<Sale | null>(null);
  const [branch, setBranch] = useState<Branch & { address?: string | null; gstin?: string | null;
    phone?: string | null } | null>(null);
  const [orgName, setOrgName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const roll = useRollLength(paper, sale);

  useEffect(() => onAuthFailure(() => router.replace("/login")), [router]);

  useEffect(() => {
    const id = params?.id;
    if (!id) return;
    (async () => {
      try {
        const [s, me, branches] = await Promise.all([
          api.get<Sale>(`/pharmacy/sales/${id}`),
          api.get<Me>("/auth/me"),
          api.get<(Branch & { address?: string | null; gstin?: string | null })[]>("/branches"),
        ]);
        setSale(s);
        setOrgName(me.organization.name);
        setBranch(branches.find((b) => b.id === s.invoice.branch_id) ?? null);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Load failed");
      }
    })();
  }, [params?.id]);

  const css = PRINT_CSS + pageCss(paper, roll);
  const sheet = `print-sheet paper-${paper}`;
  if (error) return <main className={sheet}><p className="error">{error}</p></main>;
  if (!sale) return <main className={sheet}><style>{css}</style><p>…</p></main>;

  const inv = sale.invoice;
  const compact = paper === "80mm";
  const hasGst = inv.tax_total > 0;
  return (
    <main className={sheet} data-testid="pharmacy-invoice">
      <style>{css}</style>
      <header className="print-head">
        <div>
          <h1>{orgName}</h1>
          {branch && <p>{branch.name}{branch.address ? ` · ${branch.address}` : ""}</p>}
          {branch?.phone && <p>☎ {branch.phone}</p>}
          {branch?.gstin && <p><strong>GSTIN</strong> {branch.gstin}</p>}
        </div>
        <div style={{ textAlign: "right" }}>
          <p className="doc-title">{hasGst ? tri(L.title) : tri(L.bill)}</p>
          <p><strong>{inv.invoice_number}</strong></p>
          <p>{inv.issued_at ? new Date(inv.issued_at).toLocaleString("en-IN") : ""}</p>
        </div>
      </header>
      <section className="print-meta">
        <p>
          <span className="tri">{tri(L.customer)}:</span>{" "}
          <strong>{sale.patient_uhid ? `${sale.patient_uhid} — ` : ""}{sale.patient_name}</strong>
        </p>
      </section>
      <table className="print-table">
        <thead>
          <tr>
            <th scope="col">{compact ? L.item.en : tri(L.item)}</th>
            {!compact && <th scope="col">{L.hsn.en}</th>}
            {!compact && <th scope="col">{L.batch.en}</th>}
            <th scope="col">{L.qty.en}</th>
            {!compact && <th scope="col">{L.mrp.en}</th>}
            <th scope="col">{L.rate.en}</th>
            {!compact && <th scope="col">{L.taxable.en}</th>}
            {!compact && <th scope="col">{L.gst.en}</th>}
            <th scope="col">{L.amount.en}</th>
          </tr>
        </thead>
        <tbody>
          {sale.lines.map((l) => (
            <tr key={l.invoice_item_id}>
              <td>
                {l.generic_name}
                {compact && <><br /><small>{l.batch_number} {l.expiry_date?.slice(0, 7)} · {l.gst_rate}%</small></>}
                {l.schedule && ["h", "h1", "x"].includes(l.schedule) && <small> (Sch. {l.schedule.toUpperCase()})</small>}
              </td>
              {!compact && <td>{l.hsn_code || "—"}</td>}
              {!compact && <td>{l.batch_number}{l.expiry_date ? ` / ${l.expiry_date.slice(0, 7)}` : ""}</td>}
              <td>{l.quantity}</td>
              {!compact && <td>{l.mrp > 0 ? rupees(l.mrp) : "—"}</td>}
              <td>{rupees(l.unit_price)}</td>
              {!compact && <td>{rupees(l.taxable)}</td>}
              {!compact && <td>{l.gst_rate}% {rupees(l.cgst + l.sgst)}</td>}
              <td>{rupees(l.line_total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <section className="print-totals">
        {inv.discount > 0 && <p>{tri(L.discount)}: −{rupees(inv.discount)}</p>}
        <p><strong>{tri(L.total)}: {rupees(inv.total)}</strong></p>
        {inv.credited_total > 0 && (
          <>
            <p>{tri(L.returned)}: −{rupees(inv.credited_total)}</p>
            <p><strong>{tri(L.net)}: {rupees(netTotal(sale))}</strong></p>
          </>
        )}
        <p>{tri(L.paid)}: {rupees(inv.amount_paid)}
          {inv.payments.length > 0 && ` (${inv.payments.map((p) => `${p.method.toUpperCase()} ${rupees(p.amount)}`).join(", ")})`}</p>
        {sale.balance_due > 0 && <p><strong>{tri(L.balance)}: {rupees(sale.balance_due)}</strong></p>}
      </section>
      {hasGst && (
        <section>
          <p className="tri">{tri(L.summary)}</p>
          <table className="print-table">
            <thead>
              <tr><th scope="col">GST %</th><th scope="col">{L.taxable.en}</th>
                <th scope="col">CGST</th><th scope="col">SGST</th></tr>
            </thead>
            <tbody>
              {sale.gst_summary.map((g) => (
                <tr key={g.rate}><td>{g.rate}%</td><td>{rupees(g.taxable)}</td>
                  <td>{rupees(g.cgst)}</td><td>{rupees(g.sgst)}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {sale.credit_notes.length > 0 && (
        <p className="tri">
          {sale.credit_notes.map((c) => `${c.cn_number} ${rupees(c.total)}`).join(" · ")}
        </p>
      )}
      <footer className="print-foot">
        <p className="tri">{tri(L.signature)}</p>
      </footer>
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
  .print-meta { margin: 0.6rem 0; }
  .print-table { width: 100%; border-collapse: collapse; margin-top: 0.4rem; }
  .print-table th, .print-table td { border: 1px solid #bcccdc; padding: 0.3rem 0.4rem;
    text-align: left; font-size: 0.9rem; }
  .print-table th { background: #f0f4f8; }
  .print-totals { text-align: right; margin-top: 0.5rem; }
  .print-totals p { margin: 0.15rem 0; }
  .print-foot { margin-top: 2.5rem; display: flex; justify-content: flex-end;
    border-top: 1px solid #bcccdc; padding-top: 0.5rem; }
  .draft-note { text-align: center; margin-top: 0.5rem; font-style: italic; }
  @media print { .no-print { display: none !important; } .print-sheet { max-width: none; padding: 0; } }
`;

export default function PharmacyInvoicePage() {
  return (
    <Suspense fallback={null}>
      <PharmacyInvoice />
    </Suspense>
  );
}
