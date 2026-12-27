"use client";

/**
 * Pharmacy pricing and product tax data (M9.1). Everything here is the
 * clinic owner's choice: no margin, discount or tax rate is built in. Until
 * saved, neutral defaults apply (no margin, no discount without approval).
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PharmacyTabs } from "@/components/PharmacyTabs";
import { ApiError, api } from "@/lib/api";
import { useInFlight } from "@/lib/idempotency";
import { useLang } from "@/lib/lang";
import { GST_RATES, PharmacySettings, Product, SCHEDULES } from "@/lib/pharmacyBilling";

function SetupBody() {
  const { t } = useLang();
  const { busy, run } = useInFlight();
  const [settings, setSettings] = useState<PharmacySettings | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [edits, setEdits] = useState<Record<string, Product>>({});
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadProducts = useCallback(async (query: string) => {
    try {
      setProducts(await api.get<Product[]>(
        `/pharmacy/products?limit=50${query ? `&q=${encodeURIComponent(query)}` : ""}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    api.get<PharmacySettings>("/pharmacy/settings").then(setSettings)
      .catch((err) => setError(err instanceof ApiError ? err.message : String(err)));
    void loadProducts("");
  }, [loadProducts]);

  async function saveSettings() {
    if (!settings) return;
    setError(null);
    await run(async () => {
      try {
        const { configured: _c, ...body } = settings;
        void _c;
        setSettings(await api.put<PharmacySettings>("/pharmacy/settings", body));
        setNotice(t("phSaved"));
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  async function saveProduct(p: Product) {
    setError(null);
    await run(async () => {
      try {
        const saved = await api.put<Product>(`/pharmacy/products/${p.drug_id}`, {
          hsn_code: p.hsn_code, gst_rate: p.gst_rate, margin_pct: p.margin_pct,
          reorder_level: p.reorder_level, barcode: p.barcode, schedule: p.schedule,
          pack_label: p.pack_label, is_active: p.is_active,
        });
        setProducts((prev) => prev.map((x) => (x.drug_id === saved.drug_id ? saved : x)));
        setEdits((prev) => { const n = { ...prev }; delete n[p.drug_id]; return n; });
        setNotice(t("phSaved"));
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  const edit = (p: Product, patch: Partial<Product>) =>
    setEdits((prev) => ({ ...prev, [p.drug_id]: { ...(prev[p.drug_id] ?? p), ...patch } }));

  return (
    <main className="page">
      <PharmacyTabs active="/pharmacy/setup" />
      <h1 style={{ marginTop: 0 }}>{t("phSetupTitle")}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      {settings && (
        <section className="card" data-testid="ph-settings">
          {!settings.configured && <p className="muted">{t("phNotConfigured")}</p>}
          <div className="row">
            <div className="field">
              <label htmlFor="set-margin">{t("phDefaultMargin")}</label>
              <input id="set-margin" type="number" min={0} max={500} step="0.01"
                value={settings.default_margin_pct}
                onChange={(e) => setSettings({ ...settings, default_margin_pct: Number(e.target.value) })} />
            </div>
            <div className="field">
              <label htmlFor="set-discount">{t("phMaxDiscount")}</label>
              <input id="set-discount" type="number" min={0} max={100} step="0.01"
                value={settings.max_discount_pct}
                onChange={(e) => setSettings({ ...settings, max_discount_pct: Number(e.target.value) })} />
            </div>
          </div>
          <label className="row" style={{ gap: "0.4rem" }}>
            <input type="checkbox" checked={settings.round_to_rupee}
              onChange={(e) => setSettings({ ...settings, round_to_rupee: e.target.checked })} />
            {t("phRound")}
          </label>
          <label className="row" style={{ gap: "0.4rem" }}>
            <input type="checkbox" checked={settings.require_rx_for_scheduled}
              onChange={(e) => setSettings({ ...settings, require_rx_for_scheduled: e.target.checked })} />
            {t("phRequireRx")}
          </label>
          <button type="button" disabled={busy} onClick={() => void saveSettings()}
            data-testid="save-settings">{t("phSaveSettings")}</button>
        </section>
      )}

      <section className="card" style={{ marginTop: "1rem" }}>
        <h2 style={{ marginTop: 0 }}>{t("phProducts")}</h2>
        <div className="field">
          <label htmlFor="prod-q">{t("phSearch")}</label>
          <input id="prod-q" value={q} onChange={(e) => { setQ(e.target.value); void loadProducts(e.target.value); }} />
        </div>
        <div className="table-wrap">
          <table data-testid="products-table">
            <thead>
              <tr>
                <th scope="col">{t("phDrug")}</th>
                <th scope="col">{t("phHsn")}</th>
                <th scope="col">{t("phGstRate")}</th>
                <th scope="col">{t("phSchedule")}</th>
                <th scope="col">{t("phProductMargin")}</th>
                <th scope="col">{t("phReorder")}</th>
                <th scope="col">{t("phBarcode")}</th>
                <th scope="col">{t("phOnHand")}</th>
                <th scope="col" />
              </tr>
            </thead>
            <tbody>
              {products.map((base) => {
                const p = edits[base.drug_id] ?? base;
                return (
                  <tr key={p.drug_id}>
                    <td>{p.generic_name}</td>
                    <td><input aria-label={`${t("phHsn")} ${p.generic_name}`} style={{ width: "6rem" }}
                      value={p.hsn_code} maxLength={8} inputMode="numeric"
                      onChange={(e) => edit(base, { hsn_code: e.target.value })} /></td>
                    <td>
                      <select aria-label={`${t("phGstRate")} ${p.generic_name}`} value={p.gst_rate}
                        onChange={(e) => edit(base, { gst_rate: Number(e.target.value) })}>
                        {GST_RATES.map((r) => <option key={r} value={r}>{r}%</option>)}
                      </select>
                    </td>
                    <td>
                      <select aria-label={`${t("phSchedule")} ${p.generic_name}`} value={p.schedule}
                        onChange={(e) => edit(base, { schedule: e.target.value as Product["schedule"] })}>
                        {SCHEDULES.map((s) => <option key={s} value={s}>{t(`phSchedule_${s}`)}</option>)}
                      </select>
                    </td>
                    <td><input aria-label={`${t("phProductMargin")} ${p.generic_name}`} type="number"
                      style={{ width: "5rem" }} min={0} value={p.margin_pct ?? ""}
                      onChange={(e) => edit(base, { margin_pct: e.target.value === "" ? null : Number(e.target.value) })} /></td>
                    <td><input aria-label={`${t("phReorder")} ${p.generic_name}`} type="number"
                      style={{ width: "5rem" }} min={0} value={p.reorder_level}
                      onChange={(e) => edit(base, { reorder_level: Number(e.target.value) || 0 })} /></td>
                    <td><input aria-label={`${t("phBarcode")} ${p.generic_name}`} style={{ width: "9rem" }}
                      value={p.barcode} maxLength={64}
                      onChange={(e) => edit(base, { barcode: e.target.value })} /></td>
                    <td>{p.on_hand}</td>
                    <td>
                      <button type="button" className="secondary" disabled={busy || !edits[base.drug_id]}
                        onClick={() => void saveProduct(p)}>{t("phSave")}</button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

export default function PharmacySetupPage() {
  return (
    <AppShell active="pharmacy">
      <SetupBody />
    </AppShell>
  );
}
