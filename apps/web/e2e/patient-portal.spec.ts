/**
 * M9.8 live E2E with synthetic data: a patient signs in to the portal with a
 * one-time code (read from the development outbox — no real SMS), books and
 * cancels an appointment and reads a signed certificate; staff open the
 * waiting-room display and the profit report.
 */
import { randomInt } from "node:crypto";
import { expect, test } from "@playwright/test";

const API = process.env.E2E_API_URL || "http://127.0.0.1:8100";

test("patient portal, queue display and profit report", async ({ page, request }) => {
  const stamp = `${Date.now().toString(36)}${randomInt(10_000)}`;
  const slug = `portal-${stamp}`;
  const email = `owner.${stamp}@portal-hospital.example.com`;
  const password = `E2e-Pass-${stamp}!`;
  const reg = await request.post(`${API}/api/v1/auth/register`, { data: {
    organization_name: `Portal E2E ${stamp}`, organization_slug: slug,
    full_name: `Dr Portal ${stamp}`, email, password } });
  expect(reg.status(), await reg.text()).toBe(201);
  const h = { Authorization: `Bearer ${(await reg.json()).tokens.access_token}` };
  const call = async (method: "post" | "put", p: string, data: unknown, want: number) => {
    const r = await request[method](`${API}/api/v1${p}`, { headers: h, data });
    expect(r.status(), await r.text()).toBe(want);
    return r.json();
  };
  const branch = await call("post", "/branches", { name: "Main Hospital", code: "MAIN" }, 201);
  await call("put", `/setup/branches/${branch.id}/working-hours`, { sessions: [0, 1, 2, 3, 4, 5, 6].map(
    (d) => ({ weekday: d, opens_at: "09:00", closes_at: "13:00" })) }, 200);
  const phone = `95${String(randomInt(1e8)).padStart(8, "0")}`;
  const patient = await call("post", "/patients", { full_name: `Synthetic Portal Patient ${stamp}`, phone,
    gender: "female", date_of_birth: "1990-03-03", allow_duplicates: true }, 201);
  const cert = await call("post", "/documents", { patient_id: patient.id, kind: "fitness_certificate",
    content: { fit_from: "2026-12-27", fit_for: "Resume office work" } }, 201);
  await call("post", `/documents/${cert.id}/sign`, { registration_number: "MMC-E2E-1" }, 200);
  await call("post", "/opd/queue", { patient_id: patient.id, branch_id: branch.id }, 201);

  // --- patient side ---------------------------------------------------------------
  await page.goto(`/portal/${slug}`);
  await expect(page.locator(".brand")).toHaveText(`Portal E2E ${stamp}`);
  await page.getByLabel("Mobile number").fill(phone);
  await page.getByRole("button", { name: "Send code" }).click();
  await expect(page.getByRole("status")).toContainText("a code has been sent");
  const outbox = await (await request.get(`${API}/api/v1/dev/outbox?limit=50`)).json();
  const sms = outbox.find((m: { to: string; body: string }) => m.to === phone);
  const code = /^(\d{6})/.exec(sms.body)![1];
  await page.getByLabel("6-digit code").fill(code);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByLabel("Patient")).toContainText(`Synthetic Portal Patient ${stamp}`);

  const tomorrow = new Date(Date.now() + 864e5).toISOString().slice(0, 10);
  await page.getByLabel("Date").fill(tomorrow);
  const slots = page.getByTestId("pt-slots");
  await slots.getByRole("button").first().click();
  await expect(page.getByText("Appointment booked")).toBeVisible();
  const appts = page.getByTestId("pt-appointments");
  await expect(appts).toContainText("Booked");
  await appts.getByRole("button", { name: "Cancel" }).click();
  await expect(appts).toContainText("Cancelled");

  await page.getByRole("tab", { name: "Certificates & summaries" }).click();
  await expect(page.getByText("Resume office work")).toBeVisible();
  await expect(page.getByText(/Fitness certificate/i)).toBeVisible();
  await page.getByRole("tab", { name: "Prescriptions" }).click();
  await expect(page.getByText("Nothing here yet.")).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Mobile number")).toBeVisible();

  // --- staff side ------------------------------------------------------------------
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dashboard/);
  await page.goto(`/queue/display?branch=${branch.id}`);
  const disp = page.getByTestId("queue-display");
  await expect(disp).toContainText("Main Hospital");
  await expect(disp).toContainText("SP");          // initials
  await expect(disp).not.toContainText("Synthetic"); // never the full name
  await page.goto("/reports");
  await page.getByRole("link", { name: "Doctor performance & profit report" }).click();
  await expect(page.getByTestId("ra-profit")).toContainText("Net profit");
  await expect(page.getByTestId("ra-doctors")).toBeVisible();
});
