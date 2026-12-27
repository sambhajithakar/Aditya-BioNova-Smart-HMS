/**
 * M9.2 live E2E: the owner sets the bed-day rule and a tariff in the UI, a
 * stay collects charges and an advance, discharge, settlement into the final
 * IPD invoice, and the printed bill, all against a real API and PostgreSQL.
 * Synthetic data only; the hospital is registered by the test. No price is
 * built in: every rate below is typed by the test as the "owner".
 */
import { randomInt } from "node:crypto";
import { expect, test, type APIRequestContext } from "@playwright/test";

const API = process.env.E2E_API_URL || "http://127.0.0.1:8100";

async function apiAs(request: APIRequestContext, token: string) {
  const h = { Authorization: `Bearer ${token}` };
  return {
    get: async (p: string) => {
      const r = await request.get(`${API}/api/v1${p}`, { headers: h });
      expect(r.status(), await r.text()).toBe(200);
      return r.json();
    },
    send: async (method: "post" | "put", p: string, data: unknown, want = 200) => {
      const r = await request[method](`${API}/api/v1${p}`, { headers: h, data });
      expect(r.status(), await r.text()).toBe(want);
      return r.json();
    },
  };
}

test("ipd billing: owner rules and tariff, charges, advance, settlement, printed final bill", async ({
  page,
  request,
}) => {
  const stamp = `${Date.now().toString(36)}${randomInt(10_000)}`;
  const email = `ipd.${stamp}@demo-hospital.example.com`;
  const password = `E2e-Pass-${stamp}!`;
  const reg = await request.post(`${API}/api/v1/auth/register`, {
    data: {
      organization_name: `IPD E2E ${stamp}`,
      organization_slug: `ipd-${stamp}`,
      full_name: `Dr Ward ${stamp}`,
      email,
      password,
    },
  });
  expect(reg.status(), await reg.text()).toBe(201);
  const api = await apiAs(request, (await reg.json()).tokens.access_token);

  // set-up through the API: a branch, a ward with a bed, a patient admitted
  const branch = await api.send("post", "/branches", { name: "Main Hospital", code: "MAIN" }, 201);
  const ward = await api.send("post", "/ipd/wards",
    { branch_id: branch.id, name: "General Ward", code: "GEN", ward_type: "general" }, 201);
  const bed = await api.send("post", "/ipd/beds", { ward_id: ward.id, label: "G-01" }, 201);
  const patient = await api.send("post", "/patients", {
    full_name: `Synthetic Inpatient ${stamp}`, phone: `98${String(randomInt(1e8)).padStart(8, "0")}`,
    gender: "female", date_of_birth: "1980-05-01", address: "Synthetic village",
    allow_duplicates: true,
  }, 201);
  const adm = await api.send("post", "/ipd/admissions",
    { patient_id: patient.id, ward_id: ward.id, bed_id: bed.id, reason: "Observation" }, 201);

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dashboard/);

  // the running bill before the owner has set a rule: no bed charge
  await page.goto(`/ipd/billing/${adm.id}`);
  await expect(page.getByRole("status").filter({ hasText: "The owner has not set the bed-day rule yet" })).toBeVisible();
  await expect(page.getByTestId("ipd-bed-days")).toHaveText("0");

  // the owner's rules and tariff, typed in the UI
  await page.goto("/ipd/tariff");
  await expect(page.getByTestId("ipd-tabs")).toBeVisible();
  await page.getByLabel("Bed-day rule").selectOption("calendar_day");
  await page.getByLabel("Highest discount allowed (% of the bill)").fill("10");
  await page.getByTestId("ipd-save-rules").click();
  await expect(page.getByText("Saved.")).toBeVisible();

  const addTariff = async (code: string, name: string, category: string, rate: string) => {
    await page.getByLabel("Code", { exact: true }).first().fill(code);
    await page.getByLabel("Name", { exact: true }).first().fill(name);
    await page.locator("#tf-cat").selectOption(category);
    await page.locator("#tf-rate").fill(rate);
    await page.getByTestId("ipd-add-tariff").click();
    await expect(page.getByTestId("ipd-tariff")).toContainText(code);
  };
  await addTariff("RM-GEN", "General ward bed", "room", "1200");
  await addTariff("DV-CON", "Consultant visit", "doctor_visit", "400");
  await page.getByLabel("Room tariff General Ward").selectOption({ label: "General ward bed · ₹1,200.00" });
  await expect(page.getByText("Saved.")).toBeVisible();

  // charges and an advance on the stay
  await page.goto(`/ipd/billing/${adm.id}`);
  await expect(page.getByTestId("ipd-bed-days")).toHaveText("1");
  await page.getByLabel("Choose a tariff item").selectOption({ label: "Consultant visit · ₹400.00 per visit" });
  await page.locator("#ch-qty").fill("2");
  await page.getByRole("button", { name: "Post", exact: true }).first().click();
  const lines = page.getByTestId("ipd-bill-lines");
  await expect(lines).toContainText("Consultant visit");
  await expect(page.getByTestId("ipd-total")).toHaveText("₹2,000.00"); // 1 day × 1200 + 2 × 400
  await page.locator("#dep-amt").fill("1500");
  await page.locator("#dep-m").selectOption("cash");
  await page.getByRole("button", { name: "Take advance" }).click();
  await expect(page.getByTestId("ipd-deposits")).toContainText("ADV-000001");
  await expect(page.getByTestId("ipd-settlement")).toContainText("Discharge the patient before settlement.");

  // discharge (clinical step, through the API) and settle in the UI
  await api.send("post", `/ipd/admissions/${adm.id}/discharge`,
    { outcome: "recovered", summary: "Stable at discharge; review in one week." });
  await page.reload();
  await expect(page.getByTestId("ipd-settlement")).toContainText("Left to pay: ₹500.00");
  await page.locator("#pay-amt").fill("500");
  await page.locator("#pay-m").selectOption("upi");
  await page.getByTestId("ipd-settle").click();
  await expect(page.getByTestId("ipd-settled")).toContainText("INV-000001");

  const bill = await api.get(`/ipd/admissions/${adm.id}/bill`);
  expect(bill.settled).toBe(true);
  expect(bill.total).toBe(2000);
  expect(bill.balance_due).toBe(0);

  // the printed final bill
  await page.goto(`/print/ipd/${adm.id}`);
  const sheet = page.getByTestId("ipd-bill-print");
  await expect(sheet).toContainText("INPATIENT FINAL BILL");
  await expect(sheet).toContainText("INV-000001");
  await expect(sheet).toContainText("Consultant visit");
  await expect(sheet).toContainText("Draft bill format");

  // reports
  await page.goto("/ipd/reports");
  await expect(page.getByTestId("ipd-revenue")).toContainText("₹2,000.00");
});
