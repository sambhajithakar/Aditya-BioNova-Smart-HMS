/**
 * Patient-portal client (M9.8). The portal has its own short-lived bearer token
 * (never the staff session); it lives in sessionStorage so closing the tab signs
 * the patient out.
 */
export type PortalPatient = { id: string; uhid: string; full_name: string; gender: string;
  date_of_birth: string | null };
export type PortalBranch = { id: string; name: string; address: string | null; phone: string | null };
export type PortalMe = { organization_name: string; phone_masked: string; patients: PortalPatient[];
  branches: PortalBranch[] };
export type PortalSlot = { starts_at: string; ends_at: string; available: boolean };
export type PortalAppointment = { id: string; patient_id: string; branch_name: string; starts_at: string;
  ends_at: string; status: string; reason: string; booked_online: boolean };
export type PortalRx = { id: string; signed_at: string | null; prescriber_name: string; diagnosis_text: string;
  advice: string; follow_up: string;
  items: { drug: string; dose: string; route: string; frequency: string; duration_days: number;
    instructions: string }[] };
export type PortalLab = { order_id: string; test_name: string; value: string; unit: string;
  reference_range: string; flag: string; released_at: string | null };
export type PortalDoc = { id: string; doc_number: string; kind: string; signed_at: string | null;
  signer_name: string; content: Record<string, string> };
export type PortalInvoice = { id: string; invoice_number: string; invoice_kind: string; issued_at: string | null;
  total: number; amount_paid: number; balance: number; status: string };

export class PortalError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

const key = (slug: string) => `hms_portal_${slug}`;

export function portalToken(slug: string): string | null {
  try { return window.sessionStorage.getItem(key(slug)); } catch { return null; }
}
export function setPortalToken(slug: string, token: string | null): void {
  try {
    if (token) window.sessionStorage.setItem(key(slug), token);
    else window.sessionStorage.removeItem(key(slug));
  } catch { /* storage disabled: the session lasts for this page only */ }
}

/** Only lowercase letters, digits and hyphens — a slug never carries a path. */
export function safeSlug(slug: string): string | null {
  return /^[a-z0-9-]{3,63}$/.test(slug) ? slug : null;
}

export async function portalFetch<T>(slug: string, path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body) headers["Content-Type"] = "application/json";
  const tok = portalToken(slug);
  if (tok) headers.Authorization = `Bearer ${tok}`;
  const res = await fetch(`/api/v1/portal/${slug}${path}`, { ...init, headers, credentials: "omit" });
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = (body as { detail?: unknown }).detail;
    throw new PortalError(res.status, typeof d === "string" ? d : res.statusText);
  }
  return body as T;
}

/** Group a day's slots by hour for a compact picker. */
export function slotsByHour(slots: PortalSlot[], tz?: string): [string, PortalSlot[]][] {
  const groups = new Map<string, PortalSlot[]>();
  for (const s of slots.filter((x) => x.available)) {
    const h = new Date(s.starts_at).toLocaleTimeString("en-IN", { hour: "2-digit", hour12: false, timeZone: tz });
    groups.set(h, [...(groups.get(h) ?? []), s]);
  }
  return [...groups.entries()];
}
