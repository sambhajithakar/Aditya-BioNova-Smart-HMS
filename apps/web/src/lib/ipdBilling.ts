/**
 * IPD billing (M9.2): types for the /ipd billing API and small pure helpers
 * the pages use for previews. The server's figures are always the truth;
 * these helpers only explain them (for example, what settlement will do with
 * the advance).
 */
export { rupees } from "./pharmacyBilling";

export const CATEGORIES = ["room", "doctor_visit", "service", "procedure", "nursing", "lab",
  "pharmacy", "consumable", "other"] as const;
export type Category = (typeof CATEGORIES)[number];
export const POSTABLE: Category[] = ["doctor_visit", "service", "procedure", "nursing", "lab",
  "consumable", "other"];
export const UNITS = ["day", "visit", "each", "hour"] as const;
export const GST_RATES = [0, 5, 12, 18, 28] as const;
export const PAY_METHODS = ["cash", "upi", "card"] as const;
export type PayMethod = (typeof PAY_METHODS)[number];

export type IpdSettings = {
  configured: boolean;
  bed_day_rule: "calendar_day" | "per_24h" | null;
  grace_hours: number;
  count_discharge_day: boolean;
  max_discount_pct: number;
};

export type Tariff = {
  id: string; code: string; name: string; category: Category; unit: string; rate: number;
  gst_rate: number; sac_code: string; lab_test_id: string | null; is_active: boolean;
};

export type Package = {
  id: string; code: string; name: string; price: number; gst_rate: number;
  covered_categories: Category[]; notes: string; is_active: boolean;
};

export type WardRoom = {
  ward_id: string; ward_name: string; ward_type: string; branch_id: string;
  room_tariff_id: string | null; room_name: string | null; rate: number | null;
};

export type BillLine = {
  key: string; category: Category; description: string; quantity: number; unit_rate: number;
  gst_rate: number; amount: number; tax: number; included_in_package: boolean; sac_code: string;
  charge_id: string | null;
};

export type Deposit = {
  id: string; receipt_number: string; kind: "deposit" | "refund"; amount: number;
  method: PayMethod; reference: string; created_at: string;
};

export type Discount = {
  id: string; amount: number; reason: string; status: "pending" | "approved" | "rejected";
  decision_note: string; requested_by: string | null; decided_by: string | null;
  created_at: string; decided_at: string | null;
};

export type Bill = {
  admission_id: string; patient_id: string; patient_name: string; patient_uhid: string;
  admitted_at: string; discharged_at: string | null; status: "admitted" | "discharged";
  configured: boolean; bed_days: number; unpriced_wards: string[]; lines: BillLine[];
  subtotal: number; discount: number; tax_total: number; total: number; deposits: number;
  balance: number; pending_discounts: number; package: string | null; settled: boolean;
  invoice_id: string | null; invoice_number: string | null; amount_paid: number;
  credited_total: number; balance_due: number; deposits_list: Deposit[]; discounts: Discount[];
};

export type WorklistRow = {
  admission_id: string; patient_id: string; patient_name: string; patient_uhid: string;
  ward: string; bed: string; status: "admitted" | "discharged"; admitted_at: string;
  discharged_at: string | null; invoice_id: string | null; invoice_number: string | null;
  balance_due: number | null;
};

const paise = (n: number) => Math.round(n * 100);
const fromPaise = (p: number) => p / 100;

/** Billable lines only (lines a package covers are shown but not charged). */
export function billable(lines: BillLine[]): BillLine[] {
  return lines.filter((l) => !l.included_in_package);
}

/** Pre-tax amount per category, billable lines only, in category order. */
export function byCategory(lines: BillLine[]): { category: Category; amount: number }[] {
  const sums = new Map<Category, number>();
  for (const l of billable(lines)) sums.set(l.category, (sums.get(l.category) ?? 0) + paise(l.amount));
  return CATEGORIES.filter((c) => sums.has(c)).map((c) => ({ category: c, amount: fromPaise(sums.get(c)!) }));
}

/**
 * What settlement does with the advance: apply up to the bill total, refund
 * the excess, leave the rest due. Mirrors the server (exact in paise).
 */
export function settlementPreview(total: number, advance: number) {
  const t = paise(total);
  const a = Math.max(0, paise(advance));
  const applied = Math.min(t, a);
  return { applied: fromPaise(applied), refund: fromPaise(a - applied), due: fromPaise(t - applied) };
}

/** Why settlement is not possible yet; empty when it is. Keys are i18n keys. */
export function settleBlockers(bill: Bill): string[] {
  const out: string[] = [];
  if (bill.settled) return ["ipdAlreadySettled"];
  if (bill.status !== "discharged") out.push("ipdNeedDischarge");
  if (!bill.configured) out.push("ipdNotConfigured");
  if (bill.unpriced_wards.length) out.push("ipdUnpricedWards");
  if (bill.pending_discounts > 0) out.push("ipdPendingDiscount");
  if (bill.total <= 0) out.push("ipdNothingToBill");
  return out;
}

/** Whole days between two instants, for the length-of-stay display only. */
export function stayHours(admittedAt: string, until: string | null, now = new Date()): number {
  const end = until ? new Date(until) : now;
  return Math.max(0, Math.floor((end.getTime() - new Date(admittedAt).getTime()) / 3_600_000));
}
