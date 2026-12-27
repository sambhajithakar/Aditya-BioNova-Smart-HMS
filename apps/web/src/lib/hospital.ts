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

// --- M9.6 ------------------------------------------------------------------------------

/** Document fields per kind (true = required before signing); mirrors the API's DOC_FIELDS. */
export const DOC_FIELDS: Record<string, Record<string, boolean>> = {
  discharge_summary: { diagnosis: true, presenting_complaints: false, history: false, examination: false,
    investigations: false, course_in_hospital: true, procedures: false, condition_at_discharge: true,
    medications_on_discharge: false, advice: true, follow_up: false },
  sick_leave_certificate: { diagnosis: true, rest_from: true, rest_to: true, remarks: false },
  fitness_certificate: { diagnosis: false, fit_from: true, fit_for: true, remarks: false },
  referral_letter: { referred_to: true, urgency: true, reason: true, clinical_summary: true,
    investigations: false, treatment_given: false },
};
export const DOC_DATE_FIELDS = new Set(["rest_from", "rest_to", "fit_from"]);
export const DOC_KINDS = Object.keys(DOC_FIELDS);
export const DOC_PRINT_TITLES: Record<string, string> = {
  discharge_summary: "DISCHARGE SUMMARY / डिस्चार्ज सारांश / डिस्चार्ज सारांश",
  sick_leave_certificate: "MEDICAL CERTIFICATE (SICK LEAVE) / वैद्यकीय प्रमाणपत्र (रजा) / चिकित्सा प्रमाणपत्र (अवकाश)",
  fitness_certificate: "FITNESS CERTIFICATE / तंदुरुस्ती प्रमाणपत्र / फिटनेस प्रमाणपत्र",
  referral_letter: "REFERRAL LETTER / संदर्भ पत्र / रेफ़रल पत्र",
};

export type ClinicalDoc = {
  id: string; patient_id: string; patient_name: string; patient_uhid: string; admission_id: string | null;
  doc_number: string; kind: string; content: Record<string, string>; status: string; signed_at: string | null;
  signer_name: string; signer_registration: string; void_reason: string; created_at: string; updated_at: string;
  missing: string[]; organization_name: string; admitted_at: string | null; discharged_at: string | null;
};

/** Required fields still empty (client-side mirror of the API's check). */
export function docMissing(kind: string, content: Record<string, string>): string[] {
  return Object.entries(DOC_FIELDS[kind] ?? {}).filter(([k, req]) => req && !(content[k] ?? "").trim()).map(([k]) => k);
}

export type Payer = { id: string; name: string; kind: string; contact: string; is_active: boolean };
export type Policy = { id: string; patient_id: string; payer_id: string; payer_name: string; policy_number: string;
  member_id: string; holder_name: string; valid_from: string | null; valid_to: string | null;
  sum_insured: number | null; is_active: boolean };
export type ClaimEvent = { from_status: string; to_status: string; amount: number | null; note: string; created_at: string };
export type Claim = {
  id: string; admission_id: string; policy_id: string; claim_number: string; payer_reference: string; status: string;
  estimated_amount: number | null; preauth_approved_amount: number | null; claimed_amount: number | null;
  settled_amount: number | null; deduction_amount: number | null; diagnosis: string; procedure: string;
  created_at: string; updated_at: string; patient_name: string; patient_uhid: string; payer_name: string;
  policy_number: string; next_statuses: string[]; events: ClaimEvent[];
};
/** Statuses where the payer decides an amount (the form asks for it). */
export const CLAIM_AMOUNT_STATUSES = new Set(["preauth_requested", "preauth_approved", "claim_submitted", "settled"]);
export const CLAIM_NOTE_STATUSES = new Set(["preauth_rejected", "claim_rejected", "query", "cancelled"]);

export type Ambulance = { id: string; branch_id: string; vehicle_number: string; label: string; vehicle_type: string;
  status: string; driver_name: string; driver_phone: string };
export type Trip = {
  id: string; branch_id: string; trip_number: string; trip_type: string; ambulance_id: string | null;
  vehicle_number: string; patient_id: string | null; er_visit_id: string | null; caller_name: string;
  caller_phone: string; pickup_location: string; destination: string; patient_description: string; status: string;
  requested_at: string; dispatched_at: string | null; arrived_at: string | null; completed_at: string | null;
  cancel_reason: string; odometer_start: number | null; odometer_end: number | null; notes: string;
};
export type IcuObs = { id: string; observed_at: string; vitals: Record<string, number>;
  ventilator: Record<string, string | number>; infusions: { drug: string; rate: number; unit: string }[];
  note: string; recorded_by: string | null; status: string; void_reason: string };
