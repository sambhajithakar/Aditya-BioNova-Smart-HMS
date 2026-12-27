"use client";

/**
 * Printable IPD final bill (M9.2), A4, through the browser's print pipeline
 * (Save as PDF). The route takes the ADMISSION id: before settlement it
 * prints the running bill marked "provisional"; after settlement it prints
 * the frozen invoice lines (GET /billing/invoices/{id}).
 *
 * Labels are trilingual (English, Marathi, Hindi). The format is a DRAFT
 * until the hospital's accountant has reviewed it (OWNER_DECISIONS A6).
 */
import { Suspense, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ApiError, Branch, Me, api } from "@/lib/api";
import { Bill, rupees } from "@/lib/ipdBilling";
import { pageCss } from "@/lib/print-paper";
import { onAuthFailure } from "@/lib/session";

type Item = { id: string; description: string; quantity: number; unit_price: number; tax_rate: number;
  line_total: number; line_tax: number; hsn_code: string; ipd_category?: string };
type Payment = { id: string; method: string; amount: number; status: string };
type Invoice = { id: string; invoice_number: string; branch_id: string; issued_at: string | null;
  subtotal: number; discount: number; tax_total: number; total: number; amount_paid: number;
  credited_total: number; items: Item[]; payments: Payment[] };

type Label = { en: string; mr: string; hi: string };
const L: Record<string, Label> = {
  title: { en: "INPATIENT FINAL BILL", mr: "आंतररुग्ण अंतिम बिल", hi: "आईपीडी अंतिम बिल" },
  provisional: { en: "PROVISIONAL (RUNNING) BILL", mr: "तात्पुरते (चालू) बिल", hi: "अस्थायी (चालू) बिल" },
  patient: { en: "Patient", mr: "रुग्ण", hi: "मरीज़" },
  admitted: { en: "Admitted", mr: "दाखल", hi: "भर्ती" },
  discharged: { en: "Discharged", mr: "डिस्चार्ज", hi: "डिस्चार्ज" },
  item: { en: "Particulars", mr: "तपशील", hi: "विवरण" },
  sac: { en: "SAC", mr: "SAC", hi: "SAC" },
  qty: { en: "Qty", mr: "नग", hi: "मात्रा" },
  rate: { en: "Rate", mr: "दर", hi: "दर" },
  gst: { en: "GST", mr: "जीएसटी", hi: "जीएसटी" },
  amount: { en: "Amount", mr: "रक्कम", hi: "राशि" },
  subtotal: { en: "Subtotal (before tax)", mr: "उप-एकूण (करापूर्वी)", hi: "उप-योग (कर से पहले)" },
  discount: { en: "Discount", mr: "सवलत", hi: "छूट" },
  total: { en: "Total", mr: "एकूण", hi: "कुल" },
  credited: { en: "Credit notes", mr: "क्रेडिट नोट", hi: "क्रेडिट नोट" },
  advance: { en: "Advance held", mr: "जमा आगाऊ", hi: "जमा अग्रिम" },
  paid: { en: "Paid", mr: "भरले", hi: "भुगतान" },
  balance: { en: "Balance due", mr: "थकबाकी", hi: "बकाया" },
  signature: { en: "Billing officer", mr: "बिलिंग अधिकारी", hi: "बिलिंग अधिकारी" },
  print: { en: "Print / Save as PDF", mr: "छापा / PDF जतन करा", hi: "प्रिंट / PDF सहेजें" },
  draft: {
    en: "Draft bill format — pending review by the hospital's accountant.",
    mr: "मसुदा बिल स्वरूप — लेखापालाची तपासणी बाकी.",
    hi: "मसौदा बिल प्रारूप — लेखाकार की समीक्षा लंबित.",
  },
};
const tri = (l: Label) => `${l.en} / ${l.mr} / ${l.hi}`;
const when = (s: string | null) => (s ? new Date(s).toLocaleString("en-IN") : "—");

function IpdBillPrint() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [bill, setBill] = useState<Bill | null>(null);
  const [inv, setInv] = useState<Invoice | null>(null);
  const [orgName, setOrgName] = useState("");
  const [branch, setBranch] = useState<Branch & { address?: string | null; gstin?: string | null;
    phone?: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => onAuthFailure(() => router.replace("/login")), [router]);

  useEffect(() => {
    const id = params?.id;
    if (!id) return;
    (async () => {
      try {
        const [b, me, branches] = await Promise.all([
          api.get<Bill>(`/ipd/admissions/${id}/bill`),
          api.get<Me>("/auth/me"),
          api.get<(Branch & { address?: string | null; gstin?: string | null })[]>("/branches"),
        ]);
        setBill(b);
        setOrgName(me.organization.name);
        if (b.invoice_id) {
          const i = await api.get<Invoice>(`/billing/invoices/${b.invoice_id}`);
          setInv(i);
          setBranch(branches.find((x) => x.id === i.branch_id) ?? null);
        } else {
          setBranch(branches[0] ?? null);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Load failed");
      }
    })();
  }, [params?.id]);

  const css = PRINT_CSS + pageCss("a4");
  if (error) return <main className="print-sheet"><p className="error">{error}</p></main>;
  if (!bill) return <main className="print-sheet"><style>{css}</style><p>…</p></main>;

  const rows = inv
    ? inv.items.map((i) => ({ key: i.id, description: i.description, sac: i.hsn_code, qty: i.quantity,
      rate: i.unit_price, gst: i.tax_rate, amount: i.line_total - i.line_tax }))
    : bill.lines.map((l) => ({ key: l.key, description: l.included_in_package
      ? `${l.description} (included in package)` : l.description, sac: l.sac_code, qty: l.quantity,
    rate: l.included_in_package ? 0 : l.unit_rate, gst: l.gst_rate, amount: l.included_in_package ? 0 : l.amount }));
  const subtotal = inv ? inv.subtotal : bill.subtotal;
  const discount = inv ? inv.discount : bill.discount;
  const tax = inv ? inv.tax_total : bill.tax_total;
  const total = inv ? inv.total : bill.total;

  return (
    <main className="print-sheet paper-a4" data-testid="ipd-bill-print">
      <style>{css}</style>
      <header className="print-head">
        <div>
          <h1>{orgName}</h1>
          {branch && <p>{branch.name}{branch.address ? ` · ${branch.address}` : ""}</p>}
          {branch?.phone && <p>☎ {branch.phone}</p>}
          {branch?.gstin && <p><strong>GSTIN</strong> {branch.gstin}</p>}
        </div>
        <div style={{ textAlign: "right" }}>
          <p className="doc-title">{inv ? tri(L.title) : tri(L.provisional)}</p>
          {inv && <p><strong>{inv.invoice_number}</strong></p>}
          {inv && <p>{when(inv.issued_at)}</p>}
        </div>
      </header>
      <section className="print-meta">
        <p><span className="tri">{tri(L.patient)}:</span> <strong>{bill.patient_uhid} — {bill.patient_name}</strong></p>
        <p><span className="tri">{tri(L.admitted)}:</span> {when(bill.admitted_at)}
          {" · "}<span className="tri">{tri(L.discharged)}:</span> {when(bill.discharged_at)}</p>
      </section>
      <table className="print-table">
        <thead>
          <tr>
            <th scope="col">{tri(L.item)}</th><th scope="col">{L.sac.en}</th><th scope="col">{L.qty.en}</th>
            <th scope="col">{L.rate.en}</th><th scope="col">{L.gst.en}</th><th scope="col">{L.amount.en}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <td>{r.description}</td><td>{r.sac || "—"}</td><td>{r.qty}</td><td>{rupees(r.rate)}</td>
              <td>{r.gst}%</td><td>{rupees(r.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <section className="print-totals">
        <p>{tri(L.subtotal)}: {rupees(subtotal)}</p>
        {discount > 0 && <p>{tri(L.discount)}: −{rupees(discount)}</p>}
        <p>{tri(L.gst)}: {rupees(tax)}</p>
        <p><strong>{tri(L.total)}: {rupees(total)}</strong></p>
        {inv ? (
          <>
            {inv.credited_total > 0 && <p>{tri(L.credited)}: −{rupees(inv.credited_total)}</p>}
            <p>{tri(L.paid)}: {rupees(inv.amount_paid)}
              {inv.payments.length > 0 && ` (${inv.payments.map((p) => `${p.method.toUpperCase()} ${rupees(p.amount)}`).join(", ")})`}</p>
            <p><strong>{tri(L.balance)}: {rupees(bill.balance_due)}</strong></p>
          </>
        ) : (
          <>
            <p>{tri(L.advance)}: {rupees(bill.deposits)}</p>
            <p><strong>{tri(L.balance)}: {rupees(bill.balance)}</strong></p>
          </>
        )}
      </section>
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
  .print-meta p { margin: 0.15rem 0; }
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

export default function IpdBillPrintPage() {
  return (
    <Suspense fallback={null}>
      <IpdBillPrint />
    </Suspense>
  );
}
