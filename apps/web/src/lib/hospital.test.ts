import { describe, expect, it } from "vitest";
import { allConfirmed, isClosed, minutesSince, OT_CHECKLIST, signedMl, triageColour, vitalsPayload } from "./hospital";

describe("hospital helpers", () => {
  it("builds the vitals payload from form strings, skipping blanks and junk", () => {
    expect(vitalsPayload({ bp_systolic: "120", pulse: " 88 ", spo2: "", gcs: "abc" }))
      .toEqual({ bp_systolic: 120, pulse: 88 });
  });
  it("requires every checklist item before a phase can be recorded", () => {
    const all = Object.fromEntries(OT_CHECKLIST.sign_in.map((k) => [k, true]));
    expect(allConfirmed("sign_in", all)).toBe(true);
    expect(allConfirmed("sign_in", { ...all, consent_signed: false })).toBe(false);
    expect(allConfirmed("unknown", {})).toBe(true);
  });
  it("classifies visits and formats values", () => {
    expect(isClosed({ status: "referred" })).toBe(true);
    expect(isClosed({ status: "observation" })).toBe(false);
    expect(triageColour(1)).not.toBe(triageColour(null));
    expect(signedMl(550)).toBe("+550 ml");
    expect(signedMl(-20)).toBe("-20 ml");
    expect(minutesSince("2026-01-01T10:00:00Z", new Date("2026-01-01T10:45:30Z"))).toBe(45);
  });
});

import { DOC_FIELDS, docMissing } from "./hospital";

describe("document helpers", () => {
  it("lists required fields that are still empty", () => {
    expect(docMissing("sick_leave_certificate", { diagnosis: "x", rest_from: " " })).toEqual(["rest_from", "rest_to"]);
    expect(docMissing("referral_letter", { referred_to: "a", urgency: "urgent", reason: "b", clinical_summary: "c" }))
      .toEqual([]);
    expect(Object.keys(DOC_FIELDS)).toHaveLength(4);
  });
});
