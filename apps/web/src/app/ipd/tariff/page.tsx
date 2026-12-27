"use client";

/**
 * IPD tariff and billing rules (M9.2). Everything here is the hospital
 * owner's own data: the bed-day rule, the discount limit, every rate, the
 * room category of each ward and the packages. No price is built in.
 * Editing needs ipd.tariff; viewing needs ipd.billing.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { IpdTabs } from "@/components/IpdTabs";
import { ApiError, api } from "@/lib/api";
import { useInFlight } from "@/lib/idempotency";
import {
  CATEGORIES, Category, GST_RATES, IpdSettings, Package, Tariff, UNITS, WardRoom, rupees,
} from "@/lib/ipdBilling";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

type LabTest = { id: string; code: string; name: string };

const blankTariff = { code: "", name: "", category: "doctor_visit" as Category, unit: "visit",
  rate: "", gst_rate: "0", sac_code: "", lab_test_id: "" };
const blankPackage = { code: "", name: "", price: "", gst_rate: "0", covered: [] as Category[], notes: "" };

function TariffBody() {
  const { t } = useLang();
  const canEdit = useCan()("ipd.tariff");
  const [settings, setSettings] = useState<IpdSettings | null>(null);
  const [rule, setRule] = useState({ bed_day_rule: "calendar_day", grace_hours: "0",
    count_discharge_day: false, max_discount_pct: "0" });
  const [tariff, setTariff] = useState<Tariff[]>([]);
  const [rooms, setRooms] = useState<WardRoom[]>([]);
  const [packages, setPackages] = useState<Package[]>([]);
  const [labTests, setLabTests] = useState<LabTest[]>([]);
  const [draft, setDraft] = useState(blankTariff);
  const [pkg, setPkg] = useState(blankPackage);
  const [rates, setRates] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const { busy, run } = useInFlight();

  const load = useCallback(async () => {
    setError(null);
    try {
      const [s, tf, wr, pk] = await Promise.all([
        api.get<IpdSettings>("/ipd/billing/settings"),
        api.get<Tariff[]>("/ipd/tariff?include_inactive=true"),
        api.get<WardRoom[]>("/ipd/billing/room-tariffs"),
        api.get<Package[]>("/ipd/packages?include_inactive=true"),
      ]);
      setSettings(s);
      if (s.configured) {
        setRule({ bed_day_rule: s.bed_day_rule ?? "calendar_day", grace_hours: String(s.grace_hours),
          count_discharge_day: s.count_discharge_day, max_discount_pct: String(s.max_discount_pct) });
      }
      setTariff(tf); setRooms(wr); setPackages(pk);
      setRates(Object.fromEntries(tf.map((x) => [x.id, String(x.rate)])));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  }, []);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (draft.category !== "lab" || labTests.length) return;
    api.get<LabTest[]>("/lab/tests").then(setLabTests).catch(() => setLabTests([]));
  }, [draft.category, labTests.length]);

  async function act(fn: () => Promise<unknown>) {
    setError(null); setNotice(null);
    await run(async () => {
      try {
        await fn();
        setNotice(t("ipdSaved"));
        await load();
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err));
      }
    });
  }

  const roomTariffs = tariff.filter((x) => x.category === "room" && x.is_active);

  return (
    <main className="page">
      <IpdTabs active="/ipd/tariff" />
      <h1 style={{ marginTop: 0 }}>{t("ipdTariffTitle")}</h1>
      <p className="notice">{t("ipdNoPrices")}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      <section className="card">
        <h3 style={{ marginTop: 0 }}>{t("ipdRules")}</h3>
        {settings && !settings.configured && <p className="notice">{t("ipdRulesNotSaved")}</p>}
        <p><small>{t("ipdRulesHint")}</small></p>
        <fieldset disabled={!canEdit} style={{ border: 0, padding: 0 }}>
          <div className="row" style={{ gap: "0.75rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field">
              <label htmlFor="rule">{t("ipdBedRule")}</label>
              <select id="rule" value={rule.bed_day_rule}
                onChange={(e) => setRule({ ...rule, bed_day_rule: e.target.value })}>
                <option value="calendar_day">{t("ipdRule_calendar_day")}</option>
                <option value="per_24h">{t("ipdRule_per_24h")}</option>
              </select>
            </div>
            {rule.bed_day_rule === "per_24h" ? (
              <div className="field">
                <label htmlFor="grace">{t("ipdGraceHours")}</label>
                <input id="grace" type="number" min={0} max={23} value={rule.grace_hours}
                  onChange={(e) => setRule({ ...rule, grace_hours: e.target.value })} style={{ width: "5rem" }} />
              </div>
            ) : (
              <label className="row" style={{ gap: "0.4rem" }}>
                <input type="checkbox" checked={rule.count_discharge_day}
                  onChange={(e) => setRule({ ...rule, count_discharge_day: e.target.checked })} />
                {t("ipdCountDischargeDay")}
              </label>
            )}
            <div className="field">
              <label htmlFor="maxdisc">{t("ipdMaxDiscount")}</label>
              <input id="maxdisc" type="number" min={0} max={100} value={rule.max_discount_pct}
                onChange={(e) => setRule({ ...rule, max_discount_pct: e.target.value })} style={{ width: "6rem" }} />
            </div>
            <button type="button" disabled={busy} data-testid="ipd-save-rules"
              onClick={() => act(() => api.put("/ipd/billing/settings", {
                bed_day_rule: rule.bed_day_rule, grace_hours: Number(rule.grace_hours),
                count_discharge_day: rule.count_discharge_day,
                max_discount_pct: Number(rule.max_discount_pct) }))}>{t("ipdSaveRules")}</button>
          </div>
        </fieldset>
      </section>

      <section className="card" style={{ marginTop: "1rem" }}>
        <h3 style={{ marginTop: 0 }}>{t("ipdTariff")}</h3>
        <table data-testid="ipd-tariff">
          <thead>
            <tr>
              <th scope="col">{t("ipdCode")}</th><th scope="col">{t("ipdName")}</th>
              <th scope="col">{t("ipdCategory")}</th><th scope="col">{t("ipdUnit")}</th>
              <th scope="col">{t("ipdRate")}</th><th scope="col">{t("ipdGst")}</th>
              <th scope="col">{t("ipdSac")}</th><th scope="col">{t("ipdActive")}</th><th scope="col" />
            </tr>
          </thead>
          <tbody>
            {tariff.map((x) => (
              <tr key={x.id} style={x.is_active ? undefined : { opacity: 0.5 }}>
                <td>{x.code}</td><td>{x.name}</td><td>{t(`ipdCat_${x.category}`)}</td>
                <td>{t(`ipdUnit_${x.unit}`)}</td>
                <td>
                  {canEdit ? (
                    <input aria-label={`${t("ipdRate")} ${x.code}`} inputMode="decimal" style={{ width: "6rem" }}
                      value={rates[x.id] ?? ""} onChange={(e) => setRates({ ...rates, [x.id]: e.target.value })} />
                  ) : rupees(x.rate)}
                </td>
                <td>{x.gst_rate}%</td><td>{x.sac_code || "—"}</td>
                <td>
                  <input type="checkbox" aria-label={`${t("ipdActive")} ${x.code}`} checked={x.is_active}
                    disabled={!canEdit || busy}
                    onChange={(e) => act(() => api.patch(`/ipd/tariff/${x.id}`, { is_active: e.target.checked }))} />
                </td>
                <td>
                  {canEdit && Number(rates[x.id]) !== x.rate && (
                    <button type="button" disabled={busy || !(Number(rates[x.id]) >= 0)}
                      onClick={() => act(() => api.patch(`/ipd/tariff/${x.id}`, { rate: Number(rates[x.id]) }))}>
                      {t("ipdSave")}</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {canEdit && (
          <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end", marginTop: "0.75rem" }}>
            <div className="field">
              <label htmlFor="tf-code">{t("ipdCode")}</label>
              <input id="tf-code" value={draft.code} maxLength={30} style={{ width: "7rem" }}
                onChange={(e) => setDraft({ ...draft, code: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="tf-name">{t("ipdName")}</label>
              <input id="tf-name" value={draft.name} maxLength={160}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="tf-cat">{t("ipdCategory")}</label>
              <select id="tf-cat" value={draft.category} onChange={(e) => {
                const category = e.target.value as Category;
                setDraft({ ...draft, category, unit: category === "room" ? "day" : draft.unit,
                  lab_test_id: category === "lab" ? draft.lab_test_id : "" });
              }}>
                {CATEGORIES.filter((c) => c !== "pharmacy").map((c) => (
                  <option key={c} value={c}>{t(`ipdCat_${c}`)}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="tf-unit">{t("ipdUnit")}</label>
              <select id="tf-unit" value={draft.unit} disabled={draft.category === "room"}
                onChange={(e) => setDraft({ ...draft, unit: e.target.value })}>
                {UNITS.map((u) => <option key={u} value={u}>{t(`ipdUnit_${u}`)}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="tf-rate">{t("ipdRate")}</label>
              <input id="tf-rate" inputMode="decimal" value={draft.rate} style={{ width: "6rem" }}
                onChange={(e) => setDraft({ ...draft, rate: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="tf-gst">{t("ipdGst")}</label>
              <select id="tf-gst" value={draft.gst_rate} onChange={(e) => setDraft({ ...draft, gst_rate: e.target.value })}>
                {GST_RATES.map((g) => <option key={g} value={g}>{g}%</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="tf-sac">{t("ipdSac")}</label>
              <input id="tf-sac" value={draft.sac_code} maxLength={8} inputMode="numeric" style={{ width: "6rem" }}
                onChange={(e) => setDraft({ ...draft, sac_code: e.target.value })} />
            </div>
            {draft.category === "lab" && (
              <div className="field">
                <label htmlFor="tf-lab">{t("ipdLabTest")}</label>
                <select id="tf-lab" value={draft.lab_test_id}
                  onChange={(e) => setDraft({ ...draft, lab_test_id: e.target.value })}>
                  <option value="">—</option>
                  {labTests.map((l) => <option key={l.id} value={l.id}>{l.code} · {l.name}</option>)}
                </select>
              </div>
            )}
            <button type="button" data-testid="ipd-add-tariff"
              disabled={busy || !draft.code || draft.name.length < 2 || draft.rate === ""}
              onClick={() => act(async () => {
                await api.post("/ipd/tariff", { code: draft.code, name: draft.name, category: draft.category,
                  unit: draft.unit, rate: Number(draft.rate), gst_rate: Number(draft.gst_rate),
                  sac_code: draft.sac_code, lab_test_id: draft.lab_test_id || null });
                setDraft(blankTariff);
              })}>{t("ipdAddTariff")}</button>
          </div>
        )}
      </section>

      <section className="card" style={{ marginTop: "1rem" }}>
        <h3 style={{ marginTop: 0 }}>{t("ipdRoomCategories")}</h3>
        <table data-testid="ipd-rooms">
          <thead><tr><th scope="col">{t("ipdWard")}</th><th scope="col">{t("ipdRoomTariff")}</th></tr></thead>
          <tbody>
            {rooms.map((w) => (
              <tr key={w.ward_id}>
                <td>{w.ward_name}</td>
                <td>
                  {canEdit ? (
                    <select aria-label={`${t("ipdRoomTariff")} ${w.ward_name}`} value={w.room_tariff_id ?? ""}
                      disabled={busy}
                      onChange={(e) => act(() => api.put(`/ipd/wards/${w.ward_id}/room-tariff`,
                        { room_tariff_id: e.target.value || null }))}>
                      <option value="">{t("ipdNoRoom")}</option>
                      {roomTariffs.map((r) => <option key={r.id} value={r.id}>{r.name} · {rupees(r.rate)}</option>)}
                    </select>
                  ) : w.room_name ? `${w.room_name} · ${rupees(w.rate ?? 0)}` : t("ipdNoRoom")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card" style={{ marginTop: "1rem" }}>
        <h3 style={{ marginTop: 0 }}>{t("ipdPackages")}</h3>
        {packages.length > 0 && (
          <table>
            <thead><tr><th scope="col">{t("ipdCode")}</th><th scope="col">{t("ipdName")}</th>
              <th scope="col">{t("ipdPrice")}</th><th scope="col">{t("ipdCovers")}</th></tr></thead>
            <tbody>
              {packages.map((p) => (
                <tr key={p.id} style={p.is_active ? undefined : { opacity: 0.5 }}>
                  <td>{p.code}</td><td>{p.name}</td><td>{rupees(p.price)}{p.gst_rate ? ` + ${p.gst_rate}%` : ""}</td>
                  <td>{p.covered_categories.map((c) => t(`ipdCat_${c}`)).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {canEdit && (
          <div style={{ marginTop: "0.75rem" }}>
            <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div className="field">
                <label htmlFor="pk-code">{t("ipdCode")}</label>
                <input id="pk-code" value={pkg.code} maxLength={30} style={{ width: "7rem" }}
                  onChange={(e) => setPkg({ ...pkg, code: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="pk-name">{t("ipdName")}</label>
                <input id="pk-name" value={pkg.name} maxLength={160}
                  onChange={(e) => setPkg({ ...pkg, name: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="pk-price">{t("ipdPrice")}</label>
                <input id="pk-price" inputMode="decimal" value={pkg.price} style={{ width: "7rem" }}
                  onChange={(e) => setPkg({ ...pkg, price: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="pk-gst">{t("ipdGst")}</label>
                <select id="pk-gst" value={pkg.gst_rate} onChange={(e) => setPkg({ ...pkg, gst_rate: e.target.value })}>
                  {GST_RATES.map((g) => <option key={g} value={g}>{g}%</option>)}
                </select>
              </div>
            </div>
            <fieldset style={{ border: 0, padding: 0, marginTop: "0.5rem" }}>
              <legend>{t("ipdCovers")}</legend>
              <div className="row" style={{ gap: "0.75rem", flexWrap: "wrap" }}>
                {CATEGORIES.map((c) => (
                  <label key={c} className="row" style={{ gap: "0.3rem" }}>
                    <input type="checkbox" checked={pkg.covered.includes(c)}
                      onChange={(e) => setPkg({ ...pkg, covered: e.target.checked
                        ? [...pkg.covered, c] : pkg.covered.filter((x) => x !== c) })} />
                    {t(`ipdCat_${c}`)}
                  </label>
                ))}
              </div>
            </fieldset>
            <button type="button" style={{ marginTop: "0.5rem" }}
              disabled={busy || !pkg.code || pkg.name.length < 2 || !(Number(pkg.price) > 0)}
              onClick={() => act(async () => {
                await api.post("/ipd/packages", { code: pkg.code, name: pkg.name, price: Number(pkg.price),
                  gst_rate: Number(pkg.gst_rate), covered_categories: pkg.covered, notes: pkg.notes });
                setPkg(blankPackage);
              })}>{t("ipdAddPackage")}</button>
          </div>
        )}
      </section>
    </main>
  );
}

export default function IpdTariffPage() {
  return (
    <AppShell active="ipd">
      <TariffBody />
    </AppShell>
  );
}
