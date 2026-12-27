# Project status report: Aditya BioNova Smart HMS

**Audit date:** 2026-12-27
**Branch:** `claude/pensive-albattani-n0zcba`, draft PR #1, not merged into `main`
**Commits ahead of `main`:** 127

**Verdict:** suitable for **guided demonstrations on synthetic data**. **Not ready**
for a supervised pilot with real patients, and **not production-ready**. The
reasons are in §11 and §12.

**Evidence rules.** Every status here comes from one of:
- tests run during this audit, on this machine or in CI
- reading the code, with file references kept in `docs/audit/`
- the CI run on the audited head

A feature that is built but has never run where it matters is marked
**NOT TESTED**, not complete.

## 0. Evidence collected in this audit

| Check | Where | Result |
|---|---|---|
| API test suite: pytest on PostgreSQL 16 with RLS on, via the `hms_app` role | local | 355 tests pass (353 existing + 2 added on 25 Dec), coverage 94.4% |
| Web unit tests (vitest) | local | 160/160 |
| Flutter analyze / tests | local, Flutter 3.47.7 | clean / 237/237 |
| E2E: Playwright, live web + API + PostgreSQL, nothing mocked | CI run on `cc097ba` | pass (29 specs) |
| Backup → off-site hook → freshness check → restore drill | CI and local | pass; fingerprints identical |
| Docker build, compose smoke, demo-kit smoke, Trivy image scan | CI | pass |
| pip-audit, npm audit, Trivy on lock files, gitleaks | CI | pass |
| CodeQL workflow (Python, TypeScript, Actions) | CI | runs pass |

### The "failing check" you saw, reconciled

The failing "CodeQL" check is **not a workflow**. It is the results check
posted by the GitHub Advanced Security app, and it fails while any
code-scanning alert is open.

- **On `cc097ba`:** exactly one alert was open. It is a reviewed false
  positive on the rate-limit HMAC; the analysis is on PR #1.
- **In `0057c98`:** it is suppressed inline with a `codeql[...]` comment that
  gives the reason.
- **Real alerts:** the other 20 from the first scan were real or test-only,
  and were fixed in `cc097ba`.

Every Actions workflow job on `cc097ba` is green.

## 1. Completed modules

COMPLETE means: built for its current scope, covered by automated tests,
and exercised with synthetic data. It does not mean clinically validated.

| Area | Modules |
|---|---|
| Platform | Multi-tenant isolation (PostgreSQL RLS on 70 of 71 tenant tables, app role owns no tables); auth with httpOnly sessions, TOTP MFA, lockout and rate limits; RBAC with 9 roles; audit log including reads of patient data; organization, branch and member admin; 7 editions with entitlements; platform console; support tickets; Smart Setup |
| Clinic (OPD) | Patient registration with UHID and duplicate review; appointments and slots; OPD queue with QR check-in; consultation (vitals, diagnosis, notes); e-prescription (sign, print); OPD invoices, payments, refunds and receipts; follow-ups |
| Pharmacy (stock side) | Batches, expiry and FEFO dispensing; append-only stock ledger; negative stock impossible (database constraint); alerts; general inventory; expenses |
| Laboratory (workflow side) | Orders, specimens, results, verify / release / amend |
| IPD (clinical side) | Wards, beds, admission, transfer, discharge; append-only nursing notes |
| Android | Encrypted offline store, PIN lock, offline outbox with sync and conflict screens, Rural Clinic mode, English / मराठी / हिंदी, role-based tabs, LAN demo build |
| Devices (simulated) | Bluetooth SIG parsers; device register; capture from consultation; clinician accept/reject. **Simulated devices only** |
| Operations | CI (11 jobs plus CodeQL), Docker images, compose stack with limits, demo kit, backup / off-site hook / monitoring / restore drill, Dependabot, SBOM, Android release workflow |

## 2. Partially completed modules

| Module | What exists | Gap |
|---|---|---|
| OPD billing | Invoices, GST rate per line, payments, refunds | Patient-side tax invoice format not reviewed by an accountant; no e-invoicing (IRN); no credit notes |
| Pharmacy commercial | Stock and dispensing | **No sale invoice.** Dispenses are valued at purchase cost (`services/pharmacy.py:158`). No MRP, HSN, GST, barcode, supplier master, purchase orders, GRN, returns or credit notes |
| IPD commercial | Admissions | **No IPD billing:** no tariffs, bed-day charges, deposits, running bill or settlement |
| Laboratory commercial | Test catalogue (global) | No per-clinic pricing or packages, no lab billing link; flags and reference ranges not configurable per organization; no critical-result workflow; basic print only |
| Nursing | Append-only notes | No medication administration record (MAR), intake/output or care plans |
| AI | Gateway, metering, redaction, audit | Copilot and Scribe use rule-based or mock engines; no speech recognition, OCR or embeddings; no hosted model |
| Communications | Templates, reminders, outbox | Mock delivery only; no vendor |
| SaaS billing | Plans, checkout, invoices, refunds | Simulator only; prices not set |
| Android printing | Draft PDF | No Devanagari font in PDFs; real printers not tested |
| Branch administration | Branches exist; `memberships.branch_id` exists | **No branch-level authorization** (§4) |

## 3. Missing modules

- Emergency / triage, Operation Theatre, ICU charting
- Insurance / TPA
- Discharge-summary template, medical certificates, referral letters
- Ambulance management
- Patient portal
- ABDM / ABHA, FHIR
- Analyser interfaces (HL7 / ASTM)
- Glucometer, thermometer and weighing-scale profiles
- Purchase orders, suppliers master, pharmacy returns
- Audit-log export; custom roles
- Background sync on Android; tablet-specific layouts
- Production hosting, TLS, monitoring and alerting

## 4. Bugs and technical debt (found in this audit)

Sources: an independent code-reading pass, kept with file:line references in
the audit notes, plus this session's checks.

| Sev | Finding | Plan |
|---|---|---|
| HIGH | No branch-level authorization: every user sees all branches of the organization (`deps.py`; `membership.branch_id` is used only in `/auth/me`) | M9.0c: optional branch scoping per member |
| HIGH | `POST /appointments` has no Idempotency-Key, but the Android outbox retries it: a retry creates a duplicate when no doctor is chosen | M9.0b (fixed in this milestone) |
| HIGH | `PATCH /patients/{id}` is last-write-wins: the app sends `X-Base-Version`, the API ignores it, so offline edits can overwrite each other | M9.0b (fixed) |
| HIGH | Pharmacy sales are not billed; dispenses are valued at cost | M9.1 |
| MEDIUM | `POST /encounters`, `/lab/orders`, `/lab/orders/{id}/results`, `/follow-ups` and refunds have no Idempotency-Key. A retried refund can pay out twice, up to the payment amount | M9.0b (fixed) |
| MEDIUM | A dispense without `branch_id` can pick any branch, including one whose only stock is expired (`pharmacy.py:_infer_branch`) | M9.0b (fixed) |
| MEDIUM | Android labels every 409 a "version conflict", including transient "in progress" replies | M9.7 (Android) |
| MEDIUM | No CI step runs `alembic downgrade`, so rollback is untested | M9.0b (fixed: CI round-trip) |
| MEDIUM | List endpoints and reports are organization-wide, with no branch filter | M9.0c |
| LOW | Permission `org.transfer_ownership` is seeded but unused; members can be assigned an inactive branch; an idempotent replay is scoped per organization, not per user | Backlog |

No TODO / FIXME / HACK markers exist in `apps/`.

## 5. Real versus simulated

The full table is in `docs/MODULE_STATUS.md`.

- **Real logic and real database writes:** everything in §1.
- **Simulated:**
  - Bluetooth readings (in-app simulator; no hardware purchased)
  - SaaS payments (in-process simulator; live payments are refused at startup)
  - patient payments: recorded only, no gateway
- **Mock:**
  - E-mail, SMS and WhatsApp: outbox only, nothing delivered
  - Copilot and Scribe: rule-based engines
  - Knowledge assistant: keyword search, no embeddings
  - Forecasts: statistical only

## 6. Web application

- 47 pages, Next.js 15.5.31.
- Typecheck, lint, 160 unit tests and the production build are clean.
- 29 E2E specs pass in CI against a live API and database.
- English / मराठी / हिंदी. Installable PWA with an offline banner; the web app
  does not save work offline.
- Accessibility basics are covered by E2E: skip link, keyboard shortcuts,
  390 px layout.

## 7. Android application

- Flutter 3.47.7; 23 screens; analyzer clean; 237 widget and unit tests.
- Release APK builds in CI (debug-signed demo, about 77 MB).
- An owner-signed release workflow exists; it has not been run, because no
  key is set.

**NOT TESTED on a physical phone.** The rendered screenshots came from
Flutter's test engine, not a phone or emulator.

Gaps:
- background sync
- Devanagari font in PDFs
- tablet layouts
- real printer and scanner tests
- transient 409 handling (§4)

## 8. API and database

- 36 routers, 248 endpoints, 86 tables, 19 migrations with a single head (0019).
- `alembic check` shows no drift between the models and the migrations.
- Ledgers are append-only, enforced by triggers, for money, stock, audit and
  device readings.
- Every migration has a real `downgrade()`. Rollback was not exercised in CI
  before this milestone.

## 9. GitHub Actions and security scans

- **Workflows:** `ci.yml` (11 jobs, weekly scheduled run), `codeql.yml`,
  `android-release.yml` (manual).
- **Runners:** pinned to `ubuntu-24.04`.
- **Status on `cc097ba`:** every job passes.
- **Code scanning:** one false-positive alert, resolved in `0057c98`.

## 10. Completion by module

Percentages are **acceptance criteria met and verified ÷ total**; see
`MODULE_COMPLETION_MATRIX.md`. They measure engineering completeness only. No
module is clinically or legally validated.

## 11. Remaining before a supervised pilot (synthetic data first)

1. **Stabilization:** fix the HIGH and MEDIUM findings in §4 (M9.0b/c).
2. **Pharmacy billing (M9.1)** and **IPD billing (M9.2)**, because pilots
   bill patients.
3. **Lab commercial basics (M9.3):** pricing, billing link, configurable
   ranges and flags.
4. **Android on real phones (M9.7):** the device QA checklist on 3–4
   physical phones; Devanagari PDFs; transient 409 handling.
5. **Staging:** a private staging host with TLS, monitoring, encrypted
   off-site backups and a tested restore (M9.12). Needs the owner's hosting
   decision.
6. **Pilot material:** onboarding guide, user manual, support process,
   pilot plan.
7. **Owner decisions:** prices, messaging vendor, and whether the pilot uses
   synthetic or consented real data (see `OWNER_DECISIONS_REQUIRED.md`).

## 12. Remaining before commercial production

Everything in §11, plus:
- independent penetration test and OWASP ASVS L2 review
- DPDP Act review: consent, retention, breach process
- CDSCO opinion on device capture and AI features
- clinical safety review of the workflows
- accountant review of the GST invoices; e-invoicing if applicable
- load test at the target scale
- live payment gateway (with approval)
- messaging vendor with DLT registration
- Play Store release with the owner's key
- ABDM certification, if ABHA features are sold
- 5–10 clinic pilot results reviewed

## 13. Dependencies, effort and owner decisions

Effort is engineering time for one developer working with this assistant,
excluding external reviews.

| Milestone | Effort | Depends on |
|---|---|---|
| M9.0b/c stabilization | 3–5 days | — |
| M9.1 pharmacy billing | 2–3 weeks | M9.0b |
| M9.2 IPD billing | 2–3 weeks | M9.1 (credit notes) |
| M9.3 lab commercial | 1–2 weeks | M9.1 |
| M9.4–M9.6 hospital modules | 6–10 weeks | M9.2 |
| M9.7 Android completion | 3–4 weeks, plus device QA | test phones (owner budget) |
| M9.8 patient portal and business features | 3–5 weeks | messaging vendor for OTP |
| M9.9 AI completion | 4–8 weeks | AI provider decision |
| M9.10 devices and ABDM | 4–8 weeks | hardware purchase; ABDM sandbox registration |
| M9.12 deployment preparation | 1–2 weeks, plus hosting | hosting decision and budget |

Owner decisions: see `OWNER_DECISIONS_REQUIRED.md`.

## 14. Milestone plan

See `MASTER_IMPLEMENTATION_PLAN.md`; the live tracker is `PENDING_TASKS.md`.
