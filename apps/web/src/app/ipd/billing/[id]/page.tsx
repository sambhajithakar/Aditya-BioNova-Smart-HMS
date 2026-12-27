"use client";

/**
 * One stay's bill (M9.2): the running bill computed by the server (bed days
 * from the owner's rule, posted charges, package, approved discounts, GST),
 * posting charges (tariff, ad-hoc, lab orders, ward dispenses), advances,
 * discount requests, discharge settlement into one frozen IPD invoice, and
 * credit notes afterwards. Every figure shown comes from the server.
 */
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { IpdTabs } from "@/components/IpdTabs";
import { ApiError, api } from "@/lib/api";
import { useIdempotencyKey, useInFlight } from "@/lib/idempotency";
import {
  Bill, GST_RATES, PAY_METHODS, POSTABLE, Package, PayMethod, Tariff, byCategory, rupees,
  settleBlockers, settlementPreview, stayHours,
} from "@/lib/ipdBilling";
import { useLang } from "@/lib/lang";
import { useCan, useMe } from "@/lib/me";

type LabOrder = { id: string; status: string; created_at: string; items: { test_id: string }[] };
type Dispense = { id: string; created_at: string; items: { quantity: number }[] };
type Page<T> = { items: T[] };

function BillBody() {
  const { t } = useLang();
  const can = useCan();
  const myId = useMe()?.user.id;
  const canCharge = can("ipd.charge");
  const canBill = can("ipd.billing");
  const canApprove = can("ipd.discount_approve");
  const canLab = can("lab.read");
  const canPharmacy = can("pharmacy.read");
  const params = useParams<{ id: string }>();
  const id = params?.id ?? "";
  const [bill, setBill] = useState<Bill | null>(null);
  const [tariff, setTariff] = useState<Tariff[]>([]);
  const [packages, setPackages] = useState<Package[]>([]);
  const [labOrders, setLabOrders] = useState<LabOrder[]>([]);
  const [dispenses, setDispenses] = useState<Dispense[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const { busy, run } = useInFlight();
  const chargeKey = useIdempotencyKey();
  const depositKey = useIdempotencyKey();
  const settleKey = useIdempotencyKey();

  // forms
  const [mode, setMode] = useState<"tariff" | "adhoc">("tariff");
  const [tariffId, setTariffId] = useState("");
  const [qty, setQty] = useState("1");
  const [note, setNote] = useState("");
  const [adhoc, setAdhoc] = useState({ category: "consumable", description: "", unit_rate: "",
    gst_rate: "0" });
  const [labId, setLabId] = useState("");
  const [dispenseId, setDispenseId] = useState("");
  const [packageId, setPackageId] = useState("");
  const [deposit, setDeposit] = useState({ amount: "", method: "cash" as PayMethod, reference: "" });
  const [disc, setDisc] = useState({ amount: "", reason: "" });
  const [payNow, setPayNow] = useState({ amount: "", method: "cash" as PayMethod });
  const [cn, setCn] = useState({ amount: "", reason: "" });

  const load = useCallback(async () => {
    if (!id) return;
    setError(null);
    try {
      const b = await api.get<Bill>(`/ipd/admissions/${id}/bill`);
      setBill(b);
      const [tf, pk] = await Promise.all([
        api.get<Tariff[]>("/ipd/tariff"), api.get<Package[]>("/ipd/packages")]);
      setTariff(tf.filter((x) => x.category !== "room"));
      setPackages(pk);
      const since = new Date(b.admitted_at).getTime();
      if (canLab) {
        const lo = await api.get<Page<LabOrder>>(`/lab/orders?patient_id=${b.patient_id}&limit=100`);
        setLabOrders(lo.items.filter((o) => new Date(o.created_at).getTime() >= since
          && o.status !== "cancelled"));
      }
      if (canPharmacy) {
        const ds = await api.get<Page<Dispense>>(`/pharmacy/dispenses?patient_id=${b.patient_id}&limit=100`);
        setDispenses(ds.items.filter((d) => new Date(d.created_at).getTime() >= since));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, [id, canLab, canPharmacy]);

  useEffect(() => { void load(); }, [load]);

  async function act(fn: () => Promise<unknown>, done?: string) {
    setError(null); setNotice(null);
    await run(async () => {
      try {
        await fn();
        if (done) setNotice(done);
        await load();
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  if (!bill) {
    return <main className="page"><IpdTabs active="/ipd/billing" />{error
      ? <p className="error" role="alert">{error}</p> : <p>…</p>}</main>;
  }

  const open = !bill.settled;
  const blockers = settleBlockers(bill);
  const preview = settlementPreview(bill.total, bill.deposits);
  const fill = (s: string, vars: Record<string, string | number>) =>
    Object.entries(vars).reduce((acc, [k, v]) => acc.replace(`{${k}}`, String(v)), s);

  return (
    <main className="page">
      <IpdTabs active="/ipd/billing" />
      <h1 style={{ marginTop: 0 }}>
        {bill.settled ? t("ipdFinalBill") : t("ipdRunningBill")}: {bill.patient_uhid} — {bill.patient_name}
      </h1>
      <p>
        {t(`ipdStatus_${bill.status}`)} · {t("ipdAdmitted")} {new Date(bill.admitted_at).toLocaleString("en-IN")}
        {bill.discharged_at && <> · {t("ipdDischarged")} {new Date(bill.discharged_at).toLocaleString("en-IN")}</>}
        {" · "}{t("ipdStay")} {fill(t("ipdHours"), { n: stayHours(bill.admitted_at, bill.discharged_at) })}
        {" · "}{t("ipdBedDays")}: <strong data-testid="ipd-bed-days">{bill.bed_days}</strong>
      </p>
      {bill.settled && (
        <p className="notice" data-testid="ipd-settled">
          {fill(t("ipdSettled"), { number: bill.invoice_number ?? "" })}{" "}
          <Link href={`/print/ipd/${bill.admission_id}`} target="_blank">{t("ipdPrintBill")}</Link>
        </p>
      )}
      {!bill.configured && <p className="notice" role="status">{t("ipdNotConfigured")}</p>}
      {bill.unpriced_wards.length > 0 && (
        <p className="notice" role="status">{t("ipdUnpricedWards")} {bill.unpriced_wards.join(", ")}</p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      <section className="card">
        <table data-testid="ipd-bill-lines">
          <thead>
            <tr>
              <th scope="col">{t("ipdCategory")}</th><th scope="col">{t("ipdDescription")}</th>
              <th scope="col">{t("ipdQty")}</th><th scope="col">{t("ipdRate")}</th>
              <th scope="col">{t("ipdGst")}</th><th scope="col">{t("ipdAmount")}</th><th scope="col" />
            </tr>
          </thead>
          <tbody>
            {bill.lines.map((l) => (
              <tr key={l.key} style={l.included_in_package ? { opacity: 0.6 } : undefined}>
                <td>{t(`ipdCat_${l.category}`)}</td>
                <td>{l.description}{l.included_in_package && <> <span className="badge">{t("ipdIncluded")}</span></>}</td>
                <td>{l.quantity}</td>
                <td>{rupees(l.unit_rate)}</td>
                <td>{l.gst_rate}%</td>
                <td>{rupees(l.amount)}</td>
                <td>
                  {open && canCharge && l.charge_id && (
                    <button type="button" className="secondary" disabled={busy} onClick={() => {
                      const reason = window.prompt(t("ipdVoidReason"));
                      if (reason) void act(() => api.post(`/ipd/charges/${l.charge_id}/void`, { reason }));
                    }}>{t("ipdVoid")}</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ textAlign: "right", marginTop: "0.5rem" }} data-testid="ipd-bill-totals">
          {byCategory(bill.lines).map((c) => (
            <div key={c.category}><small>{t(`ipdCat_${c.category}`)}: {rupees(c.amount)}</small></div>
          ))}
          <div>{t("ipdSubtotal")}: {rupees(bill.subtotal)}</div>
          {bill.discount > 0 && <div>{t("ipdDiscount")}: −{rupees(bill.discount)}</div>}
          <div>{t("ipdTax")}: {rupees(bill.tax_total)}</div>
          <div><strong>{t("ipdTotal")}: <span data-testid="ipd-total">{rupees(bill.total)}</span></strong></div>
          {bill.settled ? (
            <>
              <div>{t("ipdPaid")}: {rupees(bill.amount_paid)}</div>
              {bill.credited_total > 0 && <div>{t("ipdCredited")}: −{rupees(bill.credited_total)}</div>}
              <div><strong>{t("ipdBalanceDue")}: {rupees(bill.balance_due)}</strong></div>
            </>
          ) : (
            <>
              <div>{t("ipdAdvance")}: {rupees(bill.deposits)}</div>
              <div><strong>{bill.balance >= 0 ? t("ipdBalance") : t("ipdRefundDue")}: {rupees(Math.abs(bill.balance))}</strong></div>
            </>
          )}
        </div>
      </section>

      {open && canCharge && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h3 style={{ marginTop: 0 }}>{t("ipdPostCharge")}</h3>
          <div className="row" role="group" style={{ gap: "0.5rem" }}>
            <button type="button" className={mode === "tariff" ? "" : "secondary"}
              aria-pressed={mode === "tariff"} onClick={() => setMode("tariff")}>{t("ipdFromTariff")}</button>
            <button type="button" className={mode === "adhoc" ? "" : "secondary"}
              aria-pressed={mode === "adhoc"} onClick={() => setMode("adhoc")}>{t("ipdAdHoc")}</button>
          </div>
          <div className="row" style={{ gap: "0.75rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            {mode === "tariff" ? (
              <div className="field">
                <label htmlFor="ch-tariff">{t("ipdChooseTariff")}</label>
                <select id="ch-tariff" value={tariffId} onChange={(e) => setTariffId(e.target.value)}>
                  <option value="">—</option>
                  {tariff.map((x) => (
                    <option key={x.id} value={x.id}>{x.name} · {rupees(x.rate)} {t(`ipdUnit_${x.unit}`)}</option>
                  ))}
                </select>
              </div>
            ) : (
              <>
                <div className="field">
                  <label htmlFor="ch-cat">{t("ipdCategory")}</label>
                  <select id="ch-cat" value={adhoc.category}
                    onChange={(e) => setAdhoc({ ...adhoc, category: e.target.value })}>
                    {POSTABLE.map((c) => <option key={c} value={c}>{t(`ipdCat_${c}`)}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="ch-desc">{t("ipdDescription")}</label>
                  <input id="ch-desc" value={adhoc.description}
                    onChange={(e) => setAdhoc({ ...adhoc, description: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="ch-rate">{t("ipdRate")}</label>
                  <input id="ch-rate" inputMode="decimal" value={adhoc.unit_rate}
                    onChange={(e) => setAdhoc({ ...adhoc, unit_rate: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="ch-gst">{t("ipdGst")}</label>
                  <select id="ch-gst" value={adhoc.gst_rate}
                    onChange={(e) => setAdhoc({ ...adhoc, gst_rate: e.target.value })}>
                    {GST_RATES.map((g) => <option key={g} value={g}>{g}%</option>)}
                  </select>
                </div>
              </>
            )}
            <div className="field">
              <label htmlFor="ch-qty">{t("ipdQty")}</label>
              <input id="ch-qty" inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)}
                style={{ width: "5rem" }} />
            </div>
            {mode === "tariff" && (
              <div className="field">
                <label htmlFor="ch-note">{t("ipdNote")}</label>
                <input id="ch-note" value={note} maxLength={120} onChange={(e) => setNote(e.target.value)} />
              </div>
            )}
            <button type="button" disabled={busy || (mode === "tariff" ? !tariffId : !adhoc.description || !adhoc.unit_rate)}
              onClick={() => act(async () => {
                const body = mode === "tariff"
                  ? { tariff_item_id: tariffId, quantity: Number(qty), note }
                  : { category: adhoc.category, description: adhoc.description,
                    unit_rate: Number(adhoc.unit_rate), gst_rate: Number(adhoc.gst_rate), quantity: Number(qty) };
                await chargeKey.run((k) => api.post(`/ipd/admissions/${id}/charges`, body, k));
                setQty("1"); setNote(""); setAdhoc({ ...adhoc, description: "", unit_rate: "" });
              })}>{t("ipdPost")}</button>
          </div>

          {(canLab || canPharmacy) && (
            <div className="row" style={{ gap: "0.75rem", flexWrap: "wrap", alignItems: "flex-end", marginTop: "0.75rem" }}>
              {canLab && (
                <>
                  <div className="field">
                    <label htmlFor="ch-lab">{t("ipdPostLab")}</label>
                    <select id="ch-lab" value={labId} onChange={(e) => setLabId(e.target.value)}>
                      <option value="">{t("ipdChooseOrder")}</option>
                      {labOrders.map((o) => (
                        <option key={o.id} value={o.id}>
                          {new Date(o.created_at).toLocaleString("en-IN")} · {o.items.length} · {o.status}
                        </option>
                      ))}
                    </select>
                  </div>
                  <button type="button" className="secondary" disabled={busy || !labId}
                    onClick={() => act(async () => {
                      const r = await api.post<{ posted: unknown[]; skipped: number }>(
                        `/ipd/admissions/${id}/charges/from-lab`, { lab_order_id: labId });
                      setNotice(fill(t("ipdPosted"), { n: r.posted.length, skipped: r.skipped }));
                    })}>{t("ipdPost")}</button>
                </>
              )}
              {canPharmacy && (
                <>
                  <div className="field">
                    <label htmlFor="ch-disp">{t("ipdPostPharmacy")}</label>
                    <select id="ch-disp" value={dispenseId} onChange={(e) => setDispenseId(e.target.value)}>
                      <option value="">{t("ipdChooseDispense")}</option>
                      {dispenses.map((d) => (
                        <option key={d.id} value={d.id}>
                          {new Date(d.created_at).toLocaleString("en-IN")} · {d.items.length}
                        </option>
                      ))}
                    </select>
                  </div>
                  <button type="button" className="secondary" disabled={busy || !dispenseId}
                    onClick={() => act(async () => {
                      const r = await api.post<{ posted: unknown[]; skipped: number }>(
                        `/ipd/admissions/${id}/charges/from-pharmacy`, { dispense_id: dispenseId });
                      setNotice(fill(t("ipdPosted"), { n: r.posted.length, skipped: r.skipped }));
                    })}>{t("ipdPost")}</button>
                </>
              )}
            </div>
          )}
        </section>
      )}

      {canBill && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h3 style={{ marginTop: 0 }}>{t("ipdPackage")}</h3>
          {bill.package ? (
            <p>
              <strong>{bill.package}</strong>{" "}
              {open && (
                <button type="button" className="secondary" disabled={busy} onClick={() => {
                  const reason = window.prompt(t("ipdVoidReason"));
                  if (reason) void act(() => api.post(`/ipd/admissions/${id}/package/void`, { reason }));
                }}>{t("ipdRemovePackage")}</button>
              )}
            </p>
          ) : <p>{t("ipdNoPackage")}</p>}
          {open && !bill.package && packages.length > 0 && (
            <div className="row" style={{ gap: "0.75rem", alignItems: "flex-end" }}>
              <div className="field">
                <label htmlFor="pkg">{t("ipdPackage")}</label>
                <select id="pkg" value={packageId} onChange={(e) => setPackageId(e.target.value)}>
                  <option value="">—</option>
                  {packages.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} · {rupees(p.price)} · {p.covered_categories.map((c) => t(`ipdCat_${c}`)).join(", ")}
                    </option>
                  ))}
                </select>
              </div>
              <button type="button" disabled={busy || !packageId}
                onClick={() => act(() => api.post(`/ipd/admissions/${id}/package`, { package_id: packageId }))}>
                {t("ipdApplyPackage")}
              </button>
            </div>
          )}
        </section>
      )}

      <div className="row" style={{ gap: "1rem", alignItems: "flex-start", flexWrap: "wrap", marginTop: "1rem" }}>
        <section className="card" style={{ flex: "1 1 22rem" }}>
          <h3 style={{ marginTop: 0 }}>{t("ipdAdvances")}</h3>
          {bill.deposits_list.length > 0 && (
            <table data-testid="ipd-deposits">
              <thead><tr><th scope="col">{t("ipdReceipt")}</th><th scope="col">{t("ipdMethod")}</th>
                <th scope="col">{t("ipdAmount")}</th></tr></thead>
              <tbody>
                {bill.deposits_list.map((d) => (
                  <tr key={d.id}>
                    <td>{d.receipt_number} · {t(`ipdKind_${d.kind}`)}</td>
                    <td>{d.method.toUpperCase()}{d.reference ? ` · ${d.reference}` : ""}</td>
                    <td>{d.kind === "refund" ? "−" : ""}{rupees(d.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {open && canBill && (
            <>
              <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
                <div className="field">
                  <label htmlFor="dep-amt">{t("ipdAmount")}</label>
                  <input id="dep-amt" inputMode="decimal" value={deposit.amount} style={{ width: "7rem" }}
                    onChange={(e) => setDeposit({ ...deposit, amount: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="dep-m">{t("ipdMethod")}</label>
                  <select id="dep-m" value={deposit.method}
                    onChange={(e) => setDeposit({ ...deposit, method: e.target.value as PayMethod })}>
                    {PAY_METHODS.map((m) => <option key={m} value={m}>{m.toUpperCase()}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="dep-ref">{t("ipdReference")}</label>
                  <input id="dep-ref" value={deposit.reference} maxLength={80}
                    onChange={(e) => setDeposit({ ...deposit, reference: e.target.value })} />
                </div>
              </div>
              <div className="row" style={{ gap: "0.5rem", marginTop: "0.5rem" }}>
                <button type="button" disabled={busy || !(Number(deposit.amount) > 0)}
                  onClick={() => act(async () => {
                    await depositKey.run((k) => api.post(`/ipd/admissions/${id}/deposits`,
                      { ...deposit, amount: Number(deposit.amount) }, k));
                    setDeposit({ ...deposit, amount: "", reference: "" });
                  })}>{t("ipdTakeAdvance")}</button>
                <button type="button" className="secondary" disabled={busy || !(Number(deposit.amount) > 0)}
                  onClick={() => act(async () => {
                    await api.post(`/ipd/admissions/${id}/deposits/refund`,
                      { ...deposit, amount: Number(deposit.amount) });
                    setDeposit({ ...deposit, amount: "", reference: "" });
                  })}>{t("ipdRefundAdvance")}</button>
              </div>
              <p><small>{t("ipdRecordedOnly")}</small></p>
            </>
          )}
        </section>

        <section className="card" style={{ flex: "1 1 22rem" }}>
          <h3 style={{ marginTop: 0 }}>{t("ipdDiscounts")}</h3>
          {bill.discounts.length > 0 && (
            <ul>
              {bill.discounts.map((d) => (
                <li key={d.id}>
                  {rupees(d.amount)} · {d.reason} · <strong>{t(`ipdDiscStatus_${d.status}`)}</strong>
                  {d.decision_note ? ` · ${d.decision_note}` : ""}
                  {open && canApprove && d.status === "pending" && d.requested_by !== myId && (
                    <>
                      {" "}
                      <button type="button" disabled={busy} onClick={() =>
                        act(() => api.post(`/ipd/discounts/${d.id}/decide`, { approve: true, note: "" }))}>
                        {t("ipdApprove")}</button>{" "}
                      <button type="button" className="secondary" disabled={busy} onClick={() =>
                        act(() => api.post(`/ipd/discounts/${d.id}/decide`, { approve: false, note: "" }))}>
                        {t("ipdReject")}</button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
          {open && canBill && (
            <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div className="field">
                <label htmlFor="disc-amt">{t("ipdAmount")}</label>
                <input id="disc-amt" inputMode="decimal" value={disc.amount} style={{ width: "7rem" }}
                  onChange={(e) => setDisc({ ...disc, amount: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="disc-reason">{t("ipdReason")}</label>
                <input id="disc-reason" value={disc.reason} maxLength={300}
                  onChange={(e) => setDisc({ ...disc, reason: e.target.value })} />
              </div>
              <button type="button" disabled={busy || !(Number(disc.amount) > 0) || disc.reason.length < 3}
                onClick={() => act(async () => {
                  await api.post(`/ipd/admissions/${id}/discounts`, { amount: Number(disc.amount), reason: disc.reason });
                  setDisc({ amount: "", reason: "" });
                })}>{t("ipdRequestDiscount")}</button>
            </div>
          )}
        </section>
      </div>

      {open && canBill && (
        <section className="card" style={{ marginTop: "1rem" }} data-testid="ipd-settlement">
          <h3 style={{ marginTop: 0 }}>{t("ipdSettlement")}</h3>
          {blockers.length > 0 ? (
            <ul>{blockers.map((b) => <li key={b}>{t(b)}</li>)}</ul>
          ) : (
            <>
              <p>{fill(t("ipdSettleApplied"), { applied: rupees(preview.applied),
                refund: rupees(preview.refund), due: rupees(preview.due) })}</p>
              {preview.refund > 0 && <p><small>{t("ipdRefundMethod")}</small></p>}
              <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
                {preview.due > 0 && (
                  <>
                    <div className="field">
                      <label htmlFor="pay-amt">{t("ipdPayNow")}</label>
                      <input id="pay-amt" inputMode="decimal" value={payNow.amount} style={{ width: "8rem" }}
                        onChange={(e) => setPayNow({ ...payNow, amount: e.target.value })} />
                    </div>
                    <div className="field">
                      <label htmlFor="pay-m">{t("ipdMethod")}</label>
                      <select id="pay-m" value={payNow.method}
                        onChange={(e) => setPayNow({ ...payNow, method: e.target.value as PayMethod })}>
                        {PAY_METHODS.map((m) => <option key={m} value={m}>{m.toUpperCase()}</option>)}
                      </select>
                    </div>
                  </>
                )}
                <button type="button" disabled={busy} data-testid="ipd-settle"
                  onClick={() => act(async () => {
                    const amount = Number(payNow.amount);
                    const body = {
                      payments: amount > 0 ? [{ amount, method: payNow.method }] : [] };
                    await settleKey.run((k) => api.post(`/ipd/admissions/${id}/settle`, body, k));
                  })}>{t("ipdSettle")}</button>
              </div>
              <p><small>{t("ipdCollectLater")} {t("ipdRecordedOnly")}</small></p>
            </>
          )}
        </section>
      )}

      {bill.settled && canApprove && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h3 style={{ marginTop: 0 }}>{t("ipdCreditNote")}</h3>
          <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field">
              <label htmlFor="cn-amt">{t("ipdAmount")}</label>
              <input id="cn-amt" inputMode="decimal" value={cn.amount} style={{ width: "7rem" }}
                onChange={(e) => setCn({ ...cn, amount: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="cn-reason">{t("ipdReason")}</label>
              <input id="cn-reason" value={cn.reason} maxLength={300}
                onChange={(e) => setCn({ ...cn, reason: e.target.value })} />
            </div>
            <button type="button" disabled={busy || !(Number(cn.amount) > 0) || cn.reason.length < 3}
              onClick={() => act(async () => {
                await api.post(`/ipd/admissions/${id}/credit-notes`, { amount: Number(cn.amount), reason: cn.reason });
                setCn({ amount: "", reason: "" });
              })}>{t("ipdIssueCreditNote")}</button>
          </div>
        </section>
      )}
    </main>
  );
}

export default function IpdBillPage() {
  return (
    <AppShell active="ipd">
      <BillBody />
    </AppShell>
  );
}
