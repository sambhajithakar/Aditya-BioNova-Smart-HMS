import { describe, expect, it } from "vitest";
import { bytesToBase64, confidenceLevel } from "./ocr";

describe("ocr helpers", () => {
  it("flags low engine confidence", () => {
    expect(confidenceLevel(null)).toBeNull();
    expect(confidenceLevel(60)).toBe("low");
    expect(confidenceLevel(91.5)).toBe("ok");
  });
  it("encodes file bytes as plain base64", () => {
    expect(bytesToBase64(new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0, 255]))).toBe("iVBORwD/");
    expect(bytesToBase64(new Uint8Array(70000).fill(65)).length).toBe(93336);
  });
});
