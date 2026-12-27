/**
 * M9.9 live E2E: a doctor photographs a synthetic outside lab report, the local
 * OCR engine reads it, the doctor corrects the draft against the paper and
 * accepts it. Synthetic rendered image only (apps/api/tests/fixtures/ocr).
 */
import { randomInt } from "node:crypto";
import path from "node:path";
import { expect, test } from "@playwright/test";

const API = process.env.E2E_API_URL || "http://127.0.0.1:8100";
const FIXTURE = path.resolve(__dirname, "../../api/tests/fixtures/ocr/en_lab_1.png");

test("paper lab report is read locally and accepted only after review", async ({ page, request }) => {
  const stamp = `${Date.now().toString(36)}${randomInt(10_000)}`;
  const email = `owner.${stamp}@ocr-clinic.example.com`;
  const password = `E2e-Pass-${stamp}!`;
  const reg = await request.post(`${API}/api/v1/auth/register`, { data: {
    organization_name: `OCR E2E ${stamp}`, organization_slug: `ocr-${stamp}`,
    full_name: `Dr OCR ${stamp}`, email, password } });
  expect(reg.status(), await reg.text()).toBe(201);
  const h = { Authorization: `Bearer ${(await reg.json()).tokens.access_token}` };
  const name = `Synthetic OCR Patient ${stamp}`;
  const pr = await request.post(`${API}/api/v1/patients`, { headers: h, data: {
    full_name: name, gender: "male", date_of_birth: "1980-01-01", allow_duplicates: true } });
  expect(pr.status(), await pr.text()).toBe(201);
  const patient = await pr.json();

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await page.goto("/ai/ocr");
  await page.getByRole("button", { name: "Switch it on" }).click();

  await page.locator("#oc-patient-q").fill(name);
  await expect(page.locator(`#oc-patient option[value="${patient.id}"]`)).toHaveCount(1);
  await page.locator("#oc-patient").selectOption(patient.id);
  await page.locator("#oc-title").fill("Outside lab report");
  await page.locator("#oc-file").setInputFiles(FIXTURE);
  await page.getByRole("button", { name: "Read text" }).click();

  const draft = page.locator("#oc-text");
  await expect(draft).toHaveValue(/Haemoglobin 13\.2 g\/dL/, { timeout: 30_000 });
  const accept = page.getByRole("button", { name: "Accept into the patient's record" });
  await expect(accept).toBeDisabled(); // review confirmation is required
  await draft.fill((await draft.inputValue()).replace("118 mg/dL", "118 mg/dL (high)"));
  await page.getByLabel("I compared this text with the paper document and corrected it").check();
  await accept.click();
  await expect(page.getByText("Documents read for this patient")).toBeVisible();
  await expect(page.locator("pre").first()).toContainText("118 mg/dL (high)");
});
