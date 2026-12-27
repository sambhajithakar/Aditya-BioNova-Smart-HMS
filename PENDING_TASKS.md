# Milestone tracker

**Legend:**
- ✅ verified: done, with tests passing in CI
- 🔨 in progress
- ⏳ pending
- ⛔ blocked: owner decision, money or external party (see `OWNER_DECISIONS_REQUIRED.md`)

**Last updated:** 2026-12-27

## M9.0 Audit
- ✅ Fresh test evidence:
  - API 355 tests, coverage 94.4%
  - web 160 unit tests
  - Flutter 237 tests, analyzer clean
  - CI fully green on `cc097ba`
- ✅ Reconciled the "failing CodeQL check":
  - It is the GitHub Advanced Security results check, which fails while any alert is open.
  - One false positive remained. The inline suppression (`0057c98`) was NOT honoured by this
    CodeQL setup; the key derivation was rewritten instead (`bd80a4a`). Confirm on the next CI run.
- ✅ Audit documents: status report, module matrix, master plan, owner decisions, this tracker.

## M9.0b Stabilization
- ✅ Idempotency-Key on POST /appointments, /encounters, /lab/orders, lab results, /follow-ups and refunds
- ✅ Optimistic concurrency on PATCH /patients/{id} (412 on a stale version)
- ✅ Dispense branch inference: the user's own branch first; expired stock ignored
- ✅ CI: alembic downgrade-to-base then upgrade round trip

## M9.0c Branch-scoped access
- ✅ (`f923694`) Enforced in PostgreSQL: a RESTRICTIVE RLS policy on the 16 tables
  with `branch_id`. Staff with a home branch (not owner, admin or auditor) read and
  write only that branch; numbering stays unique across branches; `GET /branches`
  shows only the home branch to them. Test: `test_m90c_branch_scope.py`.
- Limitation: child rows without their own `branch_id` (invoice items, charges)
  follow their parent through the API, not through their own policy.

## M9.1 Pharmacy billing
- ✅ Backend (`c254792`):
  - migration 0021
  - suppliers, purchase orders, GRN
  - products (HSN, GST, margin, schedule)
  - GST-inclusive sales, returns, credit notes, cancel
  - reports
  - 16 API tests; full suite passes, coverage 94.40%
- ✅ Web (`015f20b`):
  - counter sale, sales and returns, purchasing, reports, pricing setup
  - A4 and 80 mm tax invoice print
  - 141 strings × 3 languages (the commit message says 150; 141 is correct)
- ✅ E2E: `e2e/pharmacy.spec.ts` on a live stack; full E2E suite 30/30 locally
- ✅ Android: counter sale and sales list (worker commits `4ed196e`, `c65ada6`;
  flutter analyze clean, 250 tests). Not yet run on a physical device.
- ⛔ Accountant review of the invoice format (A6); regulatory review of the H1 register (B6)
- ⛔ Real 80 mm thermal printer test (needs hardware on site)

## M9.2 IPD billing
- ✅ Backend (`dfce5a8`):
  - migration 0022 (settings, tariff, room category per ward, packages, charges,
    advances, discounts, one final invoice per stay); RLS and guard triggers
  - bed-day engine: calendar day or 24-hour blocks with grace; transfers split days
  - charges: tariff, ad-hoc, lab orders (lab tariff), ward dispenses (pharmacy price), voids
  - advances and refunds; discounts within the owner's limit, approved by a second person
  - settlement: frozen IPD invoice, advance applied, excess refunded, partial payment;
    credit notes with refunds; revenue and outstanding reports
  - 12 API tests; full suite 389 passed, coverage 94.27%
- ✅ Web (`86530ce`):
  - billing desk, running bill, tariff and rules, reports, trilingual A4 final bill
  - 150 strings × 3 languages; 4 unit tests
- ✅ E2E: `e2e/ipd-billing.spec.ts` on a live stack; full E2E suite 31/31 locally
- ✅ Android: IPD worklist and running bill (post/void charge, advance); settlement
  stays on the web. Not yet run on a physical device.
- ⏳ Branch-scoped billing access (M9.0c)
- ⛔ Default bed-day rule (A4): no default is shipped; the owner must save one before
  bed charges appear
- ⛔ Accountant review of the final-bill format and the reports (A6)
- ⏳ Not in scope yet: TPA / insurance claims (M9.5)

## M9.3 Lab commercial
- ✅ Backend: migration 0024 (lab prices, panels, reference ranges, critical
  acknowledgements, order→invoice link); invoice issued from an order at the
  organization's prices (panels as one line, unpriced tests refused, once per order,
  idempotent); results flagged against sex/age ranges (a computed flag only raises
  severity); critical list + immutable acknowledgement; analytics (volume, top tests,
  median turnaround, critical, revenue); HL7 ORU^R01 / ASTM import endpoint with
  `scripts/lab_analyzer_simulator.py` and `docs/LAB_INTERFACE.md`. 10 API tests.
- ✅ Web: prices/panels/ranges page, critical results page, analytics page, "bill this
  order" box on the order screen, trilingual printed report (released results only).
  80 strings × 3 languages; 3 unit tests; E2E `e2e/lab-commercial.spec.ts`.
- ⛔ Pathologist review of the report format and of any ranges the owner enters (B-list).
- ⛔ Analyzer compatibility: not tested on any physical analyzer or middleware.

## M9.4 – M9.6 Hospital modules
- ✅ M9.4 Emergency: registration (identified or not, idempotent), staff-recorded triage
  1–5 with vitals, board ordered by triage, treatment/observation, medico-legal case
  (cannot be un-marked, DB trigger), disposition closes the visit, patient linking,
  MLC register. Migration 0025.
- ✅ M9.4 Operation theatre: rooms, schedule, no overlapping bookings per room, WHO
  surgical safety checklist in order with every item confirmed, start/complete gates,
  immutable operative/anaesthesia notes, cancellation with reason.
- ✅ M9.5 Nursing: MAR (doctor writes and stops; immutable doses given/held/refused/
  missed with reason; idempotent), intake/output with daily balance and voids, care
  plans. Web `/er`, `/ot`, `/ipd/nursing`; 189 strings × 3 languages.
- ✅ Demo seed: synthetic ER visits, theatre, booking, MAR, I/O and a care plan for the
  hospital tenant.
- ✅ M9.6 (migration 0026): clinical documents — discharge summary, sick-leave and fitness
  certificates, referral letter (draft → doctor signs with registration number → frozen by
  trigger; void with reason; trilingual print with DRAFT/VOID watermark); insurance/TPA
  payers, policies, claim per admission with an enforced status flow (pre-auth, query,
  submission, settlement with derived deduction; append-only events; tracking only, no
  portal); ambulance fleet and trip log (vehicle busy while dispatched); ICU flowsheet
  (vitals, ventilator, infusions; immutable, void with reason). Web `/documents`, `/tpa`,
  `/ambulance`, ICU section on `/ipd/nursing`, `/print/document/[id]`.
- ✅ M9.8 (migration 0027): patient portal at `/portal/<hospital>` — mobile number +
  6-digit code (mock SMS in development; same reply for unknown numbers; 3 codes per
  15 min, 5 attempts, 5-minute life), its own hashed 12-hour sessions bound to one
  organization; family members sharing a phone; booking within working hours and slot
  capacity (max 3 open online bookings), cancel; signed prescriptions, released lab
  results, signed documents, issued bills; every view audited; edition feature
  `patient_portal`. Waiting-room display `/queue/display` (token, doctor, initials).
  Doctor performance and profit report `/reports/advanced` (`report.finance`).
- ⛔ Owner: live SMS provider and DLT template for the portal code (B-list); online
  payment in the portal is not offered (needs a payment gateway and approval).
- ✅ M9.10 (migration 0028): FHIR R4 read API — `metadata`, `Patient` read and search
  by UHID, `Patient/$everything` (Patient, Encounter, Observation with LOINC, Condition
  with ICD-10, AllergyIntolerance, MedicationRequest, DiagnosticReport); validated
  against the `fhir.resources` R4B models in tests; `fhir.read` permission and audit.
  Bluetooth SIG Glucose (0x2A18), Health Thermometer (0x2A1C) and Weight Scale
  (0x2A9D) parsers feeding the existing clinician-review pipeline; glucose vital
  `blood_glucose_mg_dl`. Server-side only (no hardware tested).
- ⏳ Android capture for the three new device profiles (Dart parser parity).
- ⛔ Owner: ABDM sandbox registration and credentials; terminology licence choice
  (SNOMED CT via NRCeS).
- ✅ M9.9 (migration 0029): local OCR of paper documents (Tesseract en/mr/hi on
  the server, image not stored, text encrypted, clinician must compare and accept;
  gateway-audited, zero credits). Web page "Scan paper document". Synthetic
  evaluation in docs/AI_EVALUATION.md §8. CI and the API image install Tesseract.
- ✅ Release docs: USER_MANUAL, ONBOARDING_GUIDE, ANDROID_INSTALL, SECURITY_ASSESSMENT.
- ✅ Fixes from the documentation review: the billing screen pre-fills the Smart
  Setup consultation fee; Smart Setup notes on split hours and online booking
  corrected; DEMO.md "not built" list corrected.
- ⏳ Gaps found while writing the manual (not built yet):
  - no web sign-up page (a tenant is created through `POST /auth/register` or the demo seed)
  - medicine and lab-test catalogues are global; a clinic cannot add its own entries
  - no working-hours editor under branch settings (only in Smart Setup)
- ⛔ Owner: field OCR evaluation on de-identified real documents (governance approval).
- ⛔ Owner/legal: certificate wording and the medical-council registration field; insurer
  and TPA forms (each payer has its own) — B-list.
- ⛔ Clinical review of the triage scale wording, checklist items and MAR form (B-list).

## M9.7 Android completion
- ⏳ Code items
- ⛔ Real-device QA (A7)

## M9.8 Portal and business features
- ⏳
- ⛔ OTP login needs a messaging vendor (B2)

## M9.9 AI
- ⏳ Evaluation datasets on synthetic data
- ⛔ Provider (B3)

## M9.10 Devices and ABDM
- ⏳ Simulated profiles
- ⛔ Hardware (B4); ABDM sandbox (B8)

## M9.11 Editions and pricing
- ⏳ Matrix
- ⛔ Price approval (A8)

## M9.12 Deployment preparation
- ⏳ Configurations and documents
- ⛔ Hosting (A1); off-site storage (A2)
