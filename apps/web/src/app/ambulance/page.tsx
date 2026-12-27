"use client";

/**
 * Ambulance (M9.6): fleet and trip log. A dispatched vehicle is busy until the trip is
 * completed or cancelled. No GPS or telematics is connected.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ApiError, api, type Branch } from "@/lib/api";
import type { Ambulance, Trip } from "@/lib/hospital";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

function msg(e: unknown): string {
  return e instanceof ApiError ? e.message : String(e);
}

function TripRow({ trip, vehicles, onDone }: { trip: Trip; vehicles: Ambulance[]; onDone: () => void }) {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("ambulance.manage");
  const [veh, setVeh] = useState("");
  const [odo, setOdo] = useState("");
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const free = vehicles.filter((v) => v.status === "available");
  async function act(action: string, extra: Record<string, unknown> = {}) {
    setErr(null);
    try {
      await api.post(`/ambulance/trips/${trip.id}/action`, { action, odometer: odo.trim() ? Number(odo) : null,
        notes: action === "cancel" ? "" : reason, reason, ...extra });
      setOdo(""); setReason(""); onDone();
    } catch (e) { setErr(msg(e)); }
  }
  const open = ["requested", "dispatched", "arrived"].includes(trip.status);
  return (
    <tr>
      <td>{trip.trip_number}<br /><span className="muted">{new Date(trip.requested_at).toLocaleString()}</span></td>
      <td>{t(`ambTt_${trip.trip_type}`)}</td>
      <td>{trip.pickup_location} → {trip.destination || "—"}<br /><span className="muted">{trip.caller_name} {trip.caller_phone}</span></td>
      <td>{trip.vehicle_number || "—"}</td>
      <td>{t(`ambTs_${trip.status}`)}{trip.cancel_reason && ` · ${trip.cancel_reason}`}
        {trip.odometer_end !== null && trip.odometer_start !== null && ` · ${trip.odometer_end - trip.odometer_start} km`}</td>
      <td>{canManage && open && (
        <div className="row" style={{ gap: "0.3rem", flexWrap: "wrap", alignItems: "flex-end" }}>
          {trip.status === "requested" && (
            <div className="field"><label htmlFor={`veh-${trip.id}`}>{t("ambVehicles")}</label>
              <select id={`veh-${trip.id}`} value={veh} onChange={(e) => setVeh(e.target.value)}>
                <option value="">—</option>{free.map((v) => <option key={v.id} value={v.id}>{v.vehicle_number}</option>)}</select></div>)}
          <div className="field" style={{ width: "7rem" }}><label htmlFor={`odo-${trip.id}`}>{t("ambOdometer")}</label>
            <input id={`odo-${trip.id}`} inputMode="numeric" value={odo} onChange={(e) => setOdo(e.target.value)} /></div>
          <div className="field"><label htmlFor={`rs-${trip.id}`}>{t("ambReason")}</label>
            <input id={`rs-${trip.id}`} value={reason} onChange={(e) => setReason(e.target.value)} /></div>
          {trip.status === "requested" && <button type="button" disabled={!veh}
            onClick={() => void act("dispatch", { ambulance_id: veh })}>{t("ambDispatch")}</button>}
          {trip.status === "dispatched" && <button type="button" className="secondary" onClick={() => void act("arrive")}>{t("ambArrive")}</button>}
          {trip.status !== "requested" && <button type="button" onClick={() => void act("complete")}>{t("ambComplete")}</button>}
          <button type="button" className="secondary" disabled={reason.trim().length < 3}
            onClick={() => void act("cancel")}>{t("ambCancel")}</button>
        </div>)}
        {err && <span className="error" role="alert">{err}</span>}</td>
    </tr>
  );
}

function AmbulanceBody() {
  const { t } = useLang();
  const can = useCan();
  const canManage = can("ambulance.manage");
  const [branches, setBranches] = useState<Branch[]>([]);
  const [vehicles, setVehicles] = useState<Ambulance[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [vf, setVf] = useState({ branch_id: "", vehicle_number: "", label: "", vehicle_type: "bls", driver_name: "", driver_phone: "" });
  const [tf, setTf] = useState({ branch_id: "", trip_type: "pickup", caller_name: "", caller_phone: "",
    pickup_location: "", destination: "", patient_description: "" });
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      const [v, tr] = await Promise.all([api.get<Ambulance[]>("/ambulance/vehicles"), api.get<Trip[]>("/ambulance/trips?hours=72")]);
      setVehicles(v); setTrips(tr); setErr(null);
    } catch (e) { setErr(msg(e)); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!canManage) return;
    void api.get<Branch[]>("/branches").then((b) => {
      setBranches(b);
      if (b[0]) { setVf((x) => ({ ...x, branch_id: b[0].id })); setTf((x) => ({ ...x, branch_id: b[0].id })); }
    }).catch(() => undefined);
  }, [canManage]);
  async function run(fn: () => Promise<unknown>) {
    setErr(null);
    try { await fn(); await load(); } catch (e) { setErr(msg(e)); }
  }
  return (
    <main className="page">
      <h1 style={{ marginTop: 0 }}>{t("ambTitle")}</h1>
      {err && <p className="error" role="alert">{err}</p>}
      <section className="card" aria-labelledby="amb-v">
        <h2 id="amb-v" style={{ marginTop: 0 }}>{t("ambVehicles")}</h2>
        <ul data-testid="amb-vehicles">{vehicles.map((v) => <li key={v.id}>{v.vehicle_number} · {t(`ambT_${v.vehicle_type}`)} ·{" "}
          <strong>{t(`ambVs_${v.status}`)}</strong>{v.driver_name && ` · ${v.driver_name} ${v.driver_phone}`}</li>)}</ul>
        {canManage && (
          <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field"><label htmlFor="av-branch">{t("erBranch")}</label>
              <select id="av-branch" value={vf.branch_id} onChange={(e) => setVf({ ...vf, branch_id: e.target.value })}>
                {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></div>
            <div className="field"><label htmlFor="av-no">{t("ambVehicleNo")}</label>
              <input id="av-no" value={vf.vehicle_number} onChange={(e) => setVf({ ...vf, vehicle_number: e.target.value })} /></div>
            <div className="field"><label htmlFor="av-type">{t("ambType")}</label>
              <select id="av-type" value={vf.vehicle_type} onChange={(e) => setVf({ ...vf, vehicle_type: e.target.value })}>
                {["bls", "als", "transport"].map((k) => <option key={k} value={k}>{t(`ambT_${k}`)}</option>)}</select></div>
            <div className="field"><label htmlFor="av-drv">{t("ambDriver")}</label>
              <input id="av-drv" value={vf.driver_name} onChange={(e) => setVf({ ...vf, driver_name: e.target.value })} /></div>
            <div className="field"><label htmlFor="av-ph">{t("ambDriverPhone")}</label>
              <input id="av-ph" value={vf.driver_phone} onChange={(e) => setVf({ ...vf, driver_phone: e.target.value })} /></div>
            <button type="button" disabled={!vf.branch_id || vf.vehicle_number.trim().length < 4}
              onClick={() => void run(async () => { await api.post("/ambulance/vehicles", vf);
                setVf({ ...vf, vehicle_number: "", label: "", driver_name: "", driver_phone: "" }); })}>{t("ambAddVehicle")}</button>
          </div>)}
      </section>
      {canManage && (
        <section className="card" style={{ marginTop: "1rem" }} aria-labelledby="amb-r">
          <h2 id="amb-r" style={{ marginTop: 0 }}>{t("ambRequest")}</h2>
          <div className="row" style={{ gap: "0.4rem", flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field"><label htmlFor="tr-type">{t("ambTripType")}</label>
              <select id="tr-type" value={tf.trip_type} onChange={(e) => setTf({ ...tf, trip_type: e.target.value })}>
                {["pickup", "transfer_out", "transfer_in", "drop"].map((k) => <option key={k} value={k}>{t(`ambTt_${k}`)}</option>)}</select></div>
            <div className="field"><label htmlFor="tr-caller">{t("ambCaller")}</label>
              <input id="tr-caller" value={tf.caller_name} onChange={(e) => setTf({ ...tf, caller_name: e.target.value })} /></div>
            <div className="field"><label htmlFor="tr-phone">{t("ambCallerPhone")}</label>
              <input id="tr-phone" value={tf.caller_phone} onChange={(e) => setTf({ ...tf, caller_phone: e.target.value })} /></div>
            <div className="field" style={{ minWidth: "14rem" }}><label htmlFor="tr-pick">{t("ambPickup")}</label>
              <input id="tr-pick" value={tf.pickup_location} onChange={(e) => setTf({ ...tf, pickup_location: e.target.value })} /></div>
            <div className="field"><label htmlFor="tr-dest">{t("ambDestination")}</label>
              <input id="tr-dest" value={tf.destination} onChange={(e) => setTf({ ...tf, destination: e.target.value })} /></div>
            <div className="field"><label htmlFor="tr-pt">{t("ambPatientDesc")}</label>
              <input id="tr-pt" value={tf.patient_description} onChange={(e) => setTf({ ...tf, patient_description: e.target.value })} /></div>
            <button type="button" disabled={!tf.branch_id || tf.pickup_location.trim().length < 3}
              onClick={() => void run(async () => { await api.post("/ambulance/trips", tf);
                setTf({ ...tf, caller_name: "", caller_phone: "", pickup_location: "", destination: "", patient_description: "" }); })}>
              {t("ambRequest")}</button>
          </div>
        </section>)}
      <section className="card" style={{ marginTop: "1rem" }} data-testid="amb-trips">
        <h2 style={{ marginTop: 0 }}>{t("ambTrips")}</h2>
        {trips.length === 0 ? <p className="muted">{t("ambNoTrips")}</p> : (
          <table><thead><tr><th scope="col">#</th><th scope="col">{t("ambTripType")}</th><th scope="col">{t("ambPickup")}</th>
            <th scope="col">{t("ambVehicles")}</th><th scope="col">{t("erStatus")}</th><th scope="col" /></tr></thead>
            <tbody>{trips.map((tr) => <TripRow key={tr.id + tr.status} trip={tr} vehicles={vehicles} onDone={() => void load()} />)}</tbody></table>)}
      </section>
    </main>
  );
}

export default function AmbulancePage() {
  return <AppShell active="ambulance"><AmbulanceBody /></AppShell>;
}
