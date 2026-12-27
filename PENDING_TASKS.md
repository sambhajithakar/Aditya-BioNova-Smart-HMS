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
  - One false positive remained; it is now suppressed inline (`0057c98`).
- ✅ Audit documents: status report, module matrix, master plan, owner decisions, this tracker.

## M9.0b Stabilization
- 🔨 Idempotency-Key on POST /appointments, /encounters, /lab/orders, lab results, /follow-ups and refunds
- 🔨 Optimistic concurrency on PATCH /patients/{id} (412 on a stale version)
- 🔨 Dispense branch inference: the user's own branch first; expired stock ignored
- 🔨 CI: alembic downgrade-to-base then upgrade round trip

## M9.0c Branch-scoped access
- ⏳ Home-branch scoping for staff; branch filters on lists and reports

## M9.1 Pharmacy billing
- ⏳ Backend:
  - migration 0020
  - suppliers, purchase orders, GRN
  - products (HSN, GST, margin, schedule)
  - sale, returns, credit notes
  - reports
- ⏳ Web: point of sale, suppliers, purchase orders and GRN, reports; A4 and 80 mm print
- ⏳ E2E
- ⛔ Accountant review of the invoice format (A6); regulatory review of the registers (B6)

## M9.2 IPD billing
- ⏳ Tariff master, deposits, running bill, packages, settlement, reports
- ⛔ Default bed-day rule (A4); configurable meanwhile

## M9.3 Lab commercial
- ⏳

## M9.4 – M9.6 Hospital modules
- ⏳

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
