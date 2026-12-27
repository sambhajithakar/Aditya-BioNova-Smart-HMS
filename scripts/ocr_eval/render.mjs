// Renders the synthetic OCR evaluation documents (samples.json) to PNG with
// Chromium (correct Devanagari shaping). Output: apps/api/tests/fixtures/ocr/
// Usage: node scripts/ocr_eval/render.mjs   (needs the preinstalled Playwright)
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "..", "..", "apps", "api", "tests", "fixtures", "ocr");
mkdirSync(out, { recursive: true });
const { samples } = JSON.parse(readFileSync(join(here, "samples.json"), "utf8"));
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1100, height: 600 }, deviceScaleFactor: 1 });
for (const s of samples) {
  // "noise": slight rotation, grey background and blur, like a phone photo
  const noise = s.noise ? "transform:rotate(-1.2deg);filter:blur(0.6px);" : "";
  const bg = s.noise ? "#e9e6df" : "#ffffff";
  await page.setContent(`<html><body style="margin:0;background:${bg}">
    <div id="d" style="display:inline-block;padding:40px 48px;font-family:'${s.font}';
      font-size:${s.size}px;line-height:1.55;color:#111;${noise}">
      ${s.lines.map((l) => `<div>${esc(l)}</div>`).join("")}</div></body></html>`);
  await page.locator("#d").screenshot({ path: join(out, `${s.id}.png`) });
  writeFileSync(join(out, `${s.id}.txt`), s.lines.join("\n") + "\n");
  writeFileSync(join(out, `${s.id}.lang`), s.lang.join(",") + "\n");
}
await browser.close();
console.log(`rendered ${samples.length} samples to ${out}`);
