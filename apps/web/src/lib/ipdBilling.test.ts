import { describe, expect, it } from "vitest";
import { Bill, BillLine, byCategory, settleBlockers, settlementPreview, stayHours } from "./ipdBilling";

const line = (category: BillLine["category"], amount: number, included = false): BillLine => ({
  key: `${category}-${amount}`, category, description: category, quantity: 1, unit_rate: amount,
  gst_rate: 0, amount, tax: 0, included_in_package: included, sac_code: "", charge_id: null,
});

const bill = (over: Partial<Bill> = {}): Bill => ({
  admission_id: "a", patient_id: "p", patient_name: "Synthetic Patient", patient_uhid: "UH-1",
  admitted_at: "2026-03-01T10:00:00Z", discharged_at: "2026-03-03T10:00:00Z", status: "discharged",
  configured: true, bed_days: 2, unpriced_wards: [], lines: [], subtotal: 100, discount: 0,
  tax_total: 0, total: 100, deposits: 0, balance: 100, pending_discounts: 0, package: null,
  settled: false, invoice_id: null, invoice_number: null, amount_paid: 0, credited_total: 0,
  balance_due: 0, deposits_list: [], discounts: [], ...over,
});

describe("ipd billing helpers", () => {
  it("sums billable lines by category, skipping package-covered lines", () => {
    const out = byCategory([line("room", 1500.1), line("room", 1500.2), line("lab", 350),
      line("nursing", 300, true)]);
    expect(out).toEqual([{ category: "room", amount: 3000.3 }, { category: "lab", amount: 350 }]);
  });

  it("previews how settlement uses the advance", () => {
    expect(settlementPreview(4295.1, 3000)).toEqual({ applied: 3000, refund: 0, due: 1295.1 });
    expect(settlementPreview(1500, 20500)).toEqual({ applied: 1500, refund: 19000, due: 0 });
    expect(settlementPreview(0.3, 0.1)).toEqual({ applied: 0.1, refund: 0, due: 0.2 });
  });

  it("lists every reason settlement must wait", () => {
    expect(settleBlockers(bill())).toEqual([]);
    expect(settleBlockers(bill({ status: "admitted", configured: false, unpriced_wards: ["ICU"],
      pending_discounts: 10 }))).toEqual(["ipdNeedDischarge", "ipdNotConfigured",
      "ipdUnpricedWards", "ipdPendingDiscount"]);
    expect(settleBlockers(bill({ settled: true }))).toEqual(["ipdAlreadySettled"]);
    expect(settleBlockers(bill({ total: 0 }))).toEqual(["ipdNothingToBill"]);
  });

  it("measures the stay in whole hours", () => {
    expect(stayHours("2026-03-01T10:00:00Z", "2026-03-02T11:30:00Z")).toBe(25);
    expect(stayHours("2026-03-01T10:00:00Z", null, new Date("2026-03-01T09:00:00Z"))).toBe(0);
  });
});
