# Security assessment — V1.0 release candidate (engineering self-assessment)

**Date:** 2026-12-27 · **Branch:** `claude/pensive-albattani-n0zcba` (draft PR #1) · **Scope:**
API, web, Android app, database, CI/CD, deployment kit.

> This is an **internal engineering self-assessment**, not an independent audit or a
> penetration test. It makes no claim of DPDP Act 2023, ABDM, CDSCO, ISO 27001 or
> any other compliance. An independent security review and penetration test are
> required before real patient data is stored (see "Open gates").
> The control-by-control list is in [SECURITY_CHECKLIST.md](../SECURITY_CHECKLIST.md).

## 1. Summary

| Area | Assessment |
|---|---|
| Tenant isolation | **Strong by design.** PostgreSQL row-level security on every tenant table, keyed on `app.current_org_id`. The app role `hms_app` is not the table owner and cannot bypass RLS. Restrictive branch policies use `app.current_branch_id`. Tests prove cross-tenant reads return 404/empty. |
| Record integrity | **Strong.** Clinical and money records are append-only: `REVOKE DELETE` (and `UPDATE` where immutable), with triggers (`forbid_clinical_record_mutation`, `ipd_void_only`). Corrections are reversals or void-with-reason entries, and every write is audited. |
| Authentication | scrypt hashing, generic errors, timing equalisation, rate limits, cookie sessions with CSRF protection, session revocation. The patient portal uses phone OTP: codes are HMAC-hashed and expire after 5 minutes, with at most 3 codes per 15 minutes and 5 attempts; tokens are hashed at rest and expire after 12 hours; the reply for an unknown number is the same as for a known one. |
| Authorisation | Permission-based RBAC (`require_permission`), edition feature gates (`require_feature`), and branch scope. Each new module adds its own permissions through migrations (e.g. `fhir.read`, `report.finance`). |
| Clinical safety boundaries | AI output and device readings never enter the record without a clinician's explicit acceptance. No autonomous diagnosis or prescribing. Device readings are refused when the device reports an error status (control solution, strip error, sensor fault). |
| Supply chain | Locked, hash-pinned Python dependencies; npm lockfile. CI runs pip-audit, npm audit, Trivy (lock files and images), CycloneDX SBOM, CodeQL, gitleaks, and Dependabot. |
| Secrets | No secrets in the repository; gitleaks covers the full history. Android release signing uses owner-held secrets only and never runs automatically. |

## 2. Results of checks run for this assessment

| Check | Result (2026-12-27) |
|---|---|
| `pip-audit` on `apps/api/requirements.lock` | No known vulnerabilities |
| `npm audit --omit=dev --audit-level=high` (web) | 0 vulnerabilities |
| CodeQL on the branch | 1 new high alert (`js/xss-through-dom`, queue display link built from a `<select>` value). **Fixed** in `d8745c5`: the link is now built from the loaded branch list and URL-encoded. |
| API test suite, including tenant-isolation, RBAC and immutability tests | See [TEST_RESULTS.md](../TEST_RESULTS.md) |

## 3. Review of the M9 attack surface (new in this release)

| Surface | Main risks | Controls (tested) |
|---|---|---|
| Patient portal (`/portal/{slug}`, public) | OTP brute force, enumeration of phone numbers, cross-patient access, booking abuse | HMAC-hashed OTPs; caps of 3 codes per 15 minutes and 5 attempts; identical reply for unknown numbers. Org lookup through a SECURITY DEFINER function returning only id and name. Session is bound to its organisation and phone; a patient's records are served only if that patient is registered with the session's phone number. Advisory lock on bookings, with at most 3 open online bookings per phone. Views audited as `portal.view.*`. |
| Queue display screen | Exposure of patient identity on a public screen | Shows initials and token numbers only; requires the `queue.read` permission. |
| FHIR export (`/fhir/R4`) | Bulk PHI export | `fhir.read` (owner, admin, doctor only); `fhir_api` edition gate; RLS; audit (`fhir.read`, `fhir.search`, `fhir.export`) plus the PHI-read audit path. Read-only; only finished records are exported. |
| Documents, certificates, TPA, ambulance, ICU | Tampering with issued documents, claim amount manipulation | A document cannot change once finalised; it can only be voided, with a reason. Claim amounts change only through defined status transitions; a settlement can't exceed the claimed amount; every transition is audited. ICU observations are append-only. |
| Pharmacy, IPD and lab billing | Money tampering, negative stock, double settlement | Void-only ledgers, idempotency keys, row locks, settlement guards, and stock checks at sale time. |
| Medical devices (3 new BLE profiles) | Malformed payloads, spoofed devices, auto-entry | Parsing happens on the server from raw bytes; the app's parse must match. Device address is hashed and bound to the device. Error-status readings are refused. A clinician confirms the patient before a reading is accepted. |

## 4. Known limitations (accepted for pilot, must be addressed before production)

1. `users` and `auth_sessions` have no RLS. This is needed for the auth bootstrap and is mitigated in code (SECURITY_CHECKLIST.md, Authorization).
2. Encryption at rest is delegated to disk or volume encryption in the deployment. There is no secrets manager, and rotating `FIELD_ENCRYPTION_KEY` needs a maintenance procedure.
3. The AI redaction is pattern-based and does not remove free-text personal names. Hence: no external AI provider may receive identifiable data, and no provider is configured.
4. Messaging (SMS, WhatsApp, email) is a mock provider. Live sending needs DLT templates and a provider contract.
5. There is no consented support-impersonation flow, and no periodic access-review tooling.
6. TLS terminates at the reverse proxy in the deployment kit; local development runs plaintext over loopback.
7. Backups: scripted backup and a restore drill exist. Off-site immutable copies and PITR depend on the hosting the owner chooses.

## 5. Open gates (owner or independent party)

| Gate | Who |
|---|---|
| Independent penetration test and OWASP ASVS 5.0 L2 verification | External security firm |
| DPDP Act 2023 privacy assessment (notice, consent, retention, breach process, data processor agreements) | Legal and privacy counsel |
| Clinical safety review (prescribing, dispensing registers, device-reading workflow, AI scribe) | Qualified clinicians and pharmacist |
| ABDM sandbox and certification | Owner registration with NHA |
| Hosting security (WAF, backups off-site, monitoring, incident response plan) | Owner and hosting provider |

**Verdict:** suitable for a **supervised pilot with synthetic or test data**. **Not**
approved for real patient data or commercial production until the gates in §5 are
closed.
