# Pilot readiness report — V1.0 release candidate

**Date:** 2026-12-27 · **Version:** 1.0.0-rc1 · **Branch:** `claude/pensive-albattani-n0zcba`
(draft PR #1, not merged) · **Audience:** owner, pilot sites, reviewers.

## Verdict

| Use | Ready? |
|---|---|
| Demonstrations and staff training with **synthetic data** | **Yes** |
| A **supervised pilot** at 1–3 friendly sites using synthetic or test data, on owner-arranged private hosting | **Yes, once the "before the pilot" owner items below are done** |
| Real patient data | **No.** This needs the independent security, privacy (DPDP), clinical and regulatory reviews first. |
| Commercial sale or production use | **No.** The same reviews are needed, plus live payments, messaging and hosting decisions. |

This report does **not** claim commercial production readiness. The engineering work is
verified by automated tests on synthetic data. The human, legal and clinical gates
are open, and only people can close them.

## What the release contains

| Deliverable | Where |
|---|---|
| Web application (Next.js), all modules | `apps/web` |
| Backend API and database (FastAPI, PostgreSQL 16 with row-level security, 29 migrations) | `apps/api` |
| Android app (Flutter): offline outbox, background sync, three languages, rural mode, emergency board, nursing chart, tablet layout | `apps/mobile`; demo APK in the release package |
| Seven editions: Rural Clinic, Clinic Starter, Clinic Plus + AI, Multi-Specialty Clinic, Hospital Core, Hospital Advanced, Enterprise | `docs/COMMERCIAL_FEATURE_MATRIX.md` (generated from the enforced catalogue; prices are set by the owner, none hard-coded) |
| Deployment kit: Docker images, compose, backups, restore drill, monitoring check | `infra/`, `scripts/`, `DEPLOYMENT.md` |
| Documentation: user manual, onboarding guide, Android install guide | `docs/USER_MANUAL.md`, `docs/ONBOARDING_GUIDE.md`, `docs/ANDROID_INSTALL.md` |
| Test report, security self-assessment, module completion matrix | `TEST_RESULTS.md`, `docs/SECURITY_ASSESSMENT.md`, `MODULE_COMPLETION_MATRIX.md` |
| Demo kit (synthetic tenants, staff logins, LAN demo) | `docs/DEMO.md`, `scripts/seed_demo.py` |
| Release package with checksums | `scripts/make_release.sh` produces `dist/aditya-bionova-hms-1.0.0-rc1.zip` |

## Fit by facility type

| Facility | Suggested edition | Ready for pilot? | Notes |
|---|---|---|---|
| Rural clinic (1 doctor, patchy internet) | Rural Clinic | Yes | Android offline outbox and background sync, simplified rural mode, SMS (mock until a DLT provider is configured). |
| Private clinic | Clinic Starter / Clinic Plus + AI | Yes | OPD, queue, e-prescription, billing, pharmacy, patient portal (Plus). |
| Multi-specialty clinic | Multi-Specialty Clinic | Yes | Departments, multiple branches, lab, document OCR (review required), knowledge assistant. |
| Nursing home (10–30 beds) | Hospital Core | Yes | IPD admissions and beds, nursing chart and MAR, IPD billing with deposits and settlement, emergency, TPA tracking. |
| Hospital 30–200 beds | Hospital Advanced | Yes, with the most supervision | Adds OT, ICU flowsheet, FHIR export, forecasting and operations agents. Load testing at 200-bed scale is not done yet. |

## Evidence (automated, on synthetic data)

See [TEST_RESULTS.md](../TEST_RESULTS.md) for the full run. Summary at release:

- **API:** the full suite passes against real PostgreSQL with RLS on; coverage is about 94%. It includes tenant isolation, RBAC, immutable records, idempotency, money rules, FHIR validation and OCR.
- **Web:** typecheck, lint and 180 unit tests pass. **36 of 36** live browser end-to-end flows pass against the real API and database.
- **Android:** `flutter analyze` is clean and **307** tests pass. The release APK builds and is debug-signed.
- **Migrations:** the 0001→0029 round trip and the drift check are clean.
- **Backup and restore drill:** scripted and run in CI.
- **Security scans:** pip-audit and npm audit are clean. CodeQL, Trivy, SBOM and gitleaks run in CI.

## Module completeness

From [MODULE_COMPLETION_MATRIX.md](../MODULE_COMPLETION_MATRIX.md). A criterion is done only if it was verified.

| Module | % |
|---|---|
| Pharmacy (stock and dispensing), IPD clinical, IPD billing, hospital modules, patient portal and business features | 100 |
| Lab commercial | 90 |
| Patients, appointments and queue, consultation, pharmacy commercial, lab workflow | 85 |
| Tenancy and auth, operations and CI | 80–90 |
| Android app | 70 |
| SaaS editions and subscription billing | 70 |
| Medical devices and integrations | 65 |
| OPD billing | 60 |
| AI features | 55 |
| Communications | 50 |
| Deployment and production readiness | 0 (only owner and hosting gates remain open) |

## Before the pilot (owner)

1. **Hosting.** Choose private hosting (an India region is recommended), a domain and TLS. Then deploy with `DEPLOYMENT.md` Path A.
2. **Accounts.** Pick the pilot sites, appoint a pilot lead at each, and write a short pilot agreement that limits the pilot to synthetic or test data.
3. **Hardware.** Use the Android phones and printers the sites already have. Any Bluetooth device must be validated against the protocol in `docs/DEVICE_SUPPORT.md` before use. No device model is supported yet.
4. **Prices.** Set edition prices in the platform console, or run the pilot free. Prices are never hard-coded.
5. **Language review.** A native-speaker review of the Marathi and Hindi screens is recommended.

## Before real patient data (independent reviewers)

- Penetration test and OWASP ASVS L2 review
- DPDP Act 2023 privacy assessment: notice, consent, retention, breach process, processor agreements
- Clinical safety review: prescribing, dispensing registers (with a qualified pharmacist), device-reading review, AI scribe and OCR workflows
- CDSCO classification advice for device capture and the AI features
- Off-site immutable backups, monitoring and an incident-response plan on the chosen hosting

## Before commercial launch (owner)

- Razorpay live approval and the GST invoice format reviewed by an accountant
- SMS DLT registration and templates; WhatsApp and e-mail vendors
- An AI provider, only if wanted, with a DPA and India data residency. All AI today is local, statistical or rule-based.
- ABDM sandbox registration, if ABHA features will be sold
- Android release signing key held by the owner, and the Play Store listing

## Known limitations at this release

- No web sign-up page: tenants are created by the platform team, through the API or the seed.
- Medicine and lab-test catalogues are global; clinics cannot add their own entries yet.
- In Android PDFs, Devanagari prints letter by letter: conjuncts show a visible halant.
- Android background sync and the Keystore are not yet tested on a real device.
- OCR accuracy figures come from clean synthetic renders. Real photos will do worse, which is why every OCR result must be reviewed.
- Speech recognition for the Scribe and a hosted language model are not built; both need provider decisions.
