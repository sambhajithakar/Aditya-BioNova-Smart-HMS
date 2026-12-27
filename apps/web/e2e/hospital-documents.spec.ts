/**
 * M9.6 live E2E with synthetic data: a sick-leave certificate is drafted, signed with a
 * registration number and printed; an insurance claim goes from pre-auth to settlement;
 * an ambulance trip is dispatched and completed; an ICU flowsheet row is recorded.
 */
import { randomInt } from "node:crypto";
import { expect, test } from "@playwright/test";

const API = process.env.E2E_API_URL || "http://127.0.0.1:8100";

test("hospital documents: certificate, TPA claim, ambulance trip, ICU row", async ({ page, request }) => {
  const stamp = `${Date.now().toString(36)}${randomInt(10_000)}`;
  const email = `docs.${stamp}@demo-hospital.example.com`;
  const password = `E2e-Pass-${stamp}!`;
  const reg = await request.post(`${API}/api/v1/auth/register`, { data: {
    organization_name: `Docs E2E ${stamp}`, organization_slug: `docs-${stamp}`,
    full_name: `Dr Docs ${stamp}`, email, password } });
  expect(reg.status(), await reg.text()).toBe(201);
  const h = { Authorization: `Bearer ${(await reg.json()).tokens.access_token}` };
  const post = async (p: string, data: unknown, want = 201) => {
    const r = await request.post(`${API}/api/v1${p}`, { headers: h, data });
    expect(r.status(), await r.text()).toBe(want);
    return r.json();
  };
  const branch = await post("/branches", { name: "Main Hospital", code: "MAIN" });
  const name = `Synthetic Docs Patient ${stamp}`;
  const patient = await post("/patients", { full_name: name, phone: `96${String(randomInt(1e8)).padStart(8, "0")}`,
    gender: "male", date_of_birth: "1970-02-02", allow_duplicates: true });
  const ward = await post("/ipd/wards", { branch_id: branch.id, name: "ICU", code: "ICU", ward_type: "icu" });
  const bed = await post("/ipd/beds", { ward_id: ward.id, label: "ICU-1" });
  const adm = await post("/ipd/admissions", { patient_id: patient.id, ward_id: ward.id, bed_id: bed.id,
    reason: "Sepsis (synthetic)" });
  await post("/tpa/payers", { name: "Synthetic Health TPA", kind: "tpa" });

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dashboard/);

  const pickPatient = async (id: string) => {
    await page.locator(`#${id}-q`).fill(name);
    await expect(page.locator(`#${id} option[value="${patient.id}"]`)).toHaveCount(1);
    await page.locator(`#${id}`).selectOption(patient.id);
  };

  // --- certificate -----------------------------------------------------------------
  await page.goto("/documents");
  await pickPatient("doc-patient");
  await page.locator("#doc-kind").selectOption("sick_leave_certificate");
  await page.getByRole("button", { name: "New draft" }).click();
  const editor = page.getByTestId("doc-editor");
  await expect(editor).toContainText("DOC-000001");
  await page.locator("#df-diagnosis").fill("Acute viral fever");
  await page.locator("#df-rest_from").fill("2026-12-27");
  await page.locator("#df-rest_to").fill("2026-12-29");
  await page.locator("#doc-reg").fill("MMC-2026-0001");
  await editor.getByRole("button", { name: "Sign document" }).click();
  await expect(editor).toContainText("Signed by");
  await expect(editor).toContainText("MMC-2026-0001");
  await expect(page.locator("#df-diagnosis")).toBeDisabled();
  const docId = (await (await request.get(`${API}/api/v1/documents?patient_id=${patient.id}`, { headers: h })).json())[0].id;
  await page.goto(`/print/document/${docId}`);
  const sheet = page.getByTestId("document-print");
  await expect(sheet).toContainText("MEDICAL CERTIFICATE (SICK LEAVE)");
  await expect(sheet).toContainText("Acute viral fever");
  await expect(sheet).toContainText("MMC-2026-0001");
  await expect(sheet).not.toContainText("DRAFT — NOT VALID");

  // --- insurance / TPA ---------------------------------------------------------------
  await page.goto("/tpa");
  await pickPatient("tpa-patient");
  await page.locator("#pl-payer").selectOption({ label: "Synthetic Health TPA" });
  await page.locator("#pl-no").fill(`POL-${stamp}`);
  await page.getByRole("button", { name: "Add policy" }).click();
  await expect(page.getByText(`POL-${stamp}`).first()).toBeVisible();
  await page.locator("#oc-pol").selectOption({ index: 1 });
  await page.locator("#oc-adm").selectOption(adm.id);
  await page.locator("#oc-est").fill("50000");
  await page.getByRole("button", { name: "Open claim for admission" }).click();
  const claim = page.getByTestId("claim-detail");
  await expect(claim).toContainText("CLM-000001");
  const step = async (to: string, amount?: string, note?: string) => {
    await page.locator("#cl-to").selectOption(to);
    if (amount !== undefined) await page.locator("#cl-amt").fill(amount);
    if (note !== undefined) await page.locator("#cl-note").fill(note);
    await claim.getByRole("button", { name: "Record" }).click();
  };
  await step("preauth_requested");
  await expect(claim).toContainText("Pre-auth requested");
  await step("preauth_approved", "40000", "Approved");
  await expect(claim).toContainText("₹40,000.00");
  await step("claim_submitted", "45000");
  await step("settled", "42000", "UTR synthetic");
  await expect(claim).toContainText("Settled");
  await expect(claim).toContainText("₹3,000.00");  // deduction derived

  // --- ambulance --------------------------------------------------------------------
  await page.goto("/ambulance");
  await page.locator("#av-no").fill("MH 12 XY 9999");
  await page.getByRole("button", { name: "Add vehicle" }).click();
  await expect(page.getByTestId("amb-vehicles")).toContainText("MH12XY9999");
  await page.locator("#tr-pick").fill("Village bus stand (synthetic)");
  await page.getByRole("button", { name: "Request a trip" }).click();
  const trips = page.getByTestId("amb-trips");
  await expect(trips).toContainText("AMB-000001");
  await trips.getByLabel("Vehicles").selectOption({ label: "MH12XY9999" });
  await trips.getByLabel("Odometer").fill("5000");
  await trips.getByRole("button", { name: "Dispatch" }).click();
  await expect(trips).toContainText("Dispatched");
  await expect(page.getByTestId("amb-vehicles")).toContainText("On trip");
  await trips.getByLabel("Odometer").fill("5012");
  await trips.getByRole("button", { name: "Complete" }).click();
  await expect(trips).toContainText("12 km");
  await expect(page.getByTestId("amb-vehicles")).toContainText("Available");

  // --- ICU flowsheet ------------------------------------------------------------------
  await page.goto(`/ipd/nursing?admission=${adm.id}`);
  const icu = page.getByTestId("icu-sheet");
  await page.locator("#icu-map_mmhg").fill("64");
  await page.locator("#icu-spo2").fill("93");
  await page.locator("#icu-mode").fill("SIMV");
  await page.locator("#icu-fio2_pct").fill("50");
  await icu.getByRole("button", { name: "Add row" }).click();
  await expect(icu.getByRole("row").nth(1)).toContainText("SIMV");
  await expect(icu.getByRole("row").nth(1)).toContainText("64");
});
