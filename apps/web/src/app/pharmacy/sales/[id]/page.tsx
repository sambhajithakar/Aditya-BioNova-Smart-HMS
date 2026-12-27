"use client";

/**
 * One pharmacy sale (M9.1): the tax-invoice figures, its credit notes, and
 * returns. A return issues an immutable credit note; restocked units go back
 * to their batch (expired or recalled batches are never restocked) and any
 * overpayment is refunded. Cancelling credits everything that is left.
 */
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PharmacyTabs } from "@/components/PharmacyTabs";
import { ApiError, api } from "@/lib/api";
import { useIdempotencyKey, useInFlight } from "@/lib/idempotency";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";
import { Sale, netTotal, returnable, rupees } from "@/lib/pharmacyBilling";

type Ret = { qty: string; restock: boolean };

function SaleDetailBody() {
  const { t } = useLang();
  const can = useCan();
  const params = useParams<{ id: string }>();
  const id = params?.id ?? "";
  const retKey = useIdempotencyKey();
  const cancelKey = useIdempotencyKey();
  const { busy, run } = useInFlight();
  const [sale, setSale] = useState<Sale | null>(null);
  const [ret, setRet] = useState<Record<string, Ret>>({});
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setSale(await api.get<Sale>(`/pharmacy/sales/${id}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [id]);

  useEffect(() => { if (id) void load(); }, [id, load]);

  const canSell = can("pharmacy.sell");
  const open = sale && sale.invoice.status !== "void"
    && sale.lines.some((l) => returnable(l) > 0);

  async function doReturn() {
    setError(null);
    setNotice(null);
    if (reason.trim().length < 3) return setError(t("phReasonRequired"));
    const items = Object.entries(ret)
      .filter(([, r]) => Number(r.qty) > 0)
      .map(([invoice_item_id, r]) => ({ invoice_item_id, quantity: Number(r.qty), restock: r.restock }));
    if (items.length === 0) return;
    await run(async () => {
      try {
        const out = await retKey.run((k) =>
          api.post<Sale>(`/pharmacy/sales/${id}/returns`, { items, reason: reason.trim() }, k));
        const cn = out.credit_notes[out.credit_notes.length - 1];
        setSale(out);
        setRet({});
        setReason("");
        if (cn) setNotice(t("phReturnDone").replace("{number}", cn.cn_number)
          .replace("{amount}", rupees(cn.refunded_amount)));
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  async function doCancel() {
    setError(null);
    if (reason.trim().length < 3) return setError(t("phReasonRequired"));
    await run(async () => {
      try {
        setSale(await cancelKey.run((k) =>
          api.post<Sale>(`/pharmacy/sales/${id}/cancel`, { reason: reason.trim() }, k)));
        setReason("");
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  if (!sale) {
    return (
      <main className="page">
        <PharmacyTabs active="/pharmacy/sales" />
        {error ? <p className="error" role="alert">{error}</p> : <p className="muted">…</p>}
      </main>
    );
  }
  const inv = sale.invoice;

  return (
    <main className="page">
      <PharmacyTabs active="/pharmacy/sales" />
      <h1 style={{ marginTop: 0 }}>{inv.invoice_number}</h1>
      <p>
        {sale.patient_uhid && <>{sale.patient_uhid} · </>}{sale.patient_name}
        {" · "}{inv.issued_at ? new Date(inv.issued_at).toLocaleString() : ""}
        {" · "}<span className="badge">{inv.status}</span>
      </p>
      <div className="row" style={{ gap: "0.5rem" }}>
        <Link className="secondary" href={`/print/pharmacy/${inv.id}?paper=a4`} target="_blank">
          {t("phPrintA4")}
        </Link>
        <Link className="secondary" href={`/print/pharmacy/${inv.id}?paper=80mm`} target="_blank">
          {t("phPrint80")}
        </Link>
      </div>
      {error && <p className="error" role="alert" data-testid="sale-error">{error}</p>}
      {notice && <p className="notice" role="status" data-testid="sale-notice">{notice}</p>}

      <section className="card" style={{ marginTop: "1rem" }}>
        <div className="table-wrap">
          <table data-testid="sale-detail-lines">
            <thead>
              <tr>
                <th scope="col">{t("phDrug")}</th>
                <th scope="col">{t("phHsn")}</th>
                <th scope="col">{t("phBatch")}</th>
                <th scope="col">{t("phQty")}</th>
                <th scope="col">{t("phPrice")}</th>
                <th scope="col">{t("phTaxable")}</th>
                <th scope="col">{t("phGst")}</th>
                <th scope="col">{t("phAmount")}</th>
                {open && canSell && <th scope="col">{t("phReturnQty")}</th>}
                {open && canSell && <th scope="col">{t("phRestock")}</th>}
              </tr>
            </thead>
            <tbody>
              {sale.lines.map((l) => {
                const left = returnable(l);
                const r = ret[l.invoice_item_id] ?? { qty: "", restock: true };
                return (
                  <tr key={l.invoice_item_id}>
                    <td>{l.generic_name}</td>
                    <td>{l.hsn_code || "—"}</td>
                    <td>{l.batch_number}{l.expiry_date && <> · {l.expiry_date}</>}</td>
                    <td>
                      {l.quantity}
                      {l.returned_quantity > 0 && <span className="muted"> (−{l.returned_quantity})</span>}
                    </td>
                    <td>{rupees(l.unit_price)}</td>
                    <td>{rupees(l.taxable)}</td>
                    <td>{l.gst_rate}% · {rupees(l.cgst + l.sgst)}</td>
                    <td>{rupees(l.line_total)}</td>
                    {open && canSell && (
                      <td>
                        {left > 0 && (
                          <input type="number" min={0} max={left} style={{ width: "4.5rem" }}
                            aria-label={`${t("phReturnQty")} ${l.generic_name}`} value={r.qty}
                            data-testid={`return-qty-${l.invoice_item_id}`}
                            onChange={(e) => setRet((prev) => ({ ...prev,
                              [l.invoice_item_id]: { ...r, qty: e.target.value } }))} />
                        )}
                      </td>
                    )}
                    {open && canSell && (
                      <td>
                        {left > 0 && (
                          <input type="checkbox" checked={r.restock}
                            aria-label={`${t("phRestock")} ${l.generic_name}`}
                            onChange={(e) => setRet((prev) => ({ ...prev,
                              [l.invoice_item_id]: { ...r, restock: e.target.checked } }))} />
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p data-testid="sale-totals">
          {t("phTotal")} <strong>{rupees(inv.total)}</strong>
          {inv.discount > 0 && <> · {t("phDiscount")} {rupees(inv.discount)}</>}
          {" · "}{t("phGst")} {rupees(inv.tax_total)}
          {inv.credited_total > 0 && <> · {t("phReturned")} {rupees(inv.credited_total)}
            {" · "}{t("phNet")} {rupees(netTotal(sale))}</>}
          {" · "}{t("phPaid")} {rupees(inv.amount_paid)}
          {sale.balance_due > 0 && <> · {t("phBalance")} {rupees(sale.balance_due)}</>}
        </p>
      </section>

      {canSell && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2 style={{ marginTop: 0 }}>{t("phReturnTitle")}</h2>
          {!open ? <p className="muted">{t("phNothingReturnable")}</p> : (
            <>
              <div className="field">
                <label htmlFor="ret-reason">{t("phReason")}</label>
                <input id="ret-reason" value={reason} maxLength={300}
                  onChange={(e) => setReason(e.target.value)} />
              </div>
              <div className="row" style={{ gap: "0.5rem" }}>
                <button type="button" disabled={busy} onClick={() => void doReturn()}
                  data-testid="return-submit">{t("phReturnBtn")}</button>
                <button type="button" className="danger" disabled={busy}
                  onClick={() => void doCancel()} data-testid="cancel-sale">
                  {t("phCancelSale")}
                </button>
              </div>
            </>
          )}
        </section>
      )}

      {sale.credit_notes.length > 0 && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2 style={{ marginTop: 0 }}>{t("phCreditNotes")}</h2>
          <ul data-testid="credit-notes">
            {sale.credit_notes.map((cn) => (
              <li key={cn.id}>
                <strong>{cn.cn_number}</strong> · {new Date(cn.created_at).toLocaleString()} ·{" "}
                {rupees(cn.total)} · {t("phRefunded")} {rupees(cn.refunded_amount)}
                {cn.refund_method && <> ({t(`phMethod_${cn.refund_method}`)})</>} · {cn.reason}
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

export default function PharmacySaleDetailPage() {
  return (
    <AppShell active="pharmacy">
      <SaleDetailBody />
    </AppShell>
  );
}
