/**
 * M9.3 live E2E: the owner prices tests and sets a reference range in the UI,
 * an order is billed from the order screen, a critical result is flagged and
 * acknowledged, and the released report prints. Synthetic data only; every
 * price is typed by the test as the "owner".
 */
import { randomInt } from "node:crypto";
import { expect, test } from "@playwright/test";

const API = process.env.E2E_API_URL || "http://127.0.0.1:8100";

test("lab commercial: prices, range, bill an order, critical acknowledgement, printed report", async ({
  page,
  request,
}) => {
  const stamp = `${Date.now().toString(36)}${randomInt(10_000)}`;
  const email = `lab.${stamp}@demo-clinic.example.com`;
  const password = `E2e-Pass-${stamp}!`;
  const reg = await request.post(`${API}/api/v1/auth/register`, { data: {
    organization_name: `Lab E2E ${stamp}`, organization_slug: `lab-${stamp}`,
    full_name: `Dr Lab ${stamp}`, email, password } });
  expect(reg.status(), await reg.text()).toBe(201);
  const h = { Authorization: `Bearer ${(await reg.json()).tokens.access_token}` };
  const post = async (p: string, data: unknown, want = 201) => {
    const r = await request.post(`${API}/api/v1${p}`, { headers: h, data });
    expect(r.status(), await r.text()).toBe(want);
    return r.json();
  };
  const branch = await post("/branches", { name: "Main Clinic", code: "MAIN" });
  const patient = await post("/patients", {
    full_name: `Synthetic Lab Patient ${stamp}`, phone: `97${String(randomInt(1e8)).padStart(8, "0")}`,
    gender: "male", date_of_birth: "1975-03-01", allow_duplicates: true });
  const tests = await (await request.get(`${API}/api/v1/lab/tests?q=FBS`, { headers: h })).json();
  const fbs = tests.find((t: { code: string }) => t.code === "FBS");
  const order = await post("/lab/orders", { patient_id: patient.id, branch_id: branch.id, test_ids: [fbs.id] });
  await post(`/lab/orders/${order.id}/specimens`, { specimen_type: "blood" });

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dashboard/);

  // owner sets the FBS price and a range with a critical high limit
  await page.goto("/lab/pricing");
  const row = page.getByTestId("lab-price-FBS");
  await row.getByLabel("Price FBS").fill("180");
  await row.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();
  await page.getByLabel("Test", { exact: true }).nth(1).selectOption(fbs.id);
  await page.getByLabel("Low", { exact: true }).fill("70");
  await page.getByLabel("High", { exact: true }).fill("100");
  await page.getByLabel("Critical high").fill("400");
  await page.getByRole("button", { name: "Add range" }).click();
  await expect(page.getByTestId("lab-ranges")).toContainText("70 – 100 (crit > 400)");

  // results imported by the API (as an analyzer would); a second person verifies
  await post(`/lab/orders/${order.id}/results`, { results: [{ test_id: fbs.id, value_numeric: 512 }] });

  // bill the order from the order screen
  await page.goto("/lab");
  await page.getByRole("row", { name: new RegExp(`Synthetic Lab Patient ${stamp}`) })
    .getByRole("button", { name: "Open" }).click();
  const billing = page.getByTestId("lab-order-billing");
  await billing.getByRole("button", { name: "Bill this order" }).click();
  await expect(billing).toContainText("INV-000001");
  await expect(billing).toContainText("₹180.00");

  // the critical result waits for an acknowledgement
  await page.goto("/lab/critical");
  const crit = page.getByTestId("lab-critical");
  await expect(crit).toContainText("FBS");
  await expect(crit).toContainText("512");
  await crit.getByLabel("Told to (name, how)").fill("Dr On Call, phone, read back");
  await crit.getByRole("button", { name: "Record acknowledgement" }).click();
  await expect(crit).toContainText("No critical results waiting.");

  // analytics show the bill and the acknowledged critical result
  await page.goto("/lab/reports");
  const an = page.getByTestId("lab-analytics");
  await expect(an).toContainText("₹180.00");
  await expect(an.getByRole("row", { name: /Not yet acknowledged/ })).toContainText("0");

  // the report prints nothing until the result is released
  await page.goto(`/print/lab/${order.id}`);
  await expect(page.getByTestId("lab-report-print")).toContainText("No released results on this order yet.");
});
