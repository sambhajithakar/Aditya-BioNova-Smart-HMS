# Module completion matrix

**Last updated:** 2026-12-27, after M9.9 (local OCR with review) and M9.10 (FHIR R4 export; glucometer, thermometer and scale profiles)

**How to read it:**
- **Done** = acceptance criteria met *and* verified by an automated test or
  a recorded check.
- **%** = Done ÷ criteria, rounded to the nearest 5.
- A criterion that exists in code but has never been verified counts as **not done**.
- *Field* criteria (real phone, real printer, real hardware, accountant or
  clinician review) count only once a person has signed off. None has yet.
- This is **engineering completeness**, not clinical or legal approval.

| # | Module | Criteria | Done | % |
|---|---|---|---|---|
| 1 | Tenancy, auth, RBAC | 10 | 8 | 80 |
| 2 | Patients and registration | 6 | 5 | 85 |
| 3 | Appointments and queue | 7 | 6 | 85 |
| 4 | Consultation and e-prescription | 8 | 7 | 85 |
| 5 | OPD billing | 8 | 5 | 60 |
| 6 | Pharmacy: stock and dispensing | 7 | 7 | 100 |
| 7 | Pharmacy: commercial | 14 | 12 | 85 |
| 8 | Laboratory: workflow | 6 | 5 | 85 |
| 9 | Laboratory: commercial | 9 | 8 | 90 |
| 10 | IPD: clinical | 7 | 7 | 100 |
| 11 | IPD: billing | 13 | 13 | 100 |
| 12 | Hospital modules (ER, OT, MAR, TPA, certificates, ambulance) | 12 | 12 | 100 |
| 13 | Android app | 14 | 10 | 70 |
| 14 | Patient portal and business features | 12 | 12 | 100 |
| 15 | AI features | 7 | 4 | 55 |
| 16 | Medical devices and integrations | 9 | 6 | 65 |
| 17 | Communications | 4 | 2 | 50 |
| 18 | SaaS editions and subscription billing | 7 | 5 | 70 |
| 19 | Operations, CI and backups | 10 | 9 | 90 |
| 20 | Deployment and production readiness | 9 | 0 | 0 |

## Acceptance criteria

In each table, ✅ = met and verified · ⬜ = not met · 🧪 = met in code, but
field verification is still pending (counts as not done).

### 1. Tenancy, auth, RBAC: 8/10

| | Criterion |
|---|---|
| ✅ | Cross-tenant reads and writes are impossible (RLS tests) |
| ✅ | MFA (TOTP) works, with a per-role MFA policy |
| ✅ | Lockout and rate limits |
| ✅ | httpOnly session, CSP and security headers |
| ✅ | Every write is gated by a permission |
| ✅ | Audit log includes reads of patient data |
| ✅ | Invitations and password reset |
| ✅ | Session revocation |
| ⬜ | Branch-level access scoping |
| ⬜ | Custom roles (Enterprise) |

### 2. Patients and registration: 5/6

| | Criterion |
|---|---|
| ✅ | UHID allocation |
| ✅ | Duplicate detection and merge review |
| ✅ | Edits are audited |
| ✅ | Offline registration (Android) |
| ✅ | Search |
| ⬜ | Optimistic concurrency on edits (If-Match): fixed in M9.0b, pending CI |

### 3. Appointments and queue: 6/7

| | Criterion |
|---|---|
| ✅ | Double-booking guard |
| ✅ | Slots |
| ✅ | Queue tokens |
| ✅ | QR check-in |
| ✅ | Cancel and reschedule |
| ✅ | Mock reminders |
| ⬜ | Retry-safe appointment creation (Idempotency-Key): fixed in M9.0b, pending CI |

### 4. Consultation and e-prescription: 7/8

| | Criterion |
|---|---|
| ✅ | Vitals with validation |
| ✅ | Diagnosis |
| ✅ | Notes |
| ✅ | Explicit dose required before signing |
| ✅ | Signed prescriptions are immutable |
| ✅ | Print with the prescriber's registration number |
| ✅ | Allergy warnings |
| 🧪 | Printed on real printers |

### 5. OPD billing: 5/8

| | Criterion |
|---|---|
| ✅ | Totals computed on the server |
| ✅ | GST rate per line, tax after discount |
| ✅ | Payments with Idempotency-Key and no over-payment |
| ✅ | Ledger invariant |
| ✅ | Receipts |
| ⬜ | Credit notes |
| ⬜ | Refund retry safety: fixed in M9.0b |
| 🧪 | Tax invoice format reviewed by an accountant |

### 6. Pharmacy stock and dispensing: 7/7

| | Criterion |
|---|---|
| ✅ | Batches and expiry |
| ✅ | FEFO allocation with row locks |
| ✅ | Negative stock impossible (database constraint) |
| ✅ | Append-only stock ledger |
| ✅ | Dispense against a signed prescription, within its quantities |
| ✅ | Expiry and low-stock alerts |
| ✅ | GS1 barcode parsing (Android) |

### 7. Pharmacy commercial: 12/14

Evidence: `apps/api/tests/test_m91_pharmacy_billing.py` (16 tests) and `apps/web/e2e/pharmacy.spec.ts`.

| | Criterion |
|---|---|
| ✅ | Supplier master |
| ✅ | Purchase orders |
| ✅ | Goods receipt (GRN) creates batches with MRP and selling price |
| ✅ | HSN and GST per product |
| ✅ | Selling price capped at MRP; configurable margin |
| ✅ | Prescription-linked sale and OTC sale in one transaction (dispense + invoice + payment) |
| ✅ | Cash, UPI, card and split payments |
| ✅ | Discount policy with an approval permission |
| ✅ | No duplicate bill per dispense |
| ✅ | Returns with restock and credit note |
| ✅ | Cancellation |
| ✅ | Sales, GST, purchase and profit reports |
| 🧪 | A4 and 80 mm tax invoice print (browser render verified by E2E; a real thermal printer is not yet tested) |
| 🧪 | Scheduled drugs (H, H1, X) need a prescription; H1 register report (Rx rule tested; the register is a draft until a qualified reviewer approves it) |

### 8. Laboratory workflow: 5/6

| | Criterion |
|---|---|
| ✅ | Orders |
| ✅ | Specimen tracking and rejection |
| ✅ | Results |
| ✅ | Verify and release |
| ✅ | Amend with history |
| ⬜ | Reference ranges and flags configurable per organization |

### 9. Laboratory commercial: 8/9

| | Criterion |
|---|---|
| ✅ | Price list per clinic |
| ✅ | Packages (panels) |
| ✅ | Lab invoice created from the order |
| ✅ | Configurable ranges and flags |
| ✅ | Critical-result notification and acknowledgement (in-app list; no SMS) |
| ✅ | Report PDF and print (browser print; released results only) |
| ✅ | Analytics |
| ✅ | HL7 / ASTM interface contract (spec + endpoint + simulator; no physical analyzer) |
| 🧪 | Ranges validated by a pathologist |

Evidence: `tests/test_m93_lab_commercial.py` (10 tests), `e2e/lab-commercial.spec.ts`.

### 10. IPD clinical: 7/7

| | Criterion |
|---|---|
| ✅ | Wards and beds |
| ✅ | Admit, transfer and discharge with bed state |
| ✅ | Append-only nursing notes |
| ✅ | Bed board |
| ✅ | Medication administration record (MAR) |
| ✅ | Intake and output |
| ✅ | Discharge-summary template (signed after discharge, frozen) |

### 11. IPD billing: 13/13

| | Criterion |
|---|---|
| ✅ | Tariff master (owner-configurable) |
| ✅ | Room categories with daily bed charge |
| ✅ | Advances and deposits |
| ✅ | Doctor-visit charges |
| ✅ | Service and procedure charges |
| ✅ | Lab and pharmacy charges posted to the stay |
| ✅ | Packages |
| ✅ | Running bill |
| ✅ | Partial payments and outstanding balance |
| ✅ | Discount with role approval |
| ✅ | Discharge settlement |
| ✅ | Refunds and credit notes |
| ✅ | Revenue and outstanding reports |

Evidence: `tests/test_m92_ipd_billing.py` (12 tests) and `e2e/ipd-billing.spec.ts`.
The final-bill format and reports still await the accountant's review (owner decision A6).

### 12. Hospital modules: 12/12

| | Criterion |
|---|---|
| ✅ | Emergency registration and triage (incl. unidentified arrivals, MLC register) |
| ✅ | Operation Theatre scheduling (no double booking) |
| ✅ | Operation Theatre records (WHO checklist, immutable notes) |
| ✅ | ICU charting (hourly flowsheet, ventilator, infusions; immutable) |
| ✅ | Medication administration record (MAR) |
| ✅ | Care plans |
| ✅ | Intake and output |
| ✅ | Insurance / TPA (manual tracking of pre-auth → settlement; no portal) |
| ✅ | Discharge summary |
| ✅ | Certificates (sick leave, fitness; doctor signs with registration no.) |
| ✅ | Referral letters |
| ✅ | Ambulance management (fleet, trip log; no GPS) |

Evidence: `tests/test_m94_hospital_clinical.py`, `tests/test_m96_documents_tpa.py` (9 tests incl.
database guards), `e2e/hospital-clinical.spec.ts`, `e2e/hospital-documents.spec.ts`. Triage levels, checklists and MAR record what staff
decide; nothing is decided by the software. Clinical review of the forms is pending.

### 13. Android: 10/14

| | Criterion |
|---|---|
| ✅ | Three languages |
| ✅ | Encrypted store |
| ✅ | Offline outbox and sync |
| ✅ | Conflict screens |
| ✅ | Rural mode |
| ✅ | Role-based tabs |
| ✅ | Scanner (code level) |
| ✅ | Signed-release workflow |
| 🟡 | Background sync (WorkManager; not run on a device) |
| 🟡 | Devanagari font in PDFs (no OpenType shaping in `pdf`) |
| ✅ | Tablet layout (≥ 840 dp: emergency board, IPD worklist) |
| ✅ | Transient 409 handling |
| 🧪 | Real-device checklist completed |
| 🧪 | Real printers and scanners |

### 14. Patient portal and business features: 12/12

| | Criterion |
|---|---|
| ✅ | Dashboards |
| ✅ | Expense reports |
| ✅ | Staff permissions |
| ✅ | Multiple branches (create and manage) |
| ✅ | Subscription page and support tickets |
| ✅ | Patient portal login (phone + one-time code via the comms layer; own sessions) |
| ✅ | Portal: booking and cancelling (working hours, slot cap, 3 open bookings) |
| ✅ | Portal: signed prescriptions, released lab results, signed documents, bills |
| ✅ | Digital queue display (token, doctor, initials only) |
| ✅ | Doctor performance and financial reports (`report.finance`) |
| ✅ | Profit report (cash basis, pharmacy cost of goods, expenses) |
| ✅ | Onboarding guide (`docs/ONBOARDING_GUIDE.md`, with the user manual and Android install guide) |

### 15. AI features: 4/7

| | Criterion |
|---|---|
| ✅ | Governed gateway with metering, redaction and audit |
| ✅ | Forecasts with an evaluation |
| ✅ | Knowledge assistant with citations (keyword search) |
| ⬜ | Hosted language model behind the gateway |
| ⬜ | Speech recognition for Scribe (en / mr / hi) |
| ✅ | OCR for document extraction (local Tesseract, en/mr/hi; clinician review mandatory; synthetic CER in docs/AI_EVALUATION.md §8) |
| ⬜ | Published accuracy report on evaluation datasets (synthetic OCR and forecast evaluations exist; a field dataset of real documents is still needed) |

### 16. Devices and integrations: 6/9

| | Criterion |
|---|---|
| ✅ | BP and SpO2 parsers |
| ✅ | Device register |
| ✅ | Capture from the consultation |
| ✅ | Clinician review |
| ✅ | Glucometer, thermometer and weighing-scale profiles (server parsers and review pipeline; Android capture not yet) |
| ✅ | FHIR R4 export (`docs/FHIR.md`; structurally validated in tests) |
| ⬜ | ABDM sandbox (needs owner registration and credentials) |
| 🧪 | Hardware-validated models |
| 🧪 | Analyser interface |

### 17. Communications: 2/4

| | Criterion |
|---|---|
| ✅ | Templates |
| ✅ | Outbox and reminders |
| ⬜ | Real vendor |
| ⬜ | DLT-registered templates |

### 18. SaaS editions and billing: 5/7

| | Criterion |
|---|---|
| ✅ | 7 editions with entitlements |
| ✅ | Checkout |
| ✅ | Invoice |
| ✅ | Refunds |
| ✅ | AI credit packs |
| ⬜ | Prices approved |
| ⬜ | Live gateway (approval needed) |

### 19. Operations: 9/10

| | Criterion |
|---|---|
| ✅ | CI across all apps |
| ✅ | Docker |
| ✅ | Compose limits |
| ✅ | Image and dependency scans |
| ✅ | CodeQL |
| ✅ | SBOM |
| ✅ | Backups with off-site hook |
| ✅ | Restore drill |
| ✅ | Signed-release workflow |
| ⬜ | Migration downgrade exercised in CI (added in M9.0b) |

### 20. Deployment and production: 0/9

| | Criterion |
|---|---|
| ⬜ | Staging host |
| ⬜ | TLS |
| ⬜ | Monitoring and alerting |
| ⬜ | Off-site storage live |
| ⬜ | Disaster-recovery test |
| ⬜ | Load test |
| ⬜ | Penetration test |
| ⬜ | DPDP review |
| ⬜ | Pilot sign-off |
