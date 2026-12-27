"use client";

/**
 * Lab prices, panels and reference ranges (M9.3). Everything here is the
 * organization's own data: no price or range is built in. Editing needs
 * lab.price; others see the lists read-only.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { LabTabs } from "@/components/LabTabs";
import { ApiError, api } from "@/lib/api";
import { rupees } from "@/lib/ipdBilling";
import { describeRange, type LabPanel, type LabPriceRow, type LabRange } from "@/lib/labCommercial";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

const GST = [0, 5, 12, 18, 28];
const num = (v: string) => (v.trim() === "" ? null : Number(v));

function PriceRow({ row, canEdit, onSaved }: { row: LabPriceRow; canEdit: boolean; onSaved: () => void }) {
  const { t } = useLang();
  const [price, setPrice] = useState(row.price == null ? "" : String(row.price));
  const [gst, setGst] = useState(String(row.gst_rate));
  const [active, setActive] = useState(row.price == null ? true : row.is_active);
  const [err, setErr] = useState<string | null>(null);
  async function save() {
    setErr(null);
    try {
      await api.put(`/lab/prices/${row.test_id}`, { price: Number(price), gst_rate: Number(gst), is_active: active });
      onSaved();
    } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); }
  }
  return (
    <tr data-testid={`lab-price-${row.code}`}>
      <td>{row.code}</td><td>{row.name}</td>
      <td>{canEdit
        ? <input aria-label={`${t("labPrice")} ${row.code}`} inputMode="decimal" value={price}
            onChange={(e) => setPrice(e.target.value)} style={{ width: "7rem" }} />
        : row.price == null ? <span className="muted">{t("labNotPriced")}</span> : rupees(row.price)}</td>
      <td>{canEdit
        ? <select aria-label={`${t("labGst")} ${row.code}`} value={gst} onChange={(e) => setGst(e.target.value)}>
            {GST.map((g) => <option key={g} value={g}>{g}</option>)}</select>
        : row.gst_rate}</td>
      <td>{canEdit
        ? <input type="checkbox" aria-label={`${t("labActive")} ${row.code}`} checked={active}
            onChange={(e) => setActive(e.target.checked)} />
        : row.is_active ? "✓" : "—"}</td>
      {canEdit && <td><button type="button" className="secondary" disabled={price.trim() === ""}
        onClick={() => void save()}>{t("labSave")}</button>{err && <span className="error"> {err}</span>}</td>}
    </tr>
  );
}

function PricingBody() {
  const { t } = useLang();
  const can = useCan();
  const canEdit = can("lab.price");
  const [prices, setPrices] = useState<LabPriceRow[]>([]);
  const [panels, setPanels] = useState<LabPanel[]>([]);
  const [ranges, setRanges] = useState<LabRange[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  // panel form
  const [pCode, setPCode] = useState(""); const [pName, setPName] = useState("");
  const [pPrice, setPPrice] = useState(""); const [pTests, setPTests] = useState<string[]>([]);
  // range form
  const [rTest, setRTest] = useState(""); const [rSex, setRSex] = useState("any");
  const [rAgeMin, setRAgeMin] = useState("0"); const [rAgeMax, setRAgeMax] = useState("150");
  const [rLow, setRLow] = useState(""); const [rHigh, setRHigh] = useState("");
  const [rCl, setRCl] = useState(""); const [rCh, setRCh] = useState(""); const [rText, setRText] = useState("");

  const load = useCallback(async () => {
    try {
      const [p, pn, r] = await Promise.all([
        api.get<LabPriceRow[]>("/lab/prices"), api.get<LabPanel[]>("/lab/panels"),
        api.get<LabRange[]>("/lab/reference-ranges")]);
      setPrices(p); setPanels(pn); setRanges(r);
    } catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const names = useMemo(() => new Map(prices.map((p) => [p.test_id, `${p.code} — ${p.name}`])), [prices]);
  const shown = prices.filter((p) => !filter || `${p.code} ${p.name}`.toLowerCase().includes(filter.toLowerCase()));

  async function run(fn: () => Promise<unknown>) {
    setError(null); setNotice(null);
    try { await fn(); setNotice(t("labSaved")); await load(); }
    catch (e) { setError(e instanceof ApiError ? e.message : String(e)); }
  }

  return (
    <main className="page">
      <LabTabs active="/lab/pricing" />
      <h1 style={{ marginTop: 0 }}>{t("labPricingTitle")}</h1>
      <p className="notice">{t("labNoBuiltInPrices")}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="success" role="status">{notice}</p>}

      <section className="card" data-testid="lab-prices">
        <input aria-label={t("labTest")} placeholder={t("labTest")} value={filter}
          onChange={(e) => setFilter(e.target.value)} style={{ maxWidth: "20rem" }} />
        <table style={{ marginTop: "0.5rem" }}>
          <thead><tr><th scope="col">{t("labCode")}</th><th scope="col">{t("labTest")}</th>
            <th scope="col">{t("labPrice")}</th><th scope="col">{t("labGst")}</th>
            <th scope="col">{t("labActive")}</th>{canEdit && <th scope="col" />}</tr></thead>
          <tbody>{shown.map((r) => <PriceRow key={`${r.test_id}-${r.price}-${r.is_active}`} row={r}
            canEdit={canEdit} onSaved={() => { setNotice(t("labSaved")); void load(); }} />)}</tbody>
        </table>
      </section>

      <section className="card" style={{ marginTop: "1rem" }} data-testid="lab-panels">
        <h3 style={{ marginTop: 0 }}>{t("labPanels")}</h3>
        <table>
          <thead><tr><th scope="col">{t("labCode")}</th><th scope="col">{t("labPanelName")}</th>
            <th scope="col">{t("labPanelTests")}</th><th scope="col">{t("labPrice")}</th>
            <th scope="col">{t("labActive")}</th></tr></thead>
          <tbody>{panels.map((p) => (
            <tr key={p.id}><td>{p.code}</td><td>{p.name}</td>
              <td>{p.test_ids.map((id) => names.get(id)?.split(" — ")[0] ?? "?").join(", ")}</td>
              <td>{rupees(p.price)}</td>
              <td>{canEdit
                ? <button type="button" className="secondary" onClick={() => void run(() =>
                    api.patch(`/lab/panels/${p.id}`, { is_active: !p.is_active }))}>
                    {p.is_active ? t("labDeactivate") : t("labActivate")}</button>
                : p.is_active ? "✓" : "—"}</td></tr>))}</tbody>
        </table>
        {canEdit && (
          <div className="row" style={{ gap: "0.5rem", alignItems: "flex-end", flexWrap: "wrap", marginTop: "0.75rem" }}>
            <div className="field"><label htmlFor="pn-code">{t("labCode")}</label>
              <input id="pn-code" value={pCode} onChange={(e) => setPCode(e.target.value)} style={{ width: "7rem" }} /></div>
            <div className="field"><label htmlFor="pn-name">{t("labPanelName")}</label>
              <input id="pn-name" value={pName} onChange={(e) => setPName(e.target.value)} /></div>
            <div className="field"><label htmlFor="pn-price">{t("labPrice")}</label>
              <input id="pn-price" inputMode="decimal" value={pPrice} onChange={(e) => setPPrice(e.target.value)} style={{ width: "7rem" }} /></div>
            <div className="field"><label htmlFor="pn-tests">{t("labPanelTests")}</label>
              <select id="pn-tests" multiple size={5} value={pTests}
                onChange={(e) => setPTests(Array.from(e.target.selectedOptions).map((o) => o.value))}>
                {prices.map((p) => <option key={p.test_id} value={p.test_id}>{p.code} — {p.name}</option>)}
              </select></div>
            <button type="button" disabled={!pCode || !pName || !pPrice || pTests.length < 2}
              onClick={() => void run(async () => {
                await api.post("/lab/panels", { code: pCode, name: pName, price: Number(pPrice), test_ids: pTests });
                setPCode(""); setPName(""); setPPrice(""); setPTests([]);
              })}>{t("labAddPanel")}</button>
          </div>
        )}
      </section>

      <section className="card" style={{ marginTop: "1rem" }} data-testid="lab-ranges">
        <h3 style={{ marginTop: 0 }}>{t("labRanges")}</h3>
        <p className="muted">{t("labRangesHelp")}</p>
        <table>
          <thead><tr><th scope="col">{t("labTest")}</th><th scope="col">{t("labRange")}</th>
            <th scope="col">{t("labActive")}</th></tr></thead>
          <tbody>{ranges.map((r) => (
            <tr key={r.id}><td>{names.get(r.test_id) ?? r.test_id}</td><td>{describeRange(r)}</td>
              <td>{canEdit
                ? <button type="button" className="secondary" onClick={() => void run(() =>
                    api.patch(`/lab/reference-ranges/${r.id}`, { is_active: !r.is_active }))}>
                    {r.is_active ? t("labDeactivate") : t("labActivate")}</button>
                : r.is_active ? "✓" : "—"}</td></tr>))}</tbody>
        </table>
        {canEdit && (
          <div className="row" style={{ gap: "0.5rem", alignItems: "flex-end", flexWrap: "wrap", marginTop: "0.75rem" }}>
            <div className="field"><label htmlFor="rg-test">{t("labTest")}</label>
              <select id="rg-test" value={rTest} onChange={(e) => setRTest(e.target.value)}>
                <option value="">—</option>
                {prices.map((p) => <option key={p.test_id} value={p.test_id}>{p.code} — {p.name}</option>)}
              </select></div>
            <div className="field"><label htmlFor="rg-sex">{t("labSex")}</label>
              <select id="rg-sex" value={rSex} onChange={(e) => setRSex(e.target.value)}>
                <option value="any">{t("labSexAny")}</option><option value="male">{t("labSexMale")}</option>
                <option value="female">{t("labSexFemale")}</option></select></div>
            {([["rg-amin", "labAgeFrom", rAgeMin, setRAgeMin], ["rg-amax", "labAgeTo", rAgeMax, setRAgeMax],
              ["rg-low", "labLow", rLow, setRLow], ["rg-high", "labHigh", rHigh, setRHigh],
              ["rg-cl", "labCritLow", rCl, setRCl], ["rg-ch", "labCritHigh", rCh, setRCh]] as const).map(
              ([id, key, v, set]) => (
                <div className="field" key={id}><label htmlFor={id}>{t(key)}</label>
                  <input id={id} inputMode="decimal" value={v} onChange={(e) => set(e.target.value)} style={{ width: "6rem" }} /></div>))}
            <div className="field"><label htmlFor="rg-text">{t("labRefText")}</label>
              <input id="rg-text" value={rText} onChange={(e) => setRText(e.target.value)} /></div>
            <button type="button" disabled={!rTest} onClick={() => void run(async () => {
              await api.post("/lab/reference-ranges", {
                test_id: rTest, sex: rSex, age_min_years: Number(rAgeMin || 0), age_max_years: Number(rAgeMax || 150),
                low: num(rLow), high: num(rHigh), critical_low: num(rCl), critical_high: num(rCh), ref_text: rText });
              setRLow(""); setRHigh(""); setRCl(""); setRCh(""); setRText("");
            })}>{t("labAddRange")}</button>
          </div>
        )}
      </section>
    </main>
  );
}

export default function LabPricingPage() {
  return <AppShell active="lab"><PricingBody /></AppShell>;
}
