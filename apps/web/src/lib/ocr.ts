/** Paper-document OCR (M9.9) as served by /ai/ocr. Draft text only; a clinician reviews. */
export type OcrExtraction = {
  id: string;
  patient_id: string;
  encounter_id: string | null;
  title: string;
  languages: string[];
  status: "pending_review" | "accepted" | "discarded";
  engine: string;
  mean_confidence: number | null;
  word_count: number;
  draft_text: string;
  low_confidence_words: string[];
  reviewed_text: string | null;
  image_sha256: string;
  image_bytes: number;
  edit_ratio: number | null;
  discard_reason: string;
  created_at: string;
};

export const MAX_OCR_BYTES = 6 * 1024 * 1024;
export const OCR_LANGS: [string, string][] = [["en", "English"], ["mr", "मराठी"], ["hi", "हिन्दी"]];

/** Below 75 the reviewer is warned to read very carefully or type by hand. */
export function confidenceLevel(c: number | null): "low" | "ok" | null {
  if (c === null) return null;
  return c < 75 ? "low" : "ok";
}

/** Base64 of the file's bytes, without the data-URL prefix. */
export async function fileToBase64(file: Blob): Promise<string> {
  return bytesToBase64(new Uint8Array(await file.arrayBuffer()));
}

export function bytesToBase64(bytes: Uint8Array): string {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}
