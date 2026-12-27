import { describe, expect, it } from "vitest";
import {
  Sale,
  SaleLine,
  daysToExpiry,
  estimateTotal,
  netTotal,
  returnable,
  rupees,
} from "./pharmacyBilling";

describe("pharmacy billing helpers", () => {
  it("formats rupees with Indian grouping", () => {
    expect(rupees(123456.5)).toBe("₹1,23,456.50");
    expect(rupees(2.24)).toBe("₹2.24");
  });

  it("estimates a bill and refuses to guess an unpriced line", () => {
    expect(estimateTotal([{ quantity: 10, unitPrice: 2.24 }], 2)).toBe(20.4);
    expect(estimateTotal([{ quantity: 1, unitPrice: 5 }], 9)).toBe(0);
    expect(estimateTotal([{ quantity: 1, unitPrice: null }], 0)).toBeNull();
  });

  it("returnable units and the net total after credit notes", () => {
    const line = { quantity: 9, returned_quantity: 4 } as SaleLine;
    expect(returnable(line)).toBe(5);
    const sale = { invoice: { total: 33.6, credited_total: 8.96 } } as Sale;
    expect(netTotal(sale)).toBe(24.64);
  });

  it("days to expiry", () => {
    const today = new Date(2026, 11, 27);
    expect(daysToExpiry("2026-12-27", today)).toBe(0);
    expect(daysToExpiry("2027-01-26", today)).toBe(30);
    expect(daysToExpiry("2026-12-20", today)).toBe(-7);
  });
});
