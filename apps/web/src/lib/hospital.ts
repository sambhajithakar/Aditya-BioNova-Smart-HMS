/** Types and small helpers for emergency, operation theatre and nursing (M9.4/M9.5). */

export type ErEvent = { id: string; kind: string; text: string; created_by: string | null; created_at: string };
export type ErVisit = {
  id: string; branch_id: string; er_number: string; patient_id: string | null;
  patient_name: string; patient_uhid: string; unidentified_label: string; arrival_mode: string;
  arrived_at: string; triage_level: number | null; triaged_at: string | null; chief_complaint: string;
  vitals: Record<string, number>; is_mlc: boolean; mlc_number: string; police_station: string;
  mlc_details: string; status: string; disposition_at: string | null; disposition_note: string;
  admission_id: string | null; events: ErEvent[];
};
export const ER_ARRIVAL = ["walk_in", "ambulance", "referred", "police", "other"] as const;
export const ER_CLOSED = ["admitted", "discharged", "referred", "lama", "expired"] as const;
export const VITAL_FIELDS = [
  ["bp_systolic", "erBpSys"], ["bp_diastolic", "erBpDia"], ["pulse", "erPulse"], ["spo2", "erSpo2"],
  ["temp_c", "erTemp"], ["resp_rate", "erResp"], ["gcs", "erGcs"], ["pain", "erPain"],
] as const;

export function isClosed(v: Pick<ErVisit, "status">): boolean {
  return (ER_CLOSED as readonly string[]).includes(v.status);
}

/** Colour band for a triage level (1 = red … 5 = blue); untriaged is grey. */
export function triageColour(level: number | null): string {
  return ({ 1: "#b42318", 2: "#e8590c", 3: "#b08800", 4: "#2b8a3e", 5: "#1c7ed6" } as Record<number, string>)[
    level ?? 0] ?? "#6c757d";
}

/** Vitals form values (strings) → API object; blanks are omitted. */
export function vitalsPayload(form: Record<string, string>): Record<string, number> {
  const out: Record<string, number> = {};
  for (const [k] of VITAL_FIELDS) {
    const raw = (form[k] ?? "").trim();
    if (raw !== "" && Number.isFinite(Number(raw))) out[k] = Number(raw);
  }
  return out;
}

export function minutesSince(iso: string, now: Date = new Date()): number {
  return Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / 60000));
}

export type OtRoom = { id: string; branch_id: string; code: string; name: string; is_active: boolean };
export type OtChecklist = { phase: string; items: Record<string, boolean>; note: string;
  completed_by: string | null; completed_at: string };
export type OtNote = { id: string; note_type: string; text: string; created_by: string | null; created_at: string };
export type OtBooking = {
  id: string; branch_id: string; room_id: string; room_code: string; patient_id: string;
  patient_name: string; patient_uhid: string; admission_id: string | null; procedure_name: string;
  surgeon_user_id: string | null; surgeon_name: string; anaesthetist_name: string;
  anaesthesia_type: string; scheduled_start: string; scheduled_end: string;
  actual_start: string | null; actual_end: string | null; status: string; cancel_reason: string;
  notes: string; checklists: OtChecklist[]; op_notes: OtNote[]; next_checklist: string | null;
};
export const ANAESTHESIA = ["general", "spinal", "epidural", "regional", "local", "sedation", "none"] as const;
/** WHO surgical safety checklist — must match the API's OT_CHECKLIST. */
export const OT_CHECKLIST: Record<string, readonly string[]> = {
  sign_in: ["identity_confirmed", "site_marked", "consent_signed", "anaesthesia_check_done",
    "pulse_oximeter_on", "allergy_known", "airway_risk_assessed", "blood_loss_risk_assessed"],
  time_out: ["team_introduced", "patient_procedure_site_confirmed", "antibiotic_prophylaxis_considered",
    "critical_events_reviewed", "imaging_displayed_if_needed"],
  sign_out: ["procedure_recorded", "counts_correct", "specimen_labelled", "equipment_problems_addressed",
    "recovery_plan_reviewed"],
};
export const OT_NOTE_TYPES = ["operative", "anaesthesia", "post_op", "other"] as const;

export function allConfirmed(phase: string, ticks: Record<string, boolean>): boolean {
  return (OT_CHECKLIST[phase] ?? []).every((k) => ticks[k] === true);
}

/** "YYYY-MM-DDTHH:mm" from a datetime-local input → ISO string with the browser's offset. */
export function localToIso(local: string): string {
  return new Date(local).toISOString();
}

export type MarAdministration = { id: string; status: string; dose_given: string; administered_at: string;
  note: string; administered_by: string | null };
export type MarOrder = {
  id: string; admission_id: string; drug_id: string | null; drug_name: string; dose: string; route: string;
  frequency: string; prn: boolean; instructions: string; start_at: string; stop_at: string | null;
  status: string; stop_reason: string; prescribed_by: string | null; administrations: MarAdministration[];
};
export const MAR_ROUTES = ["oral", "iv", "im", "sc", "sl", "topical", "inhalation", "pr", "ng", "other"] as const;
export const IO_ROUTES = {
  intake: ["oral", "iv", "ng", "blood", "other"],
  output: ["urine", "drain", "vomit", "stool", "ng_aspirate", "other"],
} as const;
export type IoEntry = { id: string; kind: string; route: string; volume_ml: number; recorded_at: string;
  note: string; status: string; void_reason: string };
export type IoDay = { date: string; intake_ml: number; output_ml: number; balance_ml: number;
  by_route: Record<string, number>; entries: IoEntry[] };
export type CarePlan = { id: string; admission_id: string; problem: string; goal: string; interventions: string;
  evaluation: string; status: string; created_at: string; updated_at: string; resolved_at: string | null };

export function signedMl(n: number): string {
  return `${n > 0 ? "+" : ""}${n} ml`;
}
