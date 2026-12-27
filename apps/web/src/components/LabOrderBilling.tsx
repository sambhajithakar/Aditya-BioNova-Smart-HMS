"use client";

/**
 * Billing box for one lab order (M9.3): shows the invoice if the order is
 * billed, otherwise lets a user with lab.bill issue it from the organization's
 * prices (optionally as panels). Payment is collected on the Billing page.
 */
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { rupees } from "@/lib/ipdBilling";
import { billingPreview, type LabInvoice, type LabPanel, type LabPriceRow } from "@/lib/labCommercial";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

export function LabOrderBilling({ orderId, testIds, status }: { orderId: string; testIds: string[]; status: string }) {
  const { t } = useLang();
  const can = useCan();
  const canBill = can("lab.bill");
  const [invoice, setInvoice] = useState<LabInvoice | null | undefined>(undefined);
  const [panels, setPanels] = useState<LabPanel[]>([]);
  const [prices, setPrices] = useState<LabPriceRow[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [discount, setDiscount] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setInvoice(await api.get<LabInvoice>(`/lab/orders/${orderId}/invoice`)); }
    catch (e) {
      if (e instanceof ApiError && e.status === 404) setInvoice(null);
      else setError(e instanceof ApiError ? e.message : String(e));
    }
  }, [orderId]);
  useEffect(() => { setChosen([]); setError(null); void load(); }, [load]);
  useEffect(() => {
    if (invoice !== null || !canBill) return;
    void Promise.all([api.get<LabPanel[]>("/lab/panels"), api.get<LabPriceRow[]>("/lab/prices")])
      .then(([p, pr]) => { setPanels(p.filter((x) => x.is_active)); setPrices(pr); })
      .catch(() => undefined);
  }, [invoice, canBill]);

  const usable = panels.filter((p) => p.test_ids.every((id) => testIds.includes(id)));
  const preview = useMemo(() => billingPreview(testIds, usable.filter((p) => chosen.includes(p.id)), prices),
    [testIds, usable, chosen, prices]);

  if (invoice === undefined) return null;
  return (
    <div className="card" style={{ marginTop: "1rem" }} data-testid="lab-order-billing">
      <h4 style={{ marginTop: 0 }}>{t("labBilling")}</h4>
      {error && <p className="error" role="alert">{error}</p>}
      {invoice ? (
        <p>{t("labInvoice")}: <strong>{invoice.invoice_number}</strong> · {rupees(invoice.total)} · {invoice.status}
          {invoice.status !== "paid" && <> — <Link href="/billing">{t("labCollectPayment")}</Link></>}</p>
      ) : canBill && status !== "cancelled" ? (
        <>
          {usable.length > 0 && (
            <fieldset style={{ border: 0, padding: 0 }}>
              <legend>{t("labUsePanels")}</legend>
              {usable.map((p) => (
                <label key={p.id} style={{ marginRight: "1rem" }}>
                  <input type="checkbox" checked={chosen.includes(p.id)}
                    onChange={(e) => setChosen(e.target.checked ? [...chosen, p.id] : chosen.filter((x) => x !== p.id))} />
                  {" "}{p.name} ({rupees(p.price)})
                </label>))}
            </fieldset>)}
          {preview.unpriced.length > 0 && (
            <p className="error">{t("labNotPriced")}: {preview.unpriced.length} — <Link href="/lab/pricing">{t("labTabPricing")}</Link></p>)}
          <div className="row" style={{ gap: "0.5rem", alignItems: "flex-end" }}>
            <div className="field"><label htmlFor={`lb-disc-${orderId}`}>{t("labDiscount")}</label>
              <input id={`lb-disc-${orderId}`} inputMode="decimal" value={discount}
                onChange={(e) => setDiscount(e.target.value)} style={{ width: "7rem" }} /></div>
            <span>{rupees(preview.totalBeforeTax)}</span>
            <button type="button" disabled={preview.unpriced.length > 0} onClick={async () => {
              setError(null);
              try {
                const body = { panel_ids: [...chosen].sort(), discount: Number(discount || 0) };
                const inv = await api.post<LabInvoice>(`/lab/orders/${orderId}/invoice`, body,
                  `lab-bill-${orderId}-${body.panel_ids.join(".")}-${body.discount}`);
                setInvoice(inv);
              } catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
            }}>{t("labBillOrder")}</button>
          </div>
        </>
      ) : null}
      <p style={{ marginBottom: 0 }}><Link href={`/print/lab/${orderId}`} target="_blank">{t("labPrintReport")}</Link></p>
    </div>
  );
}
