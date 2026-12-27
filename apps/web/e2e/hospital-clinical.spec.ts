/**
 * M9.4/M9.5 live E2E with synthetic data: an unidentified emergency arrival is
 * registered, triaged, recorded as a medico-legal case and referred; a theatre case
 * goes through the WHO checklist, operative note and completion; the nursing chart
 * records a medication order and dose, intake/output with the balance, and a care plan.
 */
import { randomInt } from "node:crypto";
import { expect, test } from "@playwright/test";

const API = process.env.E2E_API_URL || "http://127.0.0.1:8100";

test("hospital clinical: emergency MLC, theatre checklist, nursing chart", async ({ page, request }) => {
  const stamp = `${Date.now().toString(36)}${randomInt(10_000)}`;
  const email = `hosp.${stamp}@demo-hospital.example.com`;
  const password = `E2e-Pass-${stamp}!`;
  const reg = await request.post(`${API}/api/v1/auth/register`, { data: {
    organization_name: `Hospital E2E ${stamp}`, organization_slug: `hosp-${stamp}`,
    full_name: `Dr Hosp ${stamp}`, email, password } });
  expect(reg.status(), await reg.text()).toBe(201);
  const h = { Authorization: `Bearer ${(await reg.json()).tokens.access_token}` };
  const post = async (p: string, data: unknown, want = 201) => {
    const r = await request.post(`${API}/api/v1${p}`, { headers: h, data });
    expect(r.status(), await r.text()).toBe(want);
    return r.json();
  };
  const branch = await post("/branches", { name: "Main Hospital", code: "MAIN" });
  const patient = await post("/patients", {
    full_name: `Synthetic Surgical Patient ${stamp}`, phone: `98${String(randomInt(1e8)).padStart(8, "0")}`,
    gender: "female", date_of_birth: "1980-06-01", allow_duplicates: true });
  const ward = await post("/ipd/wards", { branch_id: branch.id, name: "Surgical", code: "SW" });
  const bed = await post("/ipd/beds", { ward_id: ward.id, label: "SW-1" });
  const adm = await post("/ipd/admissions", { patient_id: patient.id, ward_id: ward.id, bed_id: bed.id,
    reason: "Elective surgery (synthetic)" });
  const room = await post("/ot/rooms", { branch_id: branch.id, code: "OT1", name: "Theatre 1" });
  const start = new Date(Date.now() + 30 * 60000);
  const booking = await post("/ot/bookings", { room_id: room.id, patient_id: patient.id, admission_id: adm.id,
    procedure_name: "Synthetic appendicectomy", surgeon_name: "Dr Synthetic", anaesthesia_type: "spinal",
    scheduled_start: start.toISOString(), scheduled_end: new Date(start.getTime() + 3600000).toISOString() });

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dashboard/);

  // --- emergency -------------------------------------------------------------------
  await page.goto("/er");
  await page.locator("#er-label").fill(`Unknown male ${stamp}`);
  await page.locator("#er-mode").selectOption("ambulance");
  await page.locator("#er-cc").fill("Road traffic accident");
  await page.getByRole("button", { name: "Register arrival" }).click();
  const visit = page.getByTestId("er-visit");
  await expect(visit).toContainText("ER-000001");
  await expect(visit).toContainText("not triaged");
  await page.locator("#tr-level").selectOption("2");
  await page.locator("#vit-spo2").fill("91");
  await page.locator("#vit-pulse").fill("122");
  await visit.getByRole("button", { name: "Record triage" }).click();
  await expect(visit.getByTestId("triage-badge")).toHaveText("2 — Emergent");
  await expect(page.getByTestId("er-board")).toContainText(`Unknown male ${stamp}`);
  await visit.getByRole("button", { name: "In treatment" }).click();
  await expect(visit).toContainText("Status: In treatment");
  await page.locator("#mlc-no").fill("MLC/E2E/1");
  await page.locator("#mlc-ps").fill("Synthetic PS");
  await page.locator("#mlc-d").fill("RTA brought by ambulance; police informed (synthetic)");
  await visit.getByRole("button", { name: "Record medico-legal case (MLC)" }).click();
  await expect(visit).toContainText("MLC number: MLC/E2E/1");
  await page.locator("#disp").selectOption("referred");
  await page.locator("#disp-note").fill("Referred to district trauma centre");
  await visit.getByRole("button", { name: "Close visit" }).click();
  await expect(visit).toContainText("This visit is closed.");
  await expect(page.getByTestId("er-timeline")).toContainText("medico-legal case recorded");
  await page.getByRole("button", { name: "MLC register" }).click();
  await expect(page.getByTestId("mlc-register")).toContainText("MLC/E2E/1");

  // --- operation theatre --------------------------------------------------------------
  await page.goto("/ot");
  const today = new Date(start.getTime() - start.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  await page.locator("#ot-day").fill(today);
  const row = page.getByTestId("ot-schedule").getByRole("row", { name: /Synthetic appendicectomy/ });
  await row.getByRole("button", { name: "Open" }).click();
  const card = page.getByTestId("ot-booking");
  await expect(card).toContainText("Scheduled");
  const tickAll = async () => {
    const boxes = page.getByTestId("ot-checklist").getByRole("checkbox");
    for (let i = 0; i < (await boxes.count()); i += 1) await boxes.nth(i).check();
  };
  const record = card.getByRole("button", { name: "Record this phase" });
  await expect(record).toBeDisabled();
  await tickAll();
  await record.click();
  await expect(page.getByTestId("ot-checklist")).toContainText("Time out");
  await tickAll();
  await record.click();
  await card.getByRole("button", { name: "Start case" }).click();
  await expect(card).toContainText("In progress");
  await tickAll();
  await record.click();
  await page.locator("#ot-ntext").fill("Synthetic operative note: appendix removed, haemostasis secured.");
  await card.getByRole("button", { name: "Save note (cannot be edited)" }).click();
  await expect(card).toContainText("Synthetic operative note");
  await card.getByRole("button", { name: "Complete case" }).click();
  await expect(card).toContainText("Completed");
  expect(booking.id).toBeTruthy();

  // --- nursing chart --------------------------------------------------------------------
  await page.goto(`/ipd/nursing?admission=${adm.id}`);
  await page.locator("#mo-drug").fill("Paracetamol 1 g");
  await page.locator("#mo-dose").fill("1 g");
  await page.locator("#mo-route").selectOption("iv");
  await page.locator("#mo-freq").fill("every 6 hours");
  await page.getByRole("button", { name: "Add order" }).click();
  const mar = page.getByTestId("mar");
  await expect(mar).toContainText("Paracetamol 1 g");
  await mar.getByRole("button", { name: "Record" }).click();
  await expect(mar).toContainText("1 ×");
  await page.locator("#io-ml").fill("500");
  await page.getByRole("button", { name: "Add entry" }).click();
  await expect(page.getByTestId("io-day")).toContainText("Intake 500 ml");
  await page.locator("#io-kind").selectOption("output");
  await page.locator("#io-route").selectOption("urine");
  await page.locator("#io-ml").fill("200");
  await page.getByRole("button", { name: "Add entry" }).click();
  await expect(page.getByTestId("io-day")).toContainText("Balance +300 ml");
  await page.locator("#cp-problem").fill("Post-operative pain");
  await page.locator("#cp-goal").fill("Pain score under 3");
  await page.locator("#cp-interventions").fill("Assess 4-hourly; prescribed analgesia");
  await page.getByRole("button", { name: "Add care plan" }).click();
  await expect(page.getByTestId("care-plans")).toContainText("Post-operative pain");
});
