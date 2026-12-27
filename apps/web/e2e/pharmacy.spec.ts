/**
 * M9.1 live E2E: pharmacy counter sale with a GST tax invoice, A4 and 80 mm
 * print, a return with a credit note and refund, and the reports, all against
 * a real API and PostgreSQL. Synthetic data only; the clinic is registered by
 * the test, and its stock arrives through a goods receipt (GRN).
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

test("pharmacy: GRN stock, walk-in GST sale, printed invoice, return with credit note, reports", async ({
  page,
  request,
}) => {
  const stamp = `${Date.now().toString(36)}${randomInt(10_000)}`;
  const email = `pharma.${stamp}@demo-clinic.example.com`;
  const password = `E2e-Pass-${stamp}!`;
  const reg = await request.post(`${API}/api/v1/auth/register`, {
    data: {
      organization_name: `Pharmacy E2E ${stamp}`,
      organization_slug: `ph-${stamp}`,
      full_name: `Dr Pharma ${stamp}`,
      email,
      password,
    },
  });
  expect(reg.status(), await reg.text()).toBe(201);
  const api = await apiAs(request, (await reg.json()).tokens.access_token);

  // setup through the API: branch with GSTIN, product tax data, supplier, GRN
  const branch = await api.send("post", "/branches",
    { name: "Main Pharmacy", code: "MAIN", gstin: "27AAAPL1234C1Z5" }, 201);
  const drugs = await api.get("/prescriptions/drugs?q=Paracetamol&limit=20");
  const para = drugs.find((d: { generic_name: string }) => d.generic_name.startsWith("Paracetamol"));
  await api.send("put", `/pharmacy/products/${para.id}`,
    { hsn_code: "3004", gst_rate: 12, schedule: "otc", reorder_level: 5 });
  const sup = await api.send("post", "/pharmacy/suppliers", { name: "Synthetic Distributors" }, 201);
  const barcode = `89${String(randomInt(1e9)).padStart(11, "0")}`;
  const expiry = new Date(Date.now() + 400 * 86_400_000).toISOString().slice(0, 10);
  await api.send("post", "/pharmacy/grns", {
    branch_id: branch.id, supplier_id: sup.id, supplier_invoice_no: "SUP-1",
    items: [{ drug_id: para.id, batch_number: `E2E-${stamp}`, expiry_date: expiry, quantity: 100,
      purchase_rate: 1, gst_rate: 12, mrp: 2.24, selling_price: 2.24, barcode }],
  }, 201);

  // the counter: walk-in customer, scan the barcode, pay by UPI
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/dashboard/);
  await page.goto("/pharmacy/sale");
  await expect(page.getByTestId("pharmacy-tabs")).toBeVisible();
  await page.getByLabel("Branch").selectOption(branch.id);
  await page.getByLabel("Customer name").fill("Walk-in Ramesh");
  await page.getByLabel("Scan a barcode or type a batch number").fill(barcode);
  await page.getByLabel("Scan a barcode or type a batch number").press("Enter");
  const lines = page.getByTestId("sale-lines");
  await expect(lines).toContainText("Paracetamol");
  await lines.getByLabel("Qty").fill("10");
  await expect(page.getByTestId("sale-estimate")).toContainText("₹22.40");
  await page.getByLabel("Payments").selectOption("upi");
  await page.getByTestId("pay-amount-0").fill("22.40");
  await page.getByTestId("sale-submit").click();
  const done = page.getByTestId("sale-done");
  await expect(done).toContainText(/Bill .+ saved/);
  await expect(done).toContainText("₹22.40");
  await expect(done).toContainText("₹2.40"); // GST inside the inclusive price

  // printed tax invoice: A4 and 80 mm
  const saleHref = await done.getByRole("link", { name: "Open" }).getAttribute("href");
  const saleId = saleHref!.split("/").pop()!;
  await page.goto(`/print/pharmacy/${saleId}?paper=a4`);
  const inv = page.getByTestId("pharmacy-invoice");
  await expect(inv).toContainText("TAX INVOICE");
  await expect(inv).toContainText("GSTIN 27AAAPL1234C1Z5");
  await expect(inv).toContainText("3004");
  await expect(inv).toContainText(`E2E-${stamp}`);
  await expect(inv).toContainText("Walk-in Ramesh");
  await expect(inv).toContainText("₹20.00"); // taxable value
  await expect(inv).toContainText("Draft invoice format");
  await page.goto(`/print/pharmacy/${saleId}?paper=80mm`);
  await expect(page.locator("main.paper-80mm")).toContainText("₹22.40");

  // return 4 units: credit note and UPI refund
  await page.goto(`/pharmacy/sales/${saleId}`);
  const line = page.getByTestId("sale-detail-lines");
  await line.getByRole("spinbutton").fill("4");
  await page.getByLabel("Reason").fill("Customer returned unopened strips");
  await page.getByTestId("return-submit").click();
  await expect(page.getByTestId("sale-notice")).toContainText(/Credit note CN-\d+ created; refunded ₹8.96/);
  await expect(page.getByTestId("credit-notes")).toContainText("₹8.96");
  await expect(page.getByTestId("sale-totals")).toContainText("₹13.44"); // net after return

  // reports reflect the sale net of the return
  await page.goto("/pharmacy/reports");
  const report = page.getByTestId("report-sales");
  await expect(report).toContainText("₹22.40");
  await expect(report).toContainText("₹13.44");
  await expect(page.getByTestId("report-hsn")).toContainText("3004");
});
