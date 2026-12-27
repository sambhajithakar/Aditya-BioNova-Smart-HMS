import { describe, expect, it } from "vitest";
import { billingPreview, describeRange, type LabPanel, type LabPriceRow, type LabRange } from "./labCommercial";

const range = (o: Partial<LabRange>): LabRange => ({
  id: "r", test_id: "t", sex: "any", age_min_years: 0, age_max_years: 150, low: null, high: null,
  critical_low: null, critical_high: null, ref_text: "", is_active: true, ...o,
});
const price = (test_id: string, p: number | null, is_active = true): LabPriceRow => ({
  test_id, code: test_id.toUpperCase(), name: test_id, specimen_type: "blood", unit: "",
  price: p, gst_rate: 0, sac_code: "", is_active,
});

describe("describeRange", () => {
  it("shows sex, age band, limits and critical limits", () => {
    expect(describeRange(range({ sex: "female", age_min_years: 18, age_max_years: 60, low: 0.5,
      high: 1.1, critical_high: 3 }))).toBe("F 18–60 y: 0.5 – 1.1 (crit > 3)");
    expect(describeRange(range({ low: 70 }))).toBe("≥ 70");
    expect(describeRange(range({ ref_text: "non-reactive" }))).toBe("non-reactive");
  });
});

describe("billingPreview", () => {
  const panel: LabPanel = { id: "p", code: "RFT", name: "RFT", price: 300, gst_rate: 0,
    test_ids: ["fbs", "creat"], is_active: true };
  it("bills panels once and other tests at their price", () => {
    const r = billingPreview(["fbs", "creat", "tsh"], [panel],
      [price("fbs", 150), price("creat", 200), price("tsh", 400)]);
    expect(r).toEqual({ unpriced: [], notOnOrder: [], totalBeforeTax: 700 });
  });
  it("lists unpriced tests and panels whose tests are not ordered", () => {
    const r = billingPreview(["fbs", "tsh"], [panel], [price("tsh", null), price("fbs", 1, false)]);
    expect(r.unpriced).toEqual(["tsh"]);
    expect(r.notOnOrder.map((p) => p.code)).toEqual(["RFT"]);
  });
});
