/** M9.3 lab commercial types and small pure helpers. */
export type LabPriceRow = {
  test_id: string; code: string; name: string; specimen_type: string; unit: string;
  price: number | null; gst_rate: number; sac_code: string; is_active: boolean;
};
export type LabPanel = {
  id: string; code: string; name: string; price: number; gst_rate: number;
  test_ids: string[]; is_active: boolean;
};
export type LabRange = {
  id: string; test_id: string; sex: "any" | "male" | "female"; age_min_years: number;
  age_max_years: number; low: number | null; high: number | null;
  critical_low: number | null; critical_high: number | null; ref_text: string; is_active: boolean;
};
export type LabInvoice = {
  order_id: string; invoice_id: string; invoice_number: string; total: number; status: string;
};
export type CriticalRow = {
  result_id: string; order_id: string; patient_id: string; patient_name: string; uhid: string;
  test_code: string; test_name: string; value_text: string; value_numeric: number | null;
  unit: string; reference_range: string; status: string; created_at: string;
  acknowledged_at: string | null; acknowledged_by: string | null; communicated_to: string;
};
export type LabAnalytics = {
  date_from: string; date_to: string; orders: number; orders_by_status: Record<string, number>;
  top_tests: { code: string; name: string; count: number }[]; released_results: number;
  median_tat_hours: number | null; critical_results: number; critical_unacknowledged: number;
  lab_invoices: number; lab_revenue: number;
};

/** Text for a range row, e.g. "F 18–60 y: 0.5 – 1.1 (crit < 0.2)". */
export function describeRange(r: LabRange): string {
  const who = r.sex === "any" ? "" : r.sex === "male" ? "M " : "F ";
  const ages = r.age_min_years === 0 && r.age_max_years >= 150 ? ""
    : `${r.age_min_years}–${r.age_max_years} y: `;
  let limits = r.ref_text;
  if (!limits) {
    if (r.low != null && r.high != null) limits = `${r.low} – ${r.high}`;
    else if (r.low != null) limits = `≥ ${r.low}`;
    else if (r.high != null) limits = `≤ ${r.high}`;
  }
  const crit = [r.critical_low != null ? `< ${r.critical_low}` : "",
    r.critical_high != null ? `> ${r.critical_high}` : ""].filter(Boolean).join(", ");
  return `${who}${ages}${limits}${crit ? ` (crit ${crit})` : ""}`.trim();
}

/** Which ordered tests a set of panels covers, and the tests left unpriced. */
export function billingPreview(testIds: string[], panels: LabPanel[], prices: LabPriceRow[]) {
  const covered = new Set(panels.flatMap((p) => p.test_ids));
  const priceBy = new Map(prices.filter((p) => p.is_active && p.price != null)
    .map((p) => [p.test_id, p.price as number]));
  const unpriced = testIds.filter((t) => !covered.has(t) && !priceBy.has(t));
  const notOnOrder = panels.filter((p) => p.test_ids.some((t) => !testIds.includes(t)));
  const total = panels.reduce((s, p) => s + p.price, 0)
    + testIds.filter((t) => !covered.has(t)).reduce((s, t) => s + (priceBy.get(t) ?? 0), 0);
  return { unpriced, notOnOrder, totalBeforeTax: Math.round(total * 100) / 100 };
}
