/**
 * Pharmacy billing (M9.1): API types and small, pure helpers.
 *
 * The server computes every amount: GST-inclusive prices capped at the MRP,
 * the discount shared to the paisa, and taxable / CGST / SGST. The client
 * only shows an estimate before submitting (`estimateTotal`) and then
 * displays the server's figures.
 */

export type SaleLine = {
  invoice_item_id: string;
  drug_id: string | null;
  generic_name: string;
  batch_id: string | null;
  batch_number: string;
  expiry_date: string | null;
  hsn_code: string;
  quantity: number;
  returned_quantity: number;
  mrp: number;
  unit_price: number;
  gst_rate: number;
  taxable: number;
  cgst: number;
  sgst: number;
  line_total: number;
  schedule: string;
};

export type CreditNote = {
  id: string;
  cn_number: string;
  reason: string;
  kind: "return" | "cancel" | "adjustment";
  taxable_total: number;
  tax_total: number;
  total: number;
  refunded_amount: number;
  refund_method: string;
  created_at: string;
  items: { invoice_item_id: string; quantity: number; restocked: boolean; amount: number }[];
};

export type SalePayment = { id: string; method: string; amount: number; status: string };

export type Sale = {
  invoice: {
    id: string;
    branch_id: string;
    patient_id: string | null;
    invoice_number: string;
    status: string;
    subtotal: number;
    discount: number;
    tax_total: number;
    total: number;
    amount_paid: number;
    credited_total: number;
    customer_name: string;
    issued_at: string | null;
    payments: SalePayment[];
  };
  lines: SaleLine[];
  credit_notes: CreditNote[];
  patient_name: string;
  patient_uhid: string;
  prescription_id: string | null;
  balance_due: number;
  gst_summary: { rate: number; taxable: number; cgst: number; sgst: number }[];
};

export type SaleRow = {
  id: string;
  invoice_number: string;
  status: string;
  issued_at: string | null;
  customer: string;
  total: number;
  credited_total: number;
  amount_paid: number;
};

export type LookupBatch = {
  batch_id: string;
  branch_id: string;
  batch_number: string;
  expiry_date: string;
  quantity_on_hand: number;
  mrp: number;
  selling_price: number;
  unit_price: number | null;
};

export type Product = {
  drug_id: string;
  generic_name: string;
  hsn_code: string;
  gst_rate: number;
  margin_pct: number | null;
  reorder_level: number;
  barcode: string;
  schedule: "otc" | "g" | "h" | "h1" | "x";
  pack_label: string;
  is_active: boolean;
  configured: boolean;
  on_hand: number;
};

export type Lookup = { product: Product; matched_batch_id: string | null; batches: LookupBatch[] };

export type Supplier = {
  id: string;
  name: string;
  gstin: string;
  drug_licence_no: string;
  phone: string;
  email: string;
  address: string;
  status: string;
};

export type PurchaseOrder = {
  id: string;
  branch_id: string;
  supplier_id: string;
  supplier_name: string;
  po_number: string;
  status: "draft" | "ordered" | "partial" | "received" | "cancelled";
  expected_date: string | null;
  estimated_total: number;
  created_at: string;
  items: {
    id: string;
    drug_id: string;
    generic_name: string;
    quantity: number;
    rate: number;
    gst_rate: number;
    received_quantity: number;
  }[];
};

export type PharmacySettings = {
  default_margin_pct: number;
  max_discount_pct: number;
  round_to_rupee: boolean;
  require_rx_for_scheduled: boolean;
  configured: boolean;
};

export const GST_RATES = [0, 5, 12, 18, 28] as const;
export const SCHEDULES = ["otc", "g", "h", "h1", "x"] as const;
export const NEEDS_RX = new Set(["h", "h1", "x"]);
export const PAY_METHODS = ["cash", "upi", "card"] as const;

/** ₹ with two decimals, Indian digit grouping (₹1,23,456.00). */
export function rupees(value: number): string {
  return `₹${(Math.round(value * 100) / 100).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

/** Pre-submit estimate: Σ quantity × unit price − discount (never below 0). */
export function estimateTotal(
  lines: { quantity: number; unitPrice: number | null }[],
  discount: number,
): number | null {
  if (lines.some((l) => l.unitPrice === null)) return null;
  const gross = lines.reduce((s, l) => s + l.quantity * (l.unitPrice ?? 0), 0);
  return Math.max(0, Math.round((gross - Math.max(0, discount)) * 100) / 100);
}

/** Units of a line that can still be returned. */
export function returnable(line: SaleLine): number {
  return Math.max(0, line.quantity - line.returned_quantity);
}

/** What the customer still owes (after credit notes). */
export function netTotal(sale: Sale): number {
  return Math.round((sale.invoice.total - sale.invoice.credited_total) * 100) / 100;
}

/** Days until a batch expires (negative = expired). */
export function daysToExpiry(expiry: string, today = new Date()): number {
  const e = Date.UTC(+expiry.slice(0, 4), +expiry.slice(5, 7) - 1, +expiry.slice(8, 10));
  const t = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((e - t) / 86_400_000);
}
