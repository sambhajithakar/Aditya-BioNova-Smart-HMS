"use client";

/** Pharmacy sales list (M9.1): newest first, net of returns. */
import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PharmacyTabs } from "@/components/PharmacyTabs";
import { ApiError, PageOf, api } from "@/lib/api";
import { useLang } from "@/lib/lang";
import { SaleRow, rupees } from "@/lib/pharmacyBilling";

function SalesBody() {
  const { t } = useLang();
  const [rows, setRows] = useState<SaleRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<PageOf<SaleRow>>("/pharmacy/sales?limit=100")
      .then((p) => setRows(p.items))
      .catch((err) => setError(err instanceof ApiError ? err.message : String(err)));
  }, []);

  return (
    <main className="page">
      <PharmacyTabs active="/pharmacy/sales" />
      <h1 style={{ marginTop: 0 }}>{t("phSalesTitle")}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {rows && rows.length === 0 && <p className="muted">{t("phNone")}</p>}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table data-testid="sales-table">
            <thead>
              <tr>
                <th scope="col">{t("phInvoice")}</th>
                <th scope="col">{t("phDate")}</th>
                <th scope="col">{t("phCustomer")}</th>
                <th scope="col">{t("phTotal")}</th>
                <th scope="col">{t("phReturned")}</th>
                <th scope="col">{t("phPaid")}</th>
                <th scope="col">{t("phStatus")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td><Link href={`/pharmacy/sales/${r.id}`}>{r.invoice_number}</Link></td>
                  <td>{r.issued_at ? new Date(r.issued_at).toLocaleString() : "—"}</td>
                  <td>{r.customer}</td>
                  <td>{rupees(r.total)}</td>
                  <td>{r.credited_total > 0 ? rupees(r.credited_total) : "—"}</td>
                  <td>{rupees(r.amount_paid)}</td>
                  <td><span className="badge">{r.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}

export default function PharmacySalesPage() {
  return (
    <AppShell active="pharmacy">
      <SalesBody />
    </AppShell>
  );
}
