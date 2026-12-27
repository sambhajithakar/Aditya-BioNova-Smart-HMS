# Master implementation plan

This plan builds on the existing architecture: FastAPI + PostgreSQL RLS, Next.js and
Flutter. Nothing is rebuilt. Each milestone ends with tests in CI, updated docs and a
milestone report. The live status is in `PENDING_TASKS.md`.

These rules hold throughout:
- synthetic data only
- no live payments or messaging
- no paid services, public deployment or Play Store release without the owner's approval
- nothing autonomous in clinical decisions
- no claim about hardware support without physical tests

## Phase A: pilot-capable product

### M9.0 Audit (done 2026-12-27)
- Deliverables: `PROJECT_STATUS_REPORT.md`, `MODULE_COMPLETION_MATRIX.md`, this plan,
  `PENDING_TASKS.md` and `OWNER_DECISIONS_REQUIRED.md`.

### M9.0b Stabilization (3–5 days)
- Idempotency-Key on POST /appointments, /encounters, /lab/orders, lab results,
  /follow-ups and refunds.
- Optimistic concurrency on PATCH /patients (`If-Match` / `X-Base-Version` → 412).
- The dispense branch picks the user's own branch first and ignores expired stock.
- CI runs `alembic downgrade base` then `upgrade head` (rollback tested).
- **Acceptance:** a regression test for each fix; full CI green.

### M9.0c Branch-scoped access (3–4 days)
- Members with a home branch, and without the owner, admin or auditor role, see and
  write only that branch's data.
- List filters by branch.
- **Acceptance:** a cross-branch denial test per module.

### M9.1 Pharmacy billing (2–3 weeks)
- Backend:
  - supplier master, purchase orders and goods receipts (GRN creates batches with
    MRP, selling price and barcode)
  - product settings (HSN, GST, margin, reorder level, drug schedule)
  - one-transaction sale: dispense, then tax invoice, then payments; prescription or
    OTC; walk-in customers
  - MRP cap; discount policy with an override permission
  - returns and credit notes with restock
  - cancellation
  - reports: sales, GST by rate and HSN, purchases, profit, expiry and low stock;
    a draft H1 register
- Web: point of sale, suppliers, purchase orders and GRN, reports; tax invoice
  print on A4 and 80 mm.
- **Acceptance:**
  - no negative stock
  - no second bill for a dispense
  - ledger invariant `balance = total − credited − paid`
  - idempotent sale and return
  - E2E sale → return → report
- **Before production:** an accountant reviews the GST invoice; a pharmacist and
  regulatory reviewer check the dispensing registers.

### M9.2 IPD billing (2–3 weeks)
- Owner-configurable tariff master: room categories, bed-day rule, doctor visits,
  services and packages; no prices hard-coded.
- Admission advances and deposits.
- Charges posted to the stay, including lab and pharmacy.
- Running bill, partial payments, discount approval.
- Discharge settlement with refund or credit note; itemized final invoice.
- Daily revenue and outstanding reports.
- **Acceptance:**
  - bed-day calculation tests, including the edge rules the owner chooses
  - the settlement balances
  - discounts above the limit are refused without approval

### M9.3 Laboratory commercial (1–2 weeks)
- Per-clinic price list and packages; lab invoice created from the order.
- Configurable reference ranges and flags.
- Critical-result alert with acknowledgement.
- Report PDF; analytics.
- HL7 / ASTM interface specification, with a simulator.

### M9.7 Android completion (3–4 weeks, plus device QA)
- Transient 409 handling.
- Background sync (WorkManager, within platform limits).
- Devanagari PDF font, thermal and A4 output, tablet layout, low-memory profile.
- Real-device checklist on 3–4 physical phones (needs the owner's budget).

### M9.12 Pilot deployment preparation (1–2 weeks, plus hosting)
- Private staging host with TLS, monitoring and alerts.
- Encrypted off-site backups; disaster-recovery test.
- Load test.
- Onboarding guide, user manual, pilot plan for 5–10 clinics.

**Gate for a supervised pilot:**
- M9.0 to M9.3, M9.7 and M9.12 are done.
- The owner has made the decisions in `OWNER_DECISIONS_REQUIRED.md` §A.

## Phase B: hospital completeness

### M9.4 Emergency and Operation Theatre (3–4 weeks)
- Emergency registration and triage; medico-legal case flag.
- OT schedule, checklist and records.

### M9.5 Nursing and ICU (2–3 weeks)
- Medication administration record (MAR), intake and output, care plans, ICU charting.

### M9.6 Documents and TPA (3–4 weeks)
- Discharge summary, certificates, referral letters.
- Insurance / TPA pre-authorization and claim tracking.
- Ambulance management; operational dashboards.

### M9.8 Patient portal and business features (3–5 weeks)
- Patient portal: OTP login (needs a messaging vendor), booking, prescriptions and
  reports.
- Digital queue display.
- Doctor performance, financial and profit reports.

## Phase C: smart HMS and integrations

### M9.9 AI (4–8 weeks)
- Provider adapters behind the existing gateway.
- Speech recognition and OCR evaluation on synthetic datasets.
- Accuracy reports with documented limitations.
- No identifiable patient data to unapproved providers.

### M9.10 Devices and ABDM (4–8 weeks)
- Glucometer (0x1808), thermometer (0x1809) and weighing scale (0x181D) parsers,
  simulated first.
- Hardware validation after the purchase is approved.
- ABDM / ABHA / FHIR architecture and sandbox flows, after registration.

### M9.11 Editions and pricing
- Feature matrix generated from tested features.
- Pricing options for the owner to approve.

## Phase D: commercial launch

Prerequisites:
- independent penetration test and OWASP ASVS L2 review
- DPDP review
- CDSCO opinion
- clinical safety review
- accountant review
- live gateway and messaging (with approval)
- Play Store release
- pilot results reviewed

The release candidate is cut only when every engineering gate in
`docs/RELEASE_READINESS.md` is green.
