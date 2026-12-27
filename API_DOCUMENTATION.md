# API Documentation

> **Generated file.** Everything below the "Endpoints" heading is produced by
> `scripts/generate_api_docs.py` from `packages/contracts/openapi.json`
> (which `scripts/generate-contracts.sh` exports from the FastAPI app).
> Do not edit by hand: regenerate with
> `scripts/generate-contracts.sh && python3 scripts/generate_api_docs.py`.
> CI (`contracts` job) fails when this file is stale. The overview section is
> maintained inside the generator script.

Interactive docs (development only): `http://127.0.0.1:8000/api/v1/docs`.
Machine-readable spec: `packages/contracts/openapi.json`.

## Overview

### Base path and format

- Every endpoint lives under **`/api/v1`**. JSON request and response bodies
  (`Content-Type: application/json`).
- Every response carries `X-Request-ID` (the correlation id). A client may send
  its own `X-Request-ID`; otherwise the server generates one.
- The tenant (organization) is **never** taken from the client. It comes from
  the verified access token; there is no `organization_id` request parameter.
- List endpoints page with `limit` / `offset` query parameters.

### Authentication

- `Authorization: Bearer <access_token>`. Access tokens are short-lived JWTs
  (**30 minutes** by default, `ACCESS_TOKEN_TTL_SECONDS=1800`) bound to a
  server-side session; logout or session
  revocation invalidates them immediately.
- Refresh tokens are **rotating**: `POST /api/v1/auth/refresh` returns a new
  pair and retires the old refresh token. Replaying a retired refresh token
  revokes the whole session family (reuse detection) and is audited.
- **MFA challenge flow.** When the account has TOTP enabled,
  `POST /api/v1/auth/login` (and `POST /api/v1/auth/invitations/accept`)
  answers `200` with `{"mfa_required": true, "mfa_token": "...",
  "methods": ["totp"], "expires_in": ...}` instead of a token pair. The client
  then calls `POST /api/v1/auth/mfa/verify` with the `mfa_token` and a TOTP or
  recovery code to obtain the session.
- "Permission" in the tables below is the RBAC permission key the caller's
  role must hold (`403 Missing permission: <key>` otherwise); handlers may
  apply further business rules on top. "authenticated"
  means any valid session; "public" means no token is required; "-" means the
  generator could not determine it statically.

### Idempotency

Create endpoints marked **Idempotency-Key: yes** accept an optional
`Idempotency-Key` header. A retry with the same key and the same payload
replays the stored response; the same key with a different payload returns
`409`. Keys are scoped to the organization.

### Errors

Error bodies are JSON with a `detail` field (a string, or a list of field
errors for `422`). Errors raised by the database layer (trigger guards,
constraint violations) and `500`s use `{"detail": ..., "correlation_id": "..."}`;
for all errors the correlation id is also in the `X-Request-ID` response
header. Status codes used across the API:

- **400** - invalid or expired one-time token (password reset link,
  invitation).
- **401** - missing/invalid/expired access token or revoked session; login
  failures are generic (no account enumeration).
- **403** - authenticated but the role lacks the required permission, or the
  action is not allowed for the role.
- **404** - not found. **Resources of another tenant also return 404**
  (never 403), so ids cannot be probed across organizations.
- **409** - conflict: duplicates, Idempotency-Key reuse with a different
  payload, state-machine / append-only violations raised by database
  triggers, concurrent update (retry).
- **422** - validation error (request schema, or database value
  constraints such as NOT NULL / length / range).
- **429** - rate limited (login, MFA, password reset, ...); the response
  carries a `Retry-After` header (seconds).
- **500** - internal error; the body contains only a generic message and
  `correlation_id`.

### Development-only endpoints

`GET /api/v1/dev/outbox` (tag `dev`) exposes the outbound message outbox
(password reset, invitation e-mails) so they can be read without a mail
server. The router is mounted **only when the environment is development**;
it does not exist in staging or production builds.

## Endpoints

Spec: **Aditya BioNova Smart HMS API** version `0.1.0-m1`, OpenAPI 3.1.0. 406 operations in 48 tags.

### Summary

| Tag | Method | Path | Permission | Idempotency-Key |
|---|---|---|---|---|
| ai | POST | `/api/v1/ai/copilot/ask` | `ai.copilot.use` |  |
| ai | GET | `/api/v1/ai/copilot/catalog` | `ai.copilot.use` |  |
| ai | GET | `/api/v1/ai/requests` | `ai.audit.read` |  |
| ai | GET | `/api/v1/ai/settings` | `ai.settings.manage` |  |
| ai | PATCH | `/api/v1/ai/settings` | `ai.settings.manage` |  |
| ai | GET | `/api/v1/ai/usage` | `ai.audit.read` |  |
| ai-agents | GET | `/api/v1/ai/agents/catalog` | `ai.agents.use` |  |
| ai-agents | GET | `/api/v1/ai/agents/proposals` | `ai.agents.use` |  |
| ai-agents | GET | `/api/v1/ai/agents/proposals/{pid}` | `ai.agents.use` |  |
| ai-agents | POST | `/api/v1/ai/agents/proposals/{pid}/approve` | `ai.agents.approve` |  |
| ai-agents | POST | `/api/v1/ai/agents/proposals/{pid}/reject` | `ai.agents.approve` |  |
| ai-agents | GET | `/api/v1/ai/agents/reorder-drafts` | `ai.agents.use` |  |
| ai-agents | POST | `/api/v1/ai/agents/run` | `ai.agents.use` |  |
| ai-agents | GET | `/api/v1/ai/agents/tasks` | `appointment.read` |  |
| ai-agents | POST | `/api/v1/ai/agents/tasks/{task_id}/done` | `appointment.write` |  |
| ai-forecast | GET | `/api/v1/ai/forecast/beds` | `ai.forecast.read` |  |
| ai-forecast | GET | `/api/v1/ai/forecast/inventory` | `ai.forecast.read` |  |
| ai-forecast | GET | `/api/v1/ai/forecast/model-runs` | `ai.forecast.read` |  |
| ai-forecast | GET | `/api/v1/ai/forecast/no-show` | `ai.forecast.read` |  |
| ai-forecast | GET | `/api/v1/ai/forecast/opd` | `ai.forecast.read` |  |
| ai-forecast | GET | `/api/v1/ai/forecast/pharmacy` | `ai.forecast.read` |  |
| ai-governance | GET | `/api/v1/ai/governance/usage` | `ai.audit.read` |  |
| ai-knowledge | POST | `/api/v1/ai/knowledge/ask` | `ai.knowledge.use` |  |
| ai-knowledge | GET | `/api/v1/ai/knowledge/documents` | `ai.knowledge.use` |  |
| ai-knowledge | POST | `/api/v1/ai/knowledge/documents` | `ai.knowledge.manage` |  |
| ai-knowledge | GET | `/api/v1/ai/knowledge/documents/{doc_id}` | `ai.knowledge.use` |  |
| ai-knowledge | POST | `/api/v1/ai/knowledge/documents/{doc_id}/approve` | `ai.knowledge.manage` |  |
| ai-knowledge | POST | `/api/v1/ai/knowledge/documents/{doc_id}/archive` | `ai.knowledge.manage` |  |
| ai-knowledge | GET | `/api/v1/ai/knowledge/stats` | `ai.knowledge.use` |  |
| ai-ocr | GET | `/api/v1/ai/ocr` | public |  |
| ai-ocr | POST | `/api/v1/ai/ocr` | public |  |
| ai-ocr | GET | `/api/v1/ai/ocr/info` | public |  |
| ai-ocr | GET | `/api/v1/ai/ocr/{oid}` | public |  |
| ai-ocr | POST | `/api/v1/ai/ocr/{oid}/accept` | public |  |
| ai-ocr | POST | `/api/v1/ai/ocr/{oid}/discard` | public |  |
| ai-scribe | GET | `/api/v1/ai/scribe/info` | `ai.scribe.use` |  |
| ai-scribe | GET | `/api/v1/ai/scribe/sessions` | `ai.scribe.use` |  |
| ai-scribe | POST | `/api/v1/ai/scribe/sessions` | `ai.scribe.use` |  |
| ai-scribe | GET | `/api/v1/ai/scribe/sessions/{sid}` | `ai.scribe.use` |  |
| ai-scribe | POST | `/api/v1/ai/scribe/sessions/{sid}/accept` | `ai.scribe.use` |  |
| ai-scribe | POST | `/api/v1/ai/scribe/sessions/{sid}/discard` | `ai.scribe.use` |  |
| ai-scribe | POST | `/api/v1/ai/scribe/sessions/{sid}/transcript` | `ai.scribe.use` |  |
| ambulance | GET | `/api/v1/ambulance/trips` | - |  |
| ambulance | POST | `/api/v1/ambulance/trips` | - |  |
| ambulance | POST | `/api/v1/ambulance/trips/{trip_id}/action` | - |  |
| ambulance | GET | `/api/v1/ambulance/vehicles` | - |  |
| ambulance | POST | `/api/v1/ambulance/vehicles` | - |  |
| ambulance | POST | `/api/v1/ambulance/vehicles/{vehicle_id}/status` | - |  |
| appointments | GET | `/api/v1/appointments` | `appointment.read` |  |
| appointments | POST | `/api/v1/appointments` | `appointment.write` | yes |
| appointments | GET | `/api/v1/appointments/slots` | `appointment.read` |  |
| appointments | GET | `/api/v1/appointments/{appointment_id}` | `appointment.read` |  |
| appointments | PATCH | `/api/v1/appointments/{appointment_id}` | `appointment.write` |  |
| audit | GET | `/api/v1/audit-events` | `audit.read` |  |
| auth | POST | `/api/v1/auth/invitations/accept` | public |  |
| auth | POST | `/api/v1/auth/login` | public |  |
| auth | POST | `/api/v1/auth/logout` | authenticated |  |
| auth | GET | `/api/v1/auth/me` | authenticated |  |
| auth | PATCH | `/api/v1/auth/me` | authenticated |  |
| auth | POST | `/api/v1/auth/mfa/disable` | authenticated |  |
| auth | GET | `/api/v1/auth/mfa/status` | authenticated |  |
| auth | POST | `/api/v1/auth/mfa/totp/enable` | authenticated |  |
| auth | POST | `/api/v1/auth/mfa/totp/setup` | authenticated |  |
| auth | POST | `/api/v1/auth/mfa/verify` | public |  |
| auth | POST | `/api/v1/auth/password/change` | authenticated |  |
| auth | POST | `/api/v1/auth/password/forgot` | public |  |
| auth | POST | `/api/v1/auth/password/reset` | public |  |
| auth | POST | `/api/v1/auth/refresh` | public |  |
| auth | POST | `/api/v1/auth/register` | public |  |
| auth | GET | `/api/v1/auth/sessions` | authenticated |  |
| auth | POST | `/api/v1/auth/sessions/revoke-others` | authenticated |  |
| auth | POST | `/api/v1/auth/sessions/{session_id}/revoke` | authenticated |  |
| billing | GET | `/api/v1/billing/invoices` | `billing.read` |  |
| billing | POST | `/api/v1/billing/invoices` | `billing.invoice` | yes |
| billing | GET | `/api/v1/billing/invoices/{invoice_id}` | `billing.read` |  |
| billing | POST | `/api/v1/billing/invoices/{invoice_id}/issue` | `billing.invoice` |  |
| billing | GET | `/api/v1/billing/invoices/{invoice_id}/ledger` | `billing.read` |  |
| billing | POST | `/api/v1/billing/invoices/{invoice_id}/payments` | `billing.payment` | yes |
| billing | GET | `/api/v1/billing/invoices/{invoice_id}/receipt` | `billing.read` |  |
| billing | POST | `/api/v1/billing/invoices/{invoice_id}/void` | `billing.invoice` |  |
| billing | GET | `/api/v1/billing/ledger` | `billing.read` |  |
| billing | POST | `/api/v1/billing/payments/{payment_id}/confirm` | `billing.payment` |  |
| billing | POST | `/api/v1/billing/payments/{payment_id}/fail` | `billing.payment` |  |
| billing | POST | `/api/v1/billing/payments/{payment_id}/refund` | `billing.refund` | yes |
| branches | GET | `/api/v1/branches` | `branch.read` |  |
| branches | POST | `/api/v1/branches` | `branch.manage` |  |
| branches | GET | `/api/v1/branches/{branch_id}` | `branch.read` |  |
| branches | PATCH | `/api/v1/branches/{branch_id}` | `branch.manage` |  |
| checkin | POST | `/api/v1/checkin/appointments/{appointment_id}/token` | `checkin.manage` |  |
| checkin | POST | `/api/v1/checkin/confirm` | `checkin.manage` |  |
| checkin | POST | `/api/v1/checkin/kiosk` | `checkin.manage` |  |
| checkin | POST | `/api/v1/checkin/verify` | `checkin.manage` |  |
| clinical-documents | GET | `/api/v1/documents` | - |  |
| clinical-documents | POST | `/api/v1/documents` | - |  |
| clinical-documents | GET | `/api/v1/documents/templates/fields` | - |  |
| clinical-documents | GET | `/api/v1/documents/{doc_id}` | - |  |
| clinical-documents | PATCH | `/api/v1/documents/{doc_id}` | - |  |
| clinical-documents | POST | `/api/v1/documents/{doc_id}/sign` | - |  |
| clinical-documents | POST | `/api/v1/documents/{doc_id}/void` | - |  |
| communications | GET | `/api/v1/comms/delivery-log` | `comms.read` |  |
| communications | GET | `/api/v1/comms/overview` | `comms.read` |  |
| communications | GET | `/api/v1/comms/patients/{patient_id}` | `patient.read` |  |
| communications | PUT | `/api/v1/comms/patients/{patient_id}/consent` | `comms.consent` |  |
| communications | POST | `/api/v1/comms/patients/{patient_id}/opt-out` | `comms.consent` |  |
| communications | PUT | `/api/v1/comms/patients/{patient_id}/preferences` | `comms.consent` |  |
| communications | GET | `/api/v1/comms/placeholders` | `comms.read` |  |
| communications | POST | `/api/v1/comms/reminders/run` | `comms.send` |  |
| communications | GET | `/api/v1/comms/settings` | `comms.read` |  |
| communications | PUT | `/api/v1/comms/settings` | `comms.manage` |  |
| communications | GET | `/api/v1/comms/templates` | `comms.read` |  |
| communications | POST | `/api/v1/comms/templates` | `comms.manage` |  |
| communications | POST | `/api/v1/comms/templates/preview` | `comms.read` |  |
| communications | PATCH | `/api/v1/comms/templates/{template_id}` | `comms.manage` |  |
| dev | GET | `/api/v1/dev/outbox` | public |  |
| devices | GET | `/api/v1/device-readings` | public |  |
| devices | POST | `/api/v1/device-readings` | `device.capture` |  |
| devices | GET | `/api/v1/device-readings/{reading_id}` | public |  |
| devices | POST | `/api/v1/device-readings/{reading_id}/accept` | `device.review` |  |
| devices | POST | `/api/v1/device-readings/{reading_id}/reject` | `device.review` |  |
| devices | GET | `/api/v1/devices` | `device.read` |  |
| devices | POST | `/api/v1/devices` | `device.manage` |  |
| devices | POST | `/api/v1/devices/{device_id}/retire` | `device.manage` |  |
| devices | POST | `/api/v1/devices/{device_id}/verify-address` | `device.capture` |  |
| emergency | GET | `/api/v1/er/board` | - |  |
| emergency | GET | `/api/v1/er/mlc-register` | - |  |
| emergency | POST | `/api/v1/er/visits` | - | yes |
| emergency | GET | `/api/v1/er/visits/{visit_id}` | - |  |
| emergency | POST | `/api/v1/er/visits/{visit_id}/dispose` | - |  |
| emergency | POST | `/api/v1/er/visits/{visit_id}/link-patient` | - |  |
| emergency | POST | `/api/v1/er/visits/{visit_id}/mlc` | - |  |
| emergency | POST | `/api/v1/er/visits/{visit_id}/notes` | - |  |
| emergency | POST | `/api/v1/er/visits/{visit_id}/status` | - |  |
| emergency | POST | `/api/v1/er/visits/{visit_id}/triage` | - |  |
| encounters | GET | `/api/v1/encounters` | `encounter.read` |  |
| encounters | POST | `/api/v1/encounters` | `encounter.write` | yes |
| encounters | GET | `/api/v1/encounters/{encounter_id}` | `encounter.read` |  |
| encounters | PATCH | `/api/v1/encounters/{encounter_id}` | `encounter.write` |  |
| encounters | POST | `/api/v1/encounters/{encounter_id}/complete` | `encounter.write` |  |
| encounters | POST | `/api/v1/encounters/{encounter_id}/diagnoses` | `encounter.write` |  |
| encounters | POST | `/api/v1/encounters/{encounter_id}/vitals` | `encounter.write` |  |
| expenses | GET | `/api/v1/expenses` | `expense.read` |  |
| expenses | POST | `/api/v1/expenses` | `expense.manage` | yes |
| expenses | GET | `/api/v1/expenses/summary` | `expense.read` |  |
| expenses | POST | `/api/v1/expenses/{expense_id}/void` | `expense.manage` |  |
| fhir | GET | `/api/v1/fhir/R4/Patient` | `fhir.read` |  |
| fhir | GET | `/api/v1/fhir/R4/Patient/{patient_id}` | `fhir.read` |  |
| fhir | GET | `/api/v1/fhir/R4/Patient/{patient_id}/$everything` | `fhir.read` |  |
| fhir | GET | `/api/v1/fhir/R4/metadata` | - |  |
| follow-ups | GET | `/api/v1/follow-ups` | `followup.read` |  |
| follow-ups | POST | `/api/v1/follow-ups` | `followup.create` | yes |
| follow-ups | GET | `/api/v1/follow-ups/missed-appointments` | `followup.read` |  |
| follow-ups | POST | `/api/v1/follow-ups/missed-appointments/{appointment_id}/notify` | `comms.send` |  |
| follow-ups | GET | `/api/v1/follow-ups/summary` | `followup.read` |  |
| follow-ups | GET | `/api/v1/follow-ups/{follow_up_id}` | `followup.read` |  |
| follow-ups | POST | `/api/v1/follow-ups/{follow_up_id}/book` | `followup.write` |  |
| follow-ups | POST | `/api/v1/follow-ups/{follow_up_id}/cancel` | `followup.write` |  |
| follow-ups | POST | `/api/v1/follow-ups/{follow_up_id}/complete` | `followup.write` |  |
| follow-ups | POST | `/api/v1/follow-ups/{follow_up_id}/missed` | `followup.write` |  |
| follow-ups | POST | `/api/v1/follow-ups/{follow_up_id}/remind` | `comms.send` |  |
| icu | GET | `/api/v1/ipd/admissions/{admission_id}/icu-observations` | - |  |
| icu | POST | `/api/v1/ipd/admissions/{admission_id}/icu-observations` | - |  |
| icu | POST | `/api/v1/ipd/icu-observations/{obs_id}/void` | - |  |
| insurance-tpa | GET | `/api/v1/tpa/claims` | - |  |
| insurance-tpa | POST | `/api/v1/tpa/claims` | - |  |
| insurance-tpa | GET | `/api/v1/tpa/claims/{claim_id}` | - |  |
| insurance-tpa | POST | `/api/v1/tpa/claims/{claim_id}/transition` | - |  |
| insurance-tpa | GET | `/api/v1/tpa/payers` | - |  |
| insurance-tpa | POST | `/api/v1/tpa/payers` | - |  |
| insurance-tpa | GET | `/api/v1/tpa/policies` | - |  |
| insurance-tpa | POST | `/api/v1/tpa/policies` | - |  |
| inventory | GET | `/api/v1/inventory/alerts` | `inventory.read` |  |
| inventory | GET | `/api/v1/inventory/items` | `inventory.read` |  |
| inventory | POST | `/api/v1/inventory/items` | `inventory.manage` |  |
| inventory | PATCH | `/api/v1/inventory/items/{item_id}` | `inventory.manage` |  |
| inventory | POST | `/api/v1/inventory/items/{item_id}/movements` | `inventory.manage` | yes |
| inventory | GET | `/api/v1/inventory/movements` | `inventory.read` |  |
| ipd | GET | `/api/v1/ipd/admissions` | `bed.read` |  |
| ipd | POST | `/api/v1/ipd/admissions` | `admission.manage` | yes |
| ipd | GET | `/api/v1/ipd/admissions/{admission_id}` | `bed.read` |  |
| ipd | POST | `/api/v1/ipd/admissions/{admission_id}/discharge` | `discharge` |  |
| ipd | GET | `/api/v1/ipd/admissions/{admission_id}/nursing` | `nursing.read` |  |
| ipd | POST | `/api/v1/ipd/admissions/{admission_id}/nursing` | `nursing.write` |  |
| ipd | POST | `/api/v1/ipd/admissions/{admission_id}/transfer` | `admission.manage` |  |
| ipd | GET | `/api/v1/ipd/beds` | `bed.read` |  |
| ipd | POST | `/api/v1/ipd/beds` | `bed.manage` |  |
| ipd | PATCH | `/api/v1/ipd/beds/{bed_id}` | `bed.manage` |  |
| ipd | GET | `/api/v1/ipd/wards` | `bed.read` |  |
| ipd | POST | `/api/v1/ipd/wards` | `bed.manage` |  |
| ipd-billing | GET | `/api/v1/ipd/admissions/{admission_id}/bill` | `ipd.billing` |  |
| ipd-billing | GET | `/api/v1/ipd/admissions/{admission_id}/charges` | `ipd.billing` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/charges` | `ipd.charge` | yes |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/charges/from-lab` | `ipd.charge` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/charges/from-pharmacy` | `ipd.charge` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/credit-notes` | `ipd.discount_approve` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/deposits` | `ipd.billing` | yes |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/deposits/refund` | `ipd.billing` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/discounts` | `ipd.billing` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/package` | `ipd.billing` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/package/void` | `ipd.billing` |  |
| ipd-billing | POST | `/api/v1/ipd/admissions/{admission_id}/settle` | `ipd.billing` | yes |
| ipd-billing | GET | `/api/v1/ipd/billing/admissions` | `ipd.billing` |  |
| ipd-billing | GET | `/api/v1/ipd/billing/room-tariffs` | `ipd.billing` |  |
| ipd-billing | GET | `/api/v1/ipd/billing/settings` | `ipd.billing` |  |
| ipd-billing | PUT | `/api/v1/ipd/billing/settings` | `ipd.tariff` |  |
| ipd-billing | POST | `/api/v1/ipd/charges/{charge_id}/void` | `ipd.charge` |  |
| ipd-billing | GET | `/api/v1/ipd/discounts/pending` | `ipd.discount_approve` |  |
| ipd-billing | POST | `/api/v1/ipd/discounts/{discount_id}/decide` | `ipd.discount_approve` |  |
| ipd-billing | GET | `/api/v1/ipd/packages` | `ipd.billing` |  |
| ipd-billing | POST | `/api/v1/ipd/packages` | `ipd.tariff` |  |
| ipd-billing | PATCH | `/api/v1/ipd/packages/{package_id}` | `ipd.tariff` |  |
| ipd-billing | GET | `/api/v1/ipd/reports/outstanding` | `ipd.reports` |  |
| ipd-billing | GET | `/api/v1/ipd/reports/revenue` | `ipd.reports` |  |
| ipd-billing | GET | `/api/v1/ipd/tariff` | `ipd.billing` |  |
| ipd-billing | POST | `/api/v1/ipd/tariff` | `ipd.tariff` |  |
| ipd-billing | PATCH | `/api/v1/ipd/tariff/{tariff_id}` | `ipd.tariff` |  |
| ipd-billing | PUT | `/api/v1/ipd/wards/{ward_id}/room-tariff` | `ipd.tariff` |  |
| lab | GET | `/api/v1/lab/orders` | `lab.read` |  |
| lab | POST | `/api/v1/lab/orders` | `lab.order` | yes |
| lab | GET | `/api/v1/lab/orders/{order_id}` | `lab.read` |  |
| lab | POST | `/api/v1/lab/orders/{order_id}/cancel` | `lab.order` |  |
| lab | POST | `/api/v1/lab/orders/{order_id}/results` | `lab.import` | yes |
| lab | POST | `/api/v1/lab/orders/{order_id}/specimens` | `lab.order` |  |
| lab | POST | `/api/v1/lab/results/{result_id}/amend` | `lab.import` |  |
| lab | POST | `/api/v1/lab/results/{result_id}/release` | `lab.release` |  |
| lab | POST | `/api/v1/lab/results/{result_id}/verify` | `lab.verify` |  |
| lab | POST | `/api/v1/lab/specimens/{specimen_id}/reject` | `lab.order` |  |
| lab | GET | `/api/v1/lab/tests` | `lab.read` |  |
| lab-commercial | GET | `/api/v1/lab/critical` | `lab.read` |  |
| lab-commercial | POST | `/api/v1/lab/interface/messages` | `lab.import` |  |
| lab-commercial | GET | `/api/v1/lab/orders/{order_id}/invoice` | `lab.read` |  |
| lab-commercial | POST | `/api/v1/lab/orders/{order_id}/invoice` | `lab.bill` | yes |
| lab-commercial | GET | `/api/v1/lab/panels` | `lab.read` |  |
| lab-commercial | POST | `/api/v1/lab/panels` | `lab.price` |  |
| lab-commercial | PATCH | `/api/v1/lab/panels/{panel_id}` | `lab.price` |  |
| lab-commercial | GET | `/api/v1/lab/prices` | `lab.read` |  |
| lab-commercial | PUT | `/api/v1/lab/prices/{test_id}` | `lab.price` |  |
| lab-commercial | GET | `/api/v1/lab/reference-ranges` | `lab.read` |  |
| lab-commercial | POST | `/api/v1/lab/reference-ranges` | `lab.price` |  |
| lab-commercial | PATCH | `/api/v1/lab/reference-ranges/{range_id}` | `lab.price` |  |
| lab-commercial | GET | `/api/v1/lab/reports/analytics` | `lab.reports` |  |
| lab-commercial | POST | `/api/v1/lab/results/{result_id}/acknowledge` | `lab.critical_ack` |  |
| members | GET | `/api/v1/members` | `member.read` |  |
| members | POST | `/api/v1/members` | `member.manage` |  |
| members | GET | `/api/v1/members/invitations` | `member.manage` |  |
| members | POST | `/api/v1/members/invitations` | `member.manage` |  |
| members | POST | `/api/v1/members/invitations/{invitation_id}/revoke` | `member.manage` |  |
| members | PATCH | `/api/v1/members/{membership_id}` | `member.manage` |  |
| members | POST | `/api/v1/members/{membership_id}/sessions/revoke` | `member.manage` |  |
| nursing | GET | `/api/v1/ipd/admissions/{admission_id}/care-plans` | - |  |
| nursing | POST | `/api/v1/ipd/admissions/{admission_id}/care-plans` | - |  |
| nursing | GET | `/api/v1/ipd/admissions/{admission_id}/io` | - |  |
| nursing | POST | `/api/v1/ipd/admissions/{admission_id}/io` | - | yes |
| nursing | GET | `/api/v1/ipd/admissions/{admission_id}/mar` | - |  |
| nursing | POST | `/api/v1/ipd/admissions/{admission_id}/mar` | - |  |
| nursing | PATCH | `/api/v1/ipd/care-plans/{plan_id}` | - |  |
| nursing | POST | `/api/v1/ipd/io/{entry_id}/void` | - |  |
| nursing | POST | `/api/v1/ipd/mar/{order_id}/administer` | - | yes |
| nursing | POST | `/api/v1/ipd/mar/{order_id}/stop` | - |  |
| opd-queue | GET | `/api/v1/opd/queue` | `queue.read` |  |
| opd-queue | POST | `/api/v1/opd/queue` | `queue.manage` | yes |
| opd-queue | GET | `/api/v1/opd/queue-display` | - |  |
| opd-queue | POST | `/api/v1/opd/queue/{entry_id}/call` | `queue.manage` |  |
| opd-queue | POST | `/api/v1/opd/queue/{entry_id}/complete` | `queue.manage` |  |
| opd-queue | POST | `/api/v1/opd/queue/{entry_id}/skip` | `queue.manage` |  |
| opd-queue | POST | `/api/v1/opd/queue/{entry_id}/start` | `queue.manage` |  |
| operation-theatre | POST | `/api/v1/ot/bookings` | - |  |
| operation-theatre | GET | `/api/v1/ot/bookings/{booking_id}` | - |  |
| operation-theatre | POST | `/api/v1/ot/bookings/{booking_id}/cancel` | - |  |
| operation-theatre | POST | `/api/v1/ot/bookings/{booking_id}/checklist` | - |  |
| operation-theatre | POST | `/api/v1/ot/bookings/{booking_id}/complete` | - |  |
| operation-theatre | POST | `/api/v1/ot/bookings/{booking_id}/notes` | - |  |
| operation-theatre | POST | `/api/v1/ot/bookings/{booking_id}/start` | - |  |
| operation-theatre | GET | `/api/v1/ot/rooms` | - |  |
| operation-theatre | POST | `/api/v1/ot/rooms` | - |  |
| operation-theatre | GET | `/api/v1/ot/schedule` | - |  |
| organization | GET | `/api/v1/organization` | `org.read` |  |
| organization | PATCH | `/api/v1/organization` | `org.manage` |  |
| organization | POST | `/api/v1/organization/export` | `org.offboard` |  |
| organization | POST | `/api/v1/organization/offboarding` | `org.offboard` |  |
| organization | DELETE | `/api/v1/organization/offboarding` | `org.offboard` |  |
| organization | GET | `/api/v1/organization/onboarding` | `org.read` |  |
| patient-portal | GET | `/api/v1/portal/{slug}` | public |  |
| patient-portal | GET | `/api/v1/portal/{slug}/appointments` | public |  |
| patient-portal | POST | `/api/v1/portal/{slug}/appointments` | public |  |
| patient-portal | POST | `/api/v1/portal/{slug}/appointments/{appointment_id}/cancel` | public |  |
| patient-portal | POST | `/api/v1/portal/{slug}/logout` | public |  |
| patient-portal | GET | `/api/v1/portal/{slug}/me` | public |  |
| patient-portal | POST | `/api/v1/portal/{slug}/otp` | public |  |
| patient-portal | GET | `/api/v1/portal/{slug}/patients/{patient_id}/documents` | public |  |
| patient-portal | GET | `/api/v1/portal/{slug}/patients/{patient_id}/invoices` | public |  |
| patient-portal | GET | `/api/v1/portal/{slug}/patients/{patient_id}/lab-results` | public |  |
| patient-portal | GET | `/api/v1/portal/{slug}/patients/{patient_id}/prescriptions` | public |  |
| patient-portal | GET | `/api/v1/portal/{slug}/slots` | public |  |
| patient-portal | POST | `/api/v1/portal/{slug}/verify` | public |  |
| patients | GET | `/api/v1/patients` | `patient.read` |  |
| patients | POST | `/api/v1/patients` | `patient.write` | yes |
| patients | GET | `/api/v1/patients/{patient_id}` | `patient.read` |  |
| patients | PATCH | `/api/v1/patients/{patient_id}` | `patient.write` |  |
| patients | POST | `/api/v1/patients/{patient_id}/merge` | `patient.merge` |  |
| pharmacy | GET | `/api/v1/pharmacy/dispenses` | `pharmacy.read` |  |
| pharmacy | POST | `/api/v1/pharmacy/dispenses` | `pharmacy.dispense` | yes |
| pharmacy | GET | `/api/v1/pharmacy/stock/alerts` | `pharmacy.read` |  |
| pharmacy | GET | `/api/v1/pharmacy/stock/batches` | `pharmacy.read` |  |
| pharmacy | POST | `/api/v1/pharmacy/stock/batches` | `pharmacy.manage` | yes |
| pharmacy | POST | `/api/v1/pharmacy/stock/batches/{batch_id}/adjust` | `pharmacy.manage` |  |
| pharmacy | GET | `/api/v1/pharmacy/stock/movements` | `pharmacy.read` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/grns` | `pharmacy.read` |  |
| pharmacy-billing | POST | `/api/v1/pharmacy/grns` | `pharmacy.purchase` | yes |
| pharmacy-billing | GET | `/api/v1/pharmacy/grns/{grn_id}` | `pharmacy.read` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/lookup` | `pharmacy.read` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/products` | `pharmacy.read` |  |
| pharmacy-billing | PUT | `/api/v1/pharmacy/products/{drug_id}` | `pharmacy.settings` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/purchase-orders` | `pharmacy.read` |  |
| pharmacy-billing | POST | `/api/v1/pharmacy/purchase-orders` | `pharmacy.purchase` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/purchase-orders/{po_id}` | `pharmacy.read` |  |
| pharmacy-billing | POST | `/api/v1/pharmacy/purchase-orders/{po_id}/cancel` | `pharmacy.purchase` |  |
| pharmacy-billing | POST | `/api/v1/pharmacy/purchase-orders/{po_id}/order` | `pharmacy.purchase` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/reports/hsn` | `pharmacy.reports` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/reports/profit` | `pharmacy.reports` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/reports/purchases` | `pharmacy.reports` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/reports/sales` | `pharmacy.reports` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/reports/schedule-register` | `pharmacy.reports` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/reports/stock-alerts` | `pharmacy.read` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/sales` | `pharmacy.read` |  |
| pharmacy-billing | POST | `/api/v1/pharmacy/sales` | `pharmacy.sell` | yes |
| pharmacy-billing | GET | `/api/v1/pharmacy/sales/{invoice_id}` | `pharmacy.read` |  |
| pharmacy-billing | POST | `/api/v1/pharmacy/sales/{invoice_id}/cancel` | `pharmacy.sell` | yes |
| pharmacy-billing | POST | `/api/v1/pharmacy/sales/{invoice_id}/returns` | `pharmacy.sell` | yes |
| pharmacy-billing | GET | `/api/v1/pharmacy/settings` | `pharmacy.read` |  |
| pharmacy-billing | PUT | `/api/v1/pharmacy/settings` | `pharmacy.settings` |  |
| pharmacy-billing | GET | `/api/v1/pharmacy/suppliers` | `pharmacy.read` |  |
| pharmacy-billing | POST | `/api/v1/pharmacy/suppliers` | `pharmacy.purchase` |  |
| pharmacy-billing | PATCH | `/api/v1/pharmacy/suppliers/{supplier_id}` | `pharmacy.purchase` |  |
| platform | GET | `/api/v1/platform/billing/credit-packs` | - |  |
| platform | PUT | `/api/v1/platform/billing/credit-packs/{code}` | - |  |
| platform | POST | `/api/v1/platform/billing/lifecycle` | - |  |
| platform | GET | `/api/v1/platform/billing/orders` | - |  |
| platform | GET | `/api/v1/platform/billing/reconciliation` | - |  |
| platform | GET | `/api/v1/platform/billing/refunds` | - |  |
| platform | POST | `/api/v1/platform/billing/refunds/{refund_id}/decide` | - |  |
| platform | POST | `/api/v1/platform/billing/refunds/{refund_id}/resume` | - |  |
| platform | GET | `/api/v1/platform/catalog` | public |  |
| platform | GET | `/api/v1/platform/overview` | public |  |
| platform | GET | `/api/v1/platform/plans` | public |  |
| platform | PATCH | `/api/v1/platform/plans/{code}` | public |  |
| platform | PUT | `/api/v1/platform/plans/{code}/features` | public |  |
| platform | PUT | `/api/v1/platform/plans/{code}/limits` | public |  |
| platform | GET | `/api/v1/platform/support/tickets` | public |  |
| platform | GET | `/api/v1/platform/support/tickets/{ticket_id}` | public |  |
| platform | PATCH | `/api/v1/platform/support/tickets/{ticket_id}` | public |  |
| platform | POST | `/api/v1/platform/support/tickets/{ticket_id}/messages` | public |  |
| platform | GET | `/api/v1/platform/tenants` | public |  |
| platform | GET | `/api/v1/platform/tenants/{org_id}` | public |  |
| platform | PATCH | `/api/v1/platform/tenants/{org_id}` | public |  |
| platform | PUT | `/api/v1/platform/tenants/{org_id}/subscription` | public |  |
| prescriptions | GET | `/api/v1/prescriptions` | `prescription.read` |  |
| prescriptions | POST | `/api/v1/prescriptions` | `prescription.sign` | yes |
| prescriptions | GET | `/api/v1/prescriptions/drugs` | `prescription.read` |  |
| prescriptions | GET | `/api/v1/prescriptions/{rx_id}` | `prescription.read` |  |
| prescriptions | POST | `/api/v1/prescriptions/{rx_id}/amend` | `prescription.sign` |  |
| prescriptions | POST | `/api/v1/prescriptions/{rx_id}/sign` | `prescription.sign` |  |
| prescriptions | POST | `/api/v1/prescriptions/{rx_id}/warnings` | `prescription.sign` |  |
| printers | GET | `/api/v1/setup/printers` | `setup.read` |  |
| printers | POST | `/api/v1/setup/printers` | `setup.manage` |  |
| printers | GET | `/api/v1/setup/printers/defaults` | `setup.read` |  |
| printers | GET | `/api/v1/setup/printers/{profile_id}` | `setup.read` |  |
| printers | PATCH | `/api/v1/setup/printers/{profile_id}` | `setup.manage` |  |
| printers | DELETE | `/api/v1/setup/printers/{profile_id}` | `setup.manage` |  |
| reports | GET | `/api/v1/reports/doctor-performance` | - |  |
| reports | GET | `/api/v1/reports/profit` | - |  |
| reports | GET | `/api/v1/reports/summary` | `report.read` |  |
| saas-billing | GET | `/api/v1/saas/catalog` | - |  |
| saas-billing | GET | `/api/v1/saas/credits` | - |  |
| saas-billing | GET | `/api/v1/saas/invoices` | - |  |
| saas-billing | GET | `/api/v1/saas/invoices/{invoice_id}` | - |  |
| saas-billing | GET | `/api/v1/saas/orders` | - |  |
| saas-billing | POST | `/api/v1/saas/orders` | - | yes |
| saas-billing | POST | `/api/v1/saas/orders/{order_id}/retry` | - | yes |
| saas-billing | POST | `/api/v1/saas/orders/{order_id}/simulate` | - |  |
| saas-billing | POST | `/api/v1/saas/orders/{order_id}/verify` | - |  |
| saas-billing | GET | `/api/v1/saas/payments` | - |  |
| saas-billing | GET | `/api/v1/saas/refunds` | - |  |
| saas-billing | POST | `/api/v1/saas/refunds` | - |  |
| saas-billing | POST | `/api/v1/saas/webhooks/razorpay` | - |  |
| setup | GET | `/api/v1/setup/branches/{branch_id}/working-hours` | `setup.read` |  |
| setup | PUT | `/api/v1/setup/branches/{branch_id}/working-hours` | `setup.manage` |  |
| setup | GET | `/api/v1/setup/fees` | `setup.read` |  |
| setup | PUT | `/api/v1/setup/fees/default` | `setup.manage` |  |
| setup | GET | `/api/v1/setup/fees/effective` | `setup.read` |  |
| setup | PUT | `/api/v1/setup/fees/providers/{user_id}` | `setup.manage` |  |
| setup | DELETE | `/api/v1/setup/fees/providers/{user_id}` | `setup.manage` |  |
| setup | GET | `/api/v1/setup/settings` | `setup.read` |  |
| setup | PATCH | `/api/v1/setup/settings` | `setup.manage` |  |
| setup | GET | `/api/v1/setup/wizard` | `setup.read` |  |
| setup | PATCH | `/api/v1/setup/wizard` | `setup.manage` |  |
| setup | POST | `/api/v1/setup/wizard/steps/{step_key}` | `setup.manage` |  |
| subscription | GET | `/api/v1/plans` | public |  |
| subscription | GET | `/api/v1/subscription` | `subscription.read` |  |
| subscription | POST | `/api/v1/subscription/change-request` | `subscription.manage` |  |
| support | GET | `/api/v1/support/tickets` | `support.read` |  |
| support | POST | `/api/v1/support/tickets` | `support.write` |  |
| support | GET | `/api/v1/support/tickets/{ticket_id}` | `support.read` |  |
| support | POST | `/api/v1/support/tickets/{ticket_id}/close` | `support.write` |  |
| support | POST | `/api/v1/support/tickets/{ticket_id}/messages` | `support.write` |  |
| system | GET | `/api/v1/health` | public |  |
| system | GET | `/api/v1/health/ready` | public |  |

### ai

#### `POST /api/v1/ai/copilot/ask`

**Ask**

- Permission: `ai.copilot.use`
- operationId: `ask_api_v1_ai_copilot_ask_post`
- Request body: `CopilotAskIn`
- Response: `200 CopilotAnswerOut`

#### `GET /api/v1/ai/copilot/catalog`

**Catalog**

- Permission: `ai.copilot.use`
- operationId: `catalog_api_v1_ai_copilot_catalog_get`
- Request body: -
- Response: `200 list[CopilotCatalogEntry]`

#### `GET /api/v1/ai/requests`

**List Requests**

- Permission: `ai.audit.read`
- operationId: `list_requests_api_v1_ai_requests_get`
- Request body: -
- Response: `200 list[AiRequestOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |

#### `GET /api/v1/ai/settings`

**Get Ai Settings**

- Permission: `ai.settings.manage`
- operationId: `get_ai_settings_api_v1_ai_settings_get`
- Request body: -
- Response: `200 AiSettingsOut`

#### `PATCH /api/v1/ai/settings`

**Update Ai Settings**

- Permission: `ai.settings.manage`
- operationId: `update_ai_settings_api_v1_ai_settings_patch`
- Request body: `AiSettingsIn`
- Response: `200 AiSettingsOut`

#### `GET /api/v1/ai/usage`

**Usage**

- Permission: `ai.audit.read`
- operationId: `usage_api_v1_ai_usage_get`
- Request body: -
- Response: `200 AiUsageOut`

### ai-agents

#### `GET /api/v1/ai/agents/catalog`

**Catalog**

- Permission: `ai.agents.use`
- operationId: `catalog_api_v1_ai_agents_catalog_get`
- Request body: -
- Response: `200 list[object]`

#### `GET /api/v1/ai/agents/proposals`

**List Proposals**

- Permission: `ai.agents.use`
- operationId: `list_proposals_api_v1_ai_agents_proposals_get`
- Request body: -
- Response: `200 list[ProposalOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `status` | query | string \| null | no |

#### `GET /api/v1/ai/agents/proposals/{pid}`

**Get Proposal**

- Permission: `ai.agents.use`
- operationId: `get_proposal_api_v1_ai_agents_proposals__pid__get`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `pid` | path | string(uuid) | yes |

#### `POST /api/v1/ai/agents/proposals/{pid}/approve`

**Approve**

- Permission: `ai.agents.approve`
- operationId: `approve_api_v1_ai_agents_proposals__pid__approve_post`
- Request body: `ProposalDecisionIn`
- Response: `200 ProposalOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `pid` | path | string(uuid) | yes |

#### `POST /api/v1/ai/agents/proposals/{pid}/reject`

**Reject**

- Permission: `ai.agents.approve`
- operationId: `reject_api_v1_ai_agents_proposals__pid__reject_post`
- Request body: `ProposalDecisionIn`
- Response: `200 ProposalOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `pid` | path | string(uuid) | yes |

#### `GET /api/v1/ai/agents/reorder-drafts`

**List Reorder Drafts**

- Permission: `ai.agents.use`
- operationId: `list_reorder_drafts_api_v1_ai_agents_reorder_drafts_get`
- Request body: -
- Response: `200 list[ReorderDraftOut]`

#### `POST /api/v1/ai/agents/run`

**Run Agent**

- Permission: `ai.agents.use`
- operationId: `run_agent_api_v1_ai_agents_run_post`
- Request body: `AgentRunIn`
- Response: `200 AgentRunOut`

#### `GET /api/v1/ai/agents/tasks`

**List Tasks**

- Permission: `appointment.read`
- operationId: `list_tasks_api_v1_ai_agents_tasks_get`
- Request body: -
- Response: `200 list[StaffTaskOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `status` | query | string | no |

#### `POST /api/v1/ai/agents/tasks/{task_id}/done`

**Complete Task**

- Permission: `appointment.write`
- operationId: `complete_task_api_v1_ai_agents_tasks__task_id__done_post`
- Request body: -
- Response: `200 StaffTaskOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `task_id` | path | string(uuid) | yes |

### ai-forecast

#### `GET /api/v1/ai/forecast/beds`

**Beds**

- Permission: `ai.forecast.read`
- operationId: `beds_api_v1_ai_forecast_beds_get`
- Request body: -
- Response: `200 ForecastOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `horizon` | query | integer | no |

#### `GET /api/v1/ai/forecast/inventory`

**Inventory**

- Permission: `ai.forecast.read`
- operationId: `inventory_api_v1_ai_forecast_inventory_get`
- Request body: -
- Response: `200 list[ForecastOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `lead_time_days` | query | integer | no |
| `review_days` | query | integer | no |

#### `GET /api/v1/ai/forecast/model-runs`

**Model Runs**

- Permission: `ai.forecast.read`
- operationId: `model_runs_api_v1_ai_forecast_model_runs_get`
- Request body: -
- Response: `200 list[ModelRunOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `kind` | query | string \| null | no |
| `limit` | query | integer | no |

#### `GET /api/v1/ai/forecast/no-show`

**No Show**

- Permission: `ai.forecast.read`
- operationId: `no_show_api_v1_ai_forecast_no_show_get`
- Request body: -
- Response: `200 ForecastOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `days_ahead` | query | integer | no |

#### `GET /api/v1/ai/forecast/opd`

**Opd**

- Permission: `ai.forecast.read`
- operationId: `opd_api_v1_ai_forecast_opd_get`
- Request body: -
- Response: `200 list[ForecastOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `horizon` | query | integer | no |

#### `GET /api/v1/ai/forecast/pharmacy`

**Pharmacy**

- Permission: `ai.forecast.read`
- operationId: `pharmacy_api_v1_ai_forecast_pharmacy_get`
- Request body: -
- Response: `200 list[ForecastOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `lead_time_days` | query | integer | no |
| `review_days` | query | integer | no |

### ai-governance

#### `GET /api/v1/ai/governance/usage`

**Usage Breakdown**

- Permission: `ai.audit.read`
- operationId: `usage_breakdown_api_v1_ai_governance_usage_get`
- Request body: -
- Response: `200 UsageBreakdownOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `period` | query | string \| null | no |

### ai-knowledge

#### `POST /api/v1/ai/knowledge/ask`

**Ask**

- Permission: `ai.knowledge.use`
- operationId: `ask_api_v1_ai_knowledge_ask_post`
- Request body: `KbAskIn`
- Response: `200 KbAnswerOut`

#### `GET /api/v1/ai/knowledge/documents`

**List Documents**

- Permission: `ai.knowledge.use`
- operationId: `list_documents_api_v1_ai_knowledge_documents_get`
- Request body: -
- Response: `200 list[KbDocumentOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `status` | query | string \| null | no |

#### `POST /api/v1/ai/knowledge/documents`

**Upload**

- Permission: `ai.knowledge.manage`
- operationId: `upload_api_v1_ai_knowledge_documents_post`
- Request body: `KbDocumentIn`
- Response: `201 KbDocumentOut`

#### `GET /api/v1/ai/knowledge/documents/{doc_id}`

**Get Document**

- Permission: `ai.knowledge.use`
- operationId: `get_document_api_v1_ai_knowledge_documents__doc_id__get`
- Request body: -
- Response: `200 KbDocumentDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `doc_id` | path | string(uuid) | yes |

#### `POST /api/v1/ai/knowledge/documents/{doc_id}/approve`

**Approve**

- Permission: `ai.knowledge.manage`
- operationId: `approve_api_v1_ai_knowledge_documents__doc_id__approve_post`
- Request body: -
- Response: `200 KbDocumentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `doc_id` | path | string(uuid) | yes |

#### `POST /api/v1/ai/knowledge/documents/{doc_id}/archive`

**Archive**

- Permission: `ai.knowledge.manage`
- operationId: `archive_api_v1_ai_knowledge_documents__doc_id__archive_post`
- Request body: -
- Response: `200 KbDocumentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `doc_id` | path | string(uuid) | yes |

#### `GET /api/v1/ai/knowledge/stats`

**Stats**

- Permission: `ai.knowledge.use`
- operationId: `stats_api_v1_ai_knowledge_stats_get`
- Request body: -
- Response: `200 object`

### ai-ocr

#### `GET /api/v1/ai/ocr`

**List For Patient**

- Permission: public
- operationId: `list_for_patient_api_v1_ai_ocr_get`
- Request body: -
- Response: `200 list[OcrExtractionOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | query | string(uuid) | yes |

#### `POST /api/v1/ai/ocr`

**Extract**

- Permission: public
- operationId: `extract_api_v1_ai_ocr_post`
- Request body: `OcrIn`
- Response: `201 OcrExtractionOut`

#### `GET /api/v1/ai/ocr/info`

**Info**

- Permission: public
- operationId: `info_api_v1_ai_ocr_info_get`
- Request body: -
- Response: `200 object`

#### `GET /api/v1/ai/ocr/{oid}`

**Get One**

- Permission: public
- operationId: `get_one_api_v1_ai_ocr__oid__get`
- Request body: -
- Response: `200 OcrExtractionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `oid` | path | string(uuid) | yes |

#### `POST /api/v1/ai/ocr/{oid}/accept`

**Accept**

- Permission: public
- operationId: `accept_api_v1_ai_ocr__oid__accept_post`
- Request body: `OcrAcceptIn`
- Response: `200 OcrExtractionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `oid` | path | string(uuid) | yes |

#### `POST /api/v1/ai/ocr/{oid}/discard`

**Discard**

- Permission: public
- operationId: `discard_api_v1_ai_ocr__oid__discard_post`
- Request body: `OcrDiscardIn`
- Response: `200 OcrExtractionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `oid` | path | string(uuid) | yes |

### ai-scribe

#### `GET /api/v1/ai/scribe/info`

**Info**

- Permission: `ai.scribe.use`
- operationId: `info_api_v1_ai_scribe_info_get`
- Request body: -
- Response: `200 object`

#### `GET /api/v1/ai/scribe/sessions`

**List Sessions**

- Permission: `ai.scribe.use`
- operationId: `list_sessions_api_v1_ai_scribe_sessions_get`
- Request body: -
- Response: `200 list[ScribeSessionOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `encounter_id` | query | string(uuid) | yes |

#### `POST /api/v1/ai/scribe/sessions`

**Start**

- Permission: `ai.scribe.use`
- operationId: `start_api_v1_ai_scribe_sessions_post`
- Request body: `ScribeSessionIn`
- Response: `201 ScribeSessionOut`

#### `GET /api/v1/ai/scribe/sessions/{sid}`

**Get Session**

- Permission: `ai.scribe.use`
- operationId: `get_session_api_v1_ai_scribe_sessions__sid__get`
- Request body: -
- Response: `200 ScribeSessionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `sid` | path | string(uuid) | yes |

#### `POST /api/v1/ai/scribe/sessions/{sid}/accept`

**Accept**

- Permission: `ai.scribe.use`
- operationId: `accept_api_v1_ai_scribe_sessions__sid__accept_post`
- Request body: `ScribeAcceptIn`
- Response: `200 ScribeSessionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `sid` | path | string(uuid) | yes |

#### `POST /api/v1/ai/scribe/sessions/{sid}/discard`

**Discard**

- Permission: `ai.scribe.use`
- operationId: `discard_api_v1_ai_scribe_sessions__sid__discard_post`
- Request body: -
- Response: `200 ScribeSessionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `sid` | path | string(uuid) | yes |

#### `POST /api/v1/ai/scribe/sessions/{sid}/transcript`

**Transcript**

- Permission: `ai.scribe.use`
- operationId: `transcript_api_v1_ai_scribe_sessions__sid__transcript_post`
- Request body: `ScribeTranscriptIn`
- Response: `200 ScribeSessionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `sid` | path | string(uuid) | yes |

### ambulance

#### `GET /api/v1/ambulance/trips`

**List Trips**

- Permission: -
- operationId: `list_trips_api_v1_ambulance_trips_get`
- Request body: -
- Response: `200 list[TripOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `hours` | query | integer | no |
| `open_only` | query | boolean | no |

#### `POST /api/v1/ambulance/trips`

**Request Trip**

- Permission: -
- operationId: `request_trip_api_v1_ambulance_trips_post`
- Request body: `TripIn`
- Response: `201 TripOut`

#### `POST /api/v1/ambulance/trips/{trip_id}/action`

**Trip Action**

- Permission: -
- operationId: `trip_action_api_v1_ambulance_trips__trip_id__action_post`
- Request body: `TripActionIn`
- Response: `200 TripOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `trip_id` | path | string(uuid) | yes |

#### `GET /api/v1/ambulance/vehicles`

**List Vehicles**

- Permission: -
- operationId: `list_vehicles_api_v1_ambulance_vehicles_get`
- Request body: -
- Response: `200 list[AmbulanceOut]`

#### `POST /api/v1/ambulance/vehicles`

**Add Vehicle**

- Permission: -
- operationId: `add_vehicle_api_v1_ambulance_vehicles_post`
- Request body: `AmbulanceIn`
- Response: `201 AmbulanceOut`

#### `POST /api/v1/ambulance/vehicles/{vehicle_id}/status`

**Set Vehicle Status**

- Permission: -
- operationId: `set_vehicle_status_api_v1_ambulance_vehicles__vehicle_id__status_post`
- Request body: `AmbulanceStatusIn`
- Response: `200 AmbulanceOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `vehicle_id` | path | string(uuid) | yes |

### appointments

#### `GET /api/v1/appointments`

**List Appointments**

- Permission: `appointment.read`
- operationId: `list_appointments_api_v1_appointments_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from_date` | query | string(date-time) \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |
| `status_filter` | query | string \| null | no |
| `to_date` | query | string(date-time) \| null | no |

#### `POST /api/v1/appointments`

**Create Appointment**

- Permission: `appointment.write`
- operationId: `create_appointment_api_v1_appointments_post`
- Idempotency-Key: supported
- Request body: `AppointmentIn`
- Response: `201 AppointmentOut`

#### `GET /api/v1/appointments/slots`

**Suggest Slots**

- Permission: `appointment.read`
- operationId: `suggest_slots_api_v1_appointments_slots_get`
- Request body: -
- Response: `200 SlotsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) | yes |
| `date` | query | string(date) | yes |
| `provider_user_id` | query | string(uuid) \| null | no |

#### `GET /api/v1/appointments/{appointment_id}`

**Get Appointment**

- Permission: `appointment.read`
- operationId: `get_appointment_api_v1_appointments__appointment_id__get`
- Request body: -
- Response: `200 AppointmentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `appointment_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/appointments/{appointment_id}`

**Update Appointment**

- Permission: `appointment.write`
- operationId: `update_appointment_api_v1_appointments__appointment_id__patch`
- Request body: `AppointmentUpdateIn`
- Response: `200 AppointmentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `appointment_id` | path | string(uuid) | yes |

### audit

#### `GET /api/v1/audit-events`

**List Audit Events**

- Permission: `audit.read`
- operationId: `list_audit_events_api_v1_audit_events_get`
- Request body: -
- Response: `200 Page`

| Parameter | In | Type | Required |
|---|---|---|---|
| `action` | query | string \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |

### auth

#### `POST /api/v1/auth/invitations/accept`

**Accept Invitation** - Join an organization from an e-mailed invitation.

- Permission: public
- operationId: `accept_invitation_api_v1_auth_invitations_accept_post`
- Request body: `InvitationAcceptIn`
- Response: `200 AuthSessionOut | MfaChallengeOut`

#### `POST /api/v1/auth/login`

**Login**

- Permission: public
- operationId: `login_api_v1_auth_login_post`
- Request body: `LoginIn`
- Response: `200 AuthSessionOut | MfaChallengeOut`

#### `POST /api/v1/auth/logout`

**Logout**

- Permission: authenticated
- operationId: `logout_api_v1_auth_logout_post`
- Request body: -
- Response: `200 object`

#### `GET /api/v1/auth/me`

**Me**

- Permission: authenticated
- operationId: `me_api_v1_auth_me_get`
- Request body: -
- Response: `200 MeOut`

#### `PATCH /api/v1/auth/me`

**Update Me** - Self-service profile: display name and professional registration

- Permission: authenticated
- operationId: `update_me_api_v1_auth_me_patch`
- Request body: `ProfileUpdateIn`
- Response: `200 MeOut`

#### `POST /api/v1/auth/mfa/disable`

**Mfa Disable**

- Permission: authenticated
- operationId: `mfa_disable_api_v1_auth_mfa_disable_post`
- Request body: `MfaDisableIn`
- Response: `200 object`

#### `GET /api/v1/auth/mfa/status`

**Mfa Status**

- Permission: authenticated
- operationId: `mfa_status_api_v1_auth_mfa_status_get`
- Request body: -
- Response: `200 MfaStatusOut`

#### `POST /api/v1/auth/mfa/totp/enable`

**Totp Enable**

- Permission: authenticated
- operationId: `totp_enable_api_v1_auth_mfa_totp_enable_post`
- Request body: `TotpCodeIn`
- Response: `200 RecoveryCodesOut`

#### `POST /api/v1/auth/mfa/totp/setup`

**Totp Setup** - Start enrolment: a pending seed that becomes active only once a code

- Permission: authenticated
- operationId: `totp_setup_api_v1_auth_mfa_totp_setup_post`
- Request body: -
- Response: `200 TotpSetupOut`

#### `POST /api/v1/auth/mfa/verify`

**Mfa Verify** - Second login step: exchange an MFA challenge + code for a session.

- Permission: public
- operationId: `mfa_verify_api_v1_auth_mfa_verify_post`
- Request body: `MfaVerifyIn`
- Response: `200 AuthSessionOut`

#### `POST /api/v1/auth/password/change`

**Password Change**

- Permission: authenticated
- operationId: `password_change_api_v1_auth_password_change_post`
- Request body: `PasswordChangeIn`
- Response: `200 object`

#### `POST /api/v1/auth/password/forgot`

**Password Forgot** - Always 202, whether or not the e-mail is registered.

- Permission: public
- operationId: `password_forgot_api_v1_auth_password_forgot_post`
- Request body: `PasswordForgotIn`
- Response: `202 object`

#### `POST /api/v1/auth/password/reset`

**Password Reset**

- Permission: public
- operationId: `password_reset_api_v1_auth_password_reset_post`
- Request body: `PasswordResetIn`
- Response: `200 object`

#### `POST /api/v1/auth/refresh`

**Refresh** - Rotate the refresh token. Replaying an already-rotated token revokes

- Permission: public
- operationId: `refresh_api_v1_auth_refresh_post`
- Request body: `RefreshIn`
- Response: `200 TokenPair`

#### `POST /api/v1/auth/register`

**Register** - Onboard a new clinic/organization with its owner account.

- Permission: public
- operationId: `register_api_v1_auth_register_post`
- Request body: `RegisterIn`
- Response: `201 AuthSessionOut`

#### `GET /api/v1/auth/sessions`

**List Sessions**

- Permission: authenticated
- operationId: `list_sessions_api_v1_auth_sessions_get`
- Request body: -
- Response: `200 list[SessionOut]`

#### `POST /api/v1/auth/sessions/revoke-others`

**Revoke Other Sessions**

- Permission: authenticated
- operationId: `revoke_other_sessions_api_v1_auth_sessions_revoke_others_post`
- Request body: -
- Response: `200 object`

#### `POST /api/v1/auth/sessions/{session_id}/revoke`

**Revoke Session**

- Permission: authenticated
- operationId: `revoke_session_api_v1_auth_sessions__session_id__revoke_post`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `session_id` | path | string(uuid) | yes |

### billing

#### `GET /api/v1/billing/invoices`

**List Invoices**

- Permission: `billing.read`
- operationId: `list_invoices_api_v1_billing_invoices_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `inv_status` | query | string \| null | no |
| `kind` | query | string \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/billing/invoices`

**Create Invoice**

- Permission: `billing.invoice`
- operationId: `create_invoice_api_v1_billing_invoices_post`
- Idempotency-Key: supported
- Request body: `InvoiceIn`
- Response: `201 InvoiceDetailOut`

#### `GET /api/v1/billing/invoices/{invoice_id}`

**Get Invoice**

- Permission: `billing.read`
- operationId: `get_invoice_api_v1_billing_invoices__invoice_id__get`
- Request body: -
- Response: `200 InvoiceDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `POST /api/v1/billing/invoices/{invoice_id}/issue`

**Issue Invoice**

- Permission: `billing.invoice`
- operationId: `issue_invoice_api_v1_billing_invoices__invoice_id__issue_post`
- Request body: -
- Response: `200 InvoiceDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `GET /api/v1/billing/invoices/{invoice_id}/ledger`

**Invoice Ledger**

- Permission: `billing.read`
- operationId: `invoice_ledger_api_v1_billing_invoices__invoice_id__ledger_get`
- Request body: -
- Response: `200 list[LedgerEntryOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `POST /api/v1/billing/invoices/{invoice_id}/payments`

**Record Payment**

- Permission: `billing.payment`
- operationId: `record_payment_api_v1_billing_invoices__invoice_id__payments_post`
- Idempotency-Key: supported
- Request body: `PaymentIn`
- Response: `201 app__schemas__PaymentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `GET /api/v1/billing/invoices/{invoice_id}/receipt`

**Invoice Receipt** - Receipt payload for the printable A4/A5 view (trilingual in web).

- Permission: `billing.read`
- operationId: `invoice_receipt_api_v1_billing_invoices__invoice_id__receipt_get`
- Request body: -
- Response: `200 ReceiptOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `POST /api/v1/billing/invoices/{invoice_id}/void`

**Void Invoice**

- Permission: `billing.invoice`
- operationId: `void_invoice_api_v1_billing_invoices__invoice_id__void_post`
- Request body: -
- Response: `200 InvoiceDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `GET /api/v1/billing/ledger`

**Org Ledger**

- Permission: `billing.read`
- operationId: `org_ledger_api_v1_billing_ledger_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |

#### `POST /api/v1/billing/payments/{payment_id}/confirm`

**Sandbox Confirm** - Sandbox gateway callback: confirm a pending payment (M7 spike).

- Permission: `billing.payment`
- operationId: `sandbox_confirm_api_v1_billing_payments__payment_id__confirm_post`
- Request body: -
- Response: `200 app__schemas__PaymentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `payment_id` | path | string(uuid) | yes |

#### `POST /api/v1/billing/payments/{payment_id}/fail`

**Sandbox Fail**

- Permission: `billing.payment`
- operationId: `sandbox_fail_api_v1_billing_payments__payment_id__fail_post`
- Request body: -
- Response: `200 app__schemas__PaymentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `payment_id` | path | string(uuid) | yes |

#### `POST /api/v1/billing/payments/{payment_id}/refund`

**Refund Payment**

- Permission: `billing.refund`
- operationId: `refund_payment_api_v1_billing_payments__payment_id__refund_post`
- Idempotency-Key: supported
- Request body: `app__schemas__RefundIn`
- Response: `201 app__schemas__RefundOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `payment_id` | path | string(uuid) | yes |

### branches

#### `GET /api/v1/branches`

**List Branches**

- Permission: `branch.read`
- operationId: `list_branches_api_v1_branches_get`
- Request body: -
- Response: `200 list[BranchOut]`

#### `POST /api/v1/branches`

**Create Branch**

- Permission: `branch.manage`
- operationId: `create_branch_api_v1_branches_post`
- Request body: `BranchIn`
- Response: `201 BranchOut`

#### `GET /api/v1/branches/{branch_id}`

**Get Branch** - Identifier manipulation across tenants returns 404 (RLS hides the row).

- Permission: `branch.read`
- operationId: `get_branch_api_v1_branches__branch_id__get`
- Request body: -
- Response: `200 BranchOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/branches/{branch_id}`

**Update Branch**

- Permission: `branch.manage`
- operationId: `update_branch_api_v1_branches__branch_id__patch`
- Request body: `BranchUpdateIn`
- Response: `200 BranchOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | path | string(uuid) | yes |

### checkin

#### `POST /api/v1/checkin/appointments/{appointment_id}/token`

**Issue Token** - Create (or replace) the appointment's check-in QR token. The raw token

- Permission: `checkin.manage`
- operationId: `issue_token_api_v1_checkin_appointments__appointment_id__token_post`
- Request body: -
- Response: `201 CheckinIssueOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `appointment_id` | path | string(uuid) | yes |

#### `POST /api/v1/checkin/confirm`

**Confirm**

- Permission: `checkin.manage`
- operationId: `confirm_api_v1_checkin_confirm_post`
- Request body: `CheckinCodeIn`
- Response: `200 CheckinConfirmOut`

#### `POST /api/v1/checkin/kiosk`

**Kiosk** - Self check-in on a reception-owned kiosk: confirm and show ONLY the

- Permission: `checkin.manage`
- operationId: `kiosk_api_v1_checkin_kiosk_post`
- Request body: `CheckinCodeIn`
- Response: `200 KioskCheckinOut`

#### `POST /api/v1/checkin/verify`

**Verify** - Look a scanned code up WITHOUT checking in: minimal context so staff

- Permission: `checkin.manage`
- operationId: `verify_api_v1_checkin_verify_post`
- Request body: `CheckinCodeIn`
- Response: `200 CheckinVerifyOut`

### clinical-documents

#### `GET /api/v1/documents`

**List Documents**

- Permission: -
- operationId: `list_documents_api_v1_documents_get`
- Request body: -
- Response: `200 list[DocumentOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | query | string(uuid) \| null | no |
| `kind` | query | string \| null | no |
| `limit` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/documents`

**Create Document**

- Permission: -
- operationId: `create_document_api_v1_documents_post`
- Request body: `DocumentIn`
- Response: `201 DocumentOut`

#### `GET /api/v1/documents/templates/fields`

**Document Fields**

- Permission: -
- operationId: `document_fields_api_v1_documents_templates_fields_get`
- Request body: -
- Response: `200 dict[str, dict[str, boolean]]`

#### `GET /api/v1/documents/{doc_id}`

**Get Document**

- Permission: -
- operationId: `get_document_api_v1_documents__doc_id__get`
- Request body: -
- Response: `200 DocumentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `doc_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/documents/{doc_id}`

**Edit Document**

- Permission: -
- operationId: `edit_document_api_v1_documents__doc_id__patch`
- Request body: `DocumentPatch`
- Response: `200 DocumentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `doc_id` | path | string(uuid) | yes |

#### `POST /api/v1/documents/{doc_id}/sign`

**Sign Document**

- Permission: -
- operationId: `sign_document_api_v1_documents__doc_id__sign_post`
- Request body: `DocumentSignIn`
- Response: `200 DocumentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `doc_id` | path | string(uuid) | yes |

#### `POST /api/v1/documents/{doc_id}/void`

**Void Document**

- Permission: -
- operationId: `void_document_api_v1_documents__doc_id__void_post`
- Request body: `DocumentVoidIn`
- Response: `200 DocumentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `doc_id` | path | string(uuid) | yes |

### communications

#### `GET /api/v1/comms/delivery-log`

**Delivery Log**

- Permission: `comms.read`
- operationId: `delivery_log_api_v1_comms_delivery_log_get`
- Request body: -
- Response: `200 DeliveryPage`

| Parameter | In | Type | Required |
|---|---|---|---|
| `appointment_id` | query | string(uuid) \| null | no |
| `channel` | query | string \| null | no |
| `follow_up_id` | query | string(uuid) \| null | no |
| `from_date` | query | string(date-time) \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |
| `purpose` | query | string \| null | no |
| `status` | query | string \| null | no |
| `to_date` | query | string(date-time) \| null | no |

#### `GET /api/v1/comms/overview`

**Overview**

- Permission: `comms.read`
- operationId: `overview_api_v1_comms_overview_get`
- Request body: -
- Response: `200 CommsOverview`

#### `GET /api/v1/comms/patients/{patient_id}`

**Patient Comms**

- Permission: `patient.read`
- operationId: `patient_comms_api_v1_comms_patients__patient_id__get`
- Request body: -
- Response: `200 PatientCommsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |

#### `PUT /api/v1/comms/patients/{patient_id}/consent`

**Put Consent**

- Permission: `comms.consent`
- operationId: `put_consent_api_v1_comms_patients__patient_id__consent_put`
- Request body: `ConsentIn`
- Response: `200 PatientCommsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |

#### `POST /api/v1/comms/patients/{patient_id}/opt-out`

**Opt Out**

- Permission: `comms.consent`
- operationId: `opt_out_api_v1_comms_patients__patient_id__opt_out_post`
- Request body: `OptOutIn`
- Response: `200 PatientCommsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |

#### `PUT /api/v1/comms/patients/{patient_id}/preferences`

**Put Preferences**

- Permission: `comms.consent`
- operationId: `put_preferences_api_v1_comms_patients__patient_id__preferences_put`
- Request body: `PreferencesIn`
- Response: `200 PatientCommsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |

#### `GET /api/v1/comms/placeholders`

**Placeholders**

- Permission: `comms.read`
- operationId: `placeholders_api_v1_comms_placeholders_get`
- Request body: -
- Response: `200 PlaceholderCatalog`

#### `POST /api/v1/comms/reminders/run`

**Run Reminders**

- Permission: `comms.send`
- operationId: `run_reminders_api_v1_comms_reminders_run_post`
- Request body: `ReminderRunIn`
- Response: `200 ReminderRunOut`

#### `GET /api/v1/comms/settings`

**Get Comms Settings**

- Permission: `comms.read`
- operationId: `get_comms_settings_api_v1_comms_settings_get`
- Request body: -
- Response: `200 CommsSettingsOut`

#### `PUT /api/v1/comms/settings`

**Put Comms Settings**

- Permission: `comms.manage`
- operationId: `put_comms_settings_api_v1_comms_settings_put`
- Request body: `CommsSettingsIn`
- Response: `200 CommsSettingsOut`

#### `GET /api/v1/comms/templates`

**List Templates**

- Permission: `comms.read`
- operationId: `list_templates_api_v1_comms_templates_get`
- Request body: -
- Response: `200 list[TemplateOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `channel` | query | string \| null | no |
| `include_inactive` | query | boolean | no |
| `language` | query | string \| null | no |
| `purpose` | query | string \| null | no |

#### `POST /api/v1/comms/templates`

**Create Template**

- Permission: `comms.manage`
- operationId: `create_template_api_v1_comms_templates_post`
- Request body: `TemplateIn`
- Response: `201 TemplateOut`

#### `POST /api/v1/comms/templates/preview`

**Preview**

- Permission: `comms.read`
- operationId: `preview_api_v1_comms_templates_preview_post`
- Request body: `PreviewIn`
- Response: `200 PreviewOut`

#### `PATCH /api/v1/comms/templates/{template_id}`

**Update Template**

- Permission: `comms.manage`
- operationId: `update_template_api_v1_comms_templates__template_id__patch`
- Request body: `TemplateUpdateIn`
- Response: `200 TemplateOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `template_id` | path | string(uuid) | yes |

### dev

#### `GET /api/v1/dev/outbox`

**Outbox**

- Permission: public
- operationId: `outbox_api_v1_dev_outbox_get`
- Request body: -
- Response: `200 list[OutboxMessageOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |

### devices

#### `GET /api/v1/device-readings`

**List Readings**

- Permission: public
- operationId: `list_readings_api_v1_device_readings_get`
- Request body: -
- Response: `200 list[ReadingOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `encounter_id` | query | string(uuid) | yes |
| `status` | query | string | no |

#### `POST /api/v1/device-readings`

**Capture Reading**

- Permission: `device.capture`
- operationId: `capture_reading_api_v1_device_readings_post`
- Request body: `ReadingIn`
- Response: `201 ReadingOut`

#### `GET /api/v1/device-readings/{reading_id}`

**Get Reading**

- Permission: public
- operationId: `get_reading_api_v1_device_readings__reading_id__get`
- Request body: -
- Response: `200 ReadingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `reading_id` | path | string(uuid) | yes |

#### `POST /api/v1/device-readings/{reading_id}/accept`

**Accept Reading** - The clinician confirms the reading belongs to this patient, now; it is

- Permission: `device.review`
- operationId: `accept_reading_api_v1_device_readings__reading_id__accept_post`
- Request body: `AcceptIn`
- Response: `200 ReadingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `reading_id` | path | string(uuid) | yes |

#### `POST /api/v1/device-readings/{reading_id}/reject`

**Reject Reading**

- Permission: `device.review`
- operationId: `reject_reading_api_v1_device_readings__reading_id__reject_post`
- Request body: `RejectIn`
- Response: `200 ReadingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `reading_id` | path | string(uuid) | yes |

#### `GET /api/v1/devices`

**List Devices**

- Permission: `device.read`
- operationId: `list_devices_api_v1_devices_get`
- Request body: -
- Response: `200 list[DeviceOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `include_retired` | query | boolean | no |

#### `POST /api/v1/devices`

**Register Device**

- Permission: `device.manage`
- operationId: `register_device_api_v1_devices_post`
- Request body: `DeviceIn`
- Response: `201 DeviceOut`

#### `POST /api/v1/devices/{device_id}/retire`

**Retire Device**

- Permission: `device.manage`
- operationId: `retire_device_api_v1_devices__device_id__retire_post`
- Request body: -
- Response: `200 DeviceOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `device_id` | path | string(uuid) | yes |

#### `POST /api/v1/devices/{device_id}/verify-address`

**Verify Address** - Pairing on a phone: is the device in hand the registered one? The

- Permission: `device.capture`
- operationId: `verify_address_api_v1_devices__device_id__verify_address_post`
- Request body: `AddressCheckIn`
- Response: `200 AddressCheckOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `device_id` | path | string(uuid) | yes |

### emergency

#### `GET /api/v1/er/board`

**Er Board** - Open visits, most urgent first (triage 1 first; untriaged after level 1–2,

- Permission: -
- operationId: `er_board_api_v1_er_board_get`
- Request body: -
- Response: `200 list[ErVisitOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `include_closed_hours` | query | integer | no |

#### `GET /api/v1/er/mlc-register`

**Mlc Register**

- Permission: -
- operationId: `mlc_register_api_v1_er_mlc_register_get`
- Request body: -
- Response: `200 list[ErVisitOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from` | query | string(date) \| null | no |
| `to` | query | string(date) \| null | no |

#### `POST /api/v1/er/visits`

**Register Visit**

- Permission: -
- operationId: `register_visit_api_v1_er_visits_post`
- Idempotency-Key: supported
- Request body: `ErVisitIn`
- Response: `201 ErVisitOut`

#### `GET /api/v1/er/visits/{visit_id}`

**Get Visit**

- Permission: -
- operationId: `get_visit_api_v1_er_visits__visit_id__get`
- Request body: -
- Response: `200 ErVisitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `visit_id` | path | string(uuid) | yes |

#### `POST /api/v1/er/visits/{visit_id}/dispose`

**Dispose**

- Permission: -
- operationId: `dispose_api_v1_er_visits__visit_id__dispose_post`
- Request body: `ErDisposeIn`
- Response: `200 ErVisitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `visit_id` | path | string(uuid) | yes |

#### `POST /api/v1/er/visits/{visit_id}/link-patient`

**Link Patient** - Attach a registered patient to an unidentified arrival (once).

- Permission: -
- operationId: `link_patient_api_v1_er_visits__visit_id__link_patient_post`
- Request body: `ErLinkIn`
- Response: `200 ErVisitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `visit_id` | path | string(uuid) | yes |

#### `POST /api/v1/er/visits/{visit_id}/mlc`

**Mark Mlc**

- Permission: -
- operationId: `mark_mlc_api_v1_er_visits__visit_id__mlc_post`
- Request body: `ErMlcIn`
- Response: `200 ErVisitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `visit_id` | path | string(uuid) | yes |

#### `POST /api/v1/er/visits/{visit_id}/notes`

**Add Note**

- Permission: -
- operationId: `add_note_api_v1_er_visits__visit_id__notes_post`
- Request body: `ErNoteIn`
- Response: `200 ErVisitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `visit_id` | path | string(uuid) | yes |

#### `POST /api/v1/er/visits/{visit_id}/status`

**Set Status**

- Permission: -
- operationId: `set_status_api_v1_er_visits__visit_id__status_post`
- Request body: `ErStatusIn`
- Response: `200 ErVisitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `visit_id` | path | string(uuid) | yes |

#### `POST /api/v1/er/visits/{visit_id}/triage`

**Triage**

- Permission: -
- operationId: `triage_api_v1_er_visits__visit_id__triage_post`
- Request body: `ErTriageIn`
- Response: `200 ErVisitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `visit_id` | path | string(uuid) | yes |

### encounters

#### `GET /api/v1/encounters`

**List Encounters**

- Permission: `encounter.read`
- operationId: `list_encounters_api_v1_encounters_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `enc_status` | query | string \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/encounters`

**Start Encounter**

- Permission: `encounter.write`
- operationId: `start_encounter_api_v1_encounters_post`
- Idempotency-Key: supported
- Request body: `EncounterIn`
- Response: `201 EncounterOut`

#### `GET /api/v1/encounters/{encounter_id}`

**Get Encounter**

- Permission: `encounter.read`
- operationId: `get_encounter_api_v1_encounters__encounter_id__get`
- Request body: -
- Response: `200 EncounterDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `encounter_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/encounters/{encounter_id}`

**Update Encounter**

- Permission: `encounter.write`
- operationId: `update_encounter_api_v1_encounters__encounter_id__patch`
- Request body: `EncounterUpdateIn`
- Response: `200 EncounterOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `encounter_id` | path | string(uuid) | yes |

#### `POST /api/v1/encounters/{encounter_id}/complete`

**Complete Encounter**

- Permission: `encounter.write`
- operationId: `complete_encounter_api_v1_encounters__encounter_id__complete_post`
- Request body: -
- Response: `200 EncounterOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `encounter_id` | path | string(uuid) | yes |

#### `POST /api/v1/encounters/{encounter_id}/diagnoses`

**Add Diagnosis**

- Permission: `encounter.write`
- operationId: `add_diagnosis_api_v1_encounters__encounter_id__diagnoses_post`
- Request body: `DiagnosisIn`
- Response: `201 DiagnosisOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `encounter_id` | path | string(uuid) | yes |

#### `POST /api/v1/encounters/{encounter_id}/vitals`

**Record Vitals**

- Permission: `encounter.write`
- operationId: `record_vitals_api_v1_encounters__encounter_id__vitals_post`
- Request body: `VitalsIn`
- Response: `201 VitalsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `encounter_id` | path | string(uuid) | yes |

### expenses

#### `GET /api/v1/expenses`

**List Expenses**

- Permission: `expense.read`
- operationId: `list_expenses_api_v1_expenses_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `category` | query | string \| null | no |
| `from` | query | string(date) \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `status` | query | string \| null | no |
| `to` | query | string(date) \| null | no |

#### `POST /api/v1/expenses`

**Record Expense**

- Permission: `expense.manage`
- operationId: `record_expense_api_v1_expenses_post`
- Idempotency-Key: supported
- Request body: `ExpenseIn`
- Response: `201 ExpenseOut`

#### `GET /api/v1/expenses/summary`

**Expense Summary** - Per-category totals for the period (recorded expenses only).

- Permission: `expense.read`
- operationId: `expense_summary_api_v1_expenses_summary_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from` | query | string(date) \| null | no |
| `to` | query | string(date) \| null | no |

#### `POST /api/v1/expenses/{expense_id}/void`

**Void Expense**

- Permission: `expense.manage`
- operationId: `void_expense_api_v1_expenses__expense_id__void_post`
- Request body: `ExpenseVoidIn`
- Response: `200 ExpenseOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `expense_id` | path | string(uuid) | yes |

### fhir

#### `GET /api/v1/fhir/R4/Patient`

**Search Patient**

- Permission: `fhir.read`
- operationId: `search_patient_api_v1_fhir_R4_Patient_get`
- Request body: -
- Response: `200 (no body)`

| Parameter | In | Type | Required |
|---|---|---|---|
| `identifier` | query | string | yes |

#### `GET /api/v1/fhir/R4/Patient/{patient_id}`

**Read Patient**

- Permission: `fhir.read`
- operationId: `read_patient_api_v1_fhir_R4_Patient__patient_id__get`
- Request body: -
- Response: `200 (no body)`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string | yes |

#### `GET /api/v1/fhir/R4/Patient/{patient_id}/$everything`

**Patient Everything**

- Permission: `fhir.read`
- operationId: `patient_everything_api_v1_fhir_R4_Patient__patient_id___everything_get`
- Request body: -
- Response: `200 (no body)`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string | yes |

#### `GET /api/v1/fhir/R4/metadata`

**Fhir Metadata**

- Permission: -
- operationId: `fhir_metadata_api_v1_fhir_R4_metadata_get`
- Request body: -
- Response: `200 (no body)`

### follow-ups

#### `GET /api/v1/follow-ups`

**List Follow Ups**

- Permission: `followup.read`
- operationId: `list_follow_ups_api_v1_follow_ups_get`
- Request body: -
- Response: `200 list[FollowUpOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `bucket` | query | string \| null | no |
| `limit` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |
| `status` | query | string \| null | no |

#### `POST /api/v1/follow-ups`

**Create Follow Up**

- Permission: `followup.create`
- operationId: `create_follow_up_api_v1_follow_ups_post`
- Idempotency-Key: supported
- Request body: `FollowUpIn`
- Response: `201 FollowUpOut`

#### `GET /api/v1/follow-ups/missed-appointments`

**Missed**

- Permission: `followup.read`
- operationId: `missed_api_v1_follow_ups_missed_appointments_get`
- Request body: -
- Response: `200 list[MissedAppointmentOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `days` | query | integer | no |

#### `POST /api/v1/follow-ups/missed-appointments/{appointment_id}/notify`

**Notify Missed**

- Permission: `comms.send`
- operationId: `notify_missed_api_v1_follow_ups_missed_appointments__appointment_id__notify_post`
- Request body: `NotifyIn`
- Response: `200 SendResultOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `appointment_id` | path | string(uuid) | yes |

#### `GET /api/v1/follow-ups/summary`

**Summary**

- Permission: `followup.read`
- operationId: `summary_api_v1_follow_ups_summary_get`
- Request body: -
- Response: `200 dict[str, integer]`

#### `GET /api/v1/follow-ups/{follow_up_id}`

**Get Follow Up**

- Permission: `followup.read`
- operationId: `get_follow_up_api_v1_follow_ups__follow_up_id__get`
- Request body: -
- Response: `200 FollowUpOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `follow_up_id` | path | string(uuid) | yes |

#### `POST /api/v1/follow-ups/{follow_up_id}/book`

**Book**

- Permission: `followup.write`
- operationId: `book_api_v1_follow_ups__follow_up_id__book_post`
- Request body: `FollowUpBookIn`
- Response: `200 FollowUpOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `follow_up_id` | path | string(uuid) | yes |

#### `POST /api/v1/follow-ups/{follow_up_id}/cancel`

**Cancel**

- Permission: `followup.write`
- operationId: `cancel_api_v1_follow_ups__follow_up_id__cancel_post`
- Request body: `FollowUpActionIn`
- Response: `200 FollowUpOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `follow_up_id` | path | string(uuid) | yes |

#### `POST /api/v1/follow-ups/{follow_up_id}/complete`

**Complete**

- Permission: `followup.write`
- operationId: `complete_api_v1_follow_ups__follow_up_id__complete_post`
- Request body: `FollowUpActionIn`
- Response: `200 FollowUpOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `follow_up_id` | path | string(uuid) | yes |

#### `POST /api/v1/follow-ups/{follow_up_id}/missed`

**Mark Missed**

- Permission: `followup.write`
- operationId: `mark_missed_api_v1_follow_ups__follow_up_id__missed_post`
- Request body: `FollowUpActionIn`
- Response: `200 FollowUpOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `follow_up_id` | path | string(uuid) | yes |

#### `POST /api/v1/follow-ups/{follow_up_id}/remind`

**Remind**

- Permission: `comms.send`
- operationId: `remind_api_v1_follow_ups__follow_up_id__remind_post`
- Request body: `NotifyIn`
- Response: `200 SendResultOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `follow_up_id` | path | string(uuid) | yes |

### icu

#### `GET /api/v1/ipd/admissions/{admission_id}/icu-observations`

**Icu Flowsheet**

- Permission: -
- operationId: `icu_flowsheet_api_v1_ipd_admissions__admission_id__icu_observations_get`
- Request body: -
- Response: `200 list[IcuObsOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |
| `hours` | query | integer | no |

#### `POST /api/v1/ipd/admissions/{admission_id}/icu-observations`

**Add Icu Obs**

- Permission: -
- operationId: `add_icu_obs_api_v1_ipd_admissions__admission_id__icu_observations_post`
- Request body: `IcuObsIn`
- Response: `201 IcuObsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/icu-observations/{obs_id}/void`

**Void Icu Obs**

- Permission: -
- operationId: `void_icu_obs_api_v1_ipd_icu_observations__obs_id__void_post`
- Request body: `IoVoidIn`
- Response: `200 IcuObsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `obs_id` | path | string(uuid) | yes |

### insurance-tpa

#### `GET /api/v1/tpa/claims`

**List Claims**

- Permission: -
- operationId: `list_claims_api_v1_tpa_claims_get`
- Request body: -
- Response: `200 list[ClaimOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | query | string(uuid) \| null | no |
| `status` | query | string \| null | no |

#### `POST /api/v1/tpa/claims`

**Open Claim**

- Permission: -
- operationId: `open_claim_api_v1_tpa_claims_post`
- Request body: `ClaimIn`
- Response: `201 ClaimOut`

#### `GET /api/v1/tpa/claims/{claim_id}`

**Get Claim**

- Permission: -
- operationId: `get_claim_api_v1_tpa_claims__claim_id__get`
- Request body: -
- Response: `200 ClaimOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `claim_id` | path | string(uuid) | yes |

#### `POST /api/v1/tpa/claims/{claim_id}/transition`

**Transition Claim**

- Permission: -
- operationId: `transition_claim_api_v1_tpa_claims__claim_id__transition_post`
- Request body: `ClaimTransitionIn`
- Response: `200 ClaimOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `claim_id` | path | string(uuid) | yes |

#### `GET /api/v1/tpa/payers`

**List Payers**

- Permission: -
- operationId: `list_payers_api_v1_tpa_payers_get`
- Request body: -
- Response: `200 list[PayerOut]`

#### `POST /api/v1/tpa/payers`

**Add Payer**

- Permission: -
- operationId: `add_payer_api_v1_tpa_payers_post`
- Request body: `PayerIn`
- Response: `201 PayerOut`

#### `GET /api/v1/tpa/policies`

**List Policies**

- Permission: -
- operationId: `list_policies_api_v1_tpa_policies_get`
- Request body: -
- Response: `200 list[PolicyOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | query | string(uuid) | yes |

#### `POST /api/v1/tpa/policies`

**Add Policy**

- Permission: -
- operationId: `add_policy_api_v1_tpa_policies_post`
- Request body: `PolicyIn`
- Response: `201 PolicyOut`

### inventory

#### `GET /api/v1/inventory/alerts`

**Low Stock Alerts**

- Permission: `inventory.read`
- operationId: `low_stock_alerts_api_v1_inventory_alerts_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |

#### `GET /api/v1/inventory/items`

**List Items**

- Permission: `inventory.read`
- operationId: `list_items_api_v1_inventory_items_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `limit` | query | integer | no |
| `low_only` | query | boolean | no |
| `offset` | query | integer | no |
| `q` | query | string \| null | no |
| `status` | query | string \| null | no |

#### `POST /api/v1/inventory/items`

**Create Item**

- Permission: `inventory.manage`
- operationId: `create_item_api_v1_inventory_items_post`
- Request body: `InventoryItemIn`
- Response: `201 InventoryItemOut`

#### `PATCH /api/v1/inventory/items/{item_id}`

**Update Item**

- Permission: `inventory.manage`
- operationId: `update_item_api_v1_inventory_items__item_id__patch`
- Request body: `InventoryItemUpdateIn`
- Response: `200 InventoryItemOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `item_id` | path | string(uuid) | yes |

#### `POST /api/v1/inventory/items/{item_id}/movements`

**Post Movement**

- Permission: `inventory.manage`
- operationId: `post_movement_api_v1_inventory_items__item_id__movements_post`
- Idempotency-Key: supported
- Request body: `InventoryMovementIn`
- Response: `201 InventoryMovementOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `item_id` | path | string(uuid) | yes |

#### `GET /api/v1/inventory/movements`

**List Movements**

- Permission: `inventory.read`
- operationId: `list_movements_api_v1_inventory_movements_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `item_id` | query | string(uuid) \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |

### ipd

#### `GET /api/v1/ipd/admissions`

**List Admissions**

- Permission: `bed.read`
- operationId: `list_admissions_api_v1_ipd_admissions_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `status` | query | string \| null | no |
| `ward_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/ipd/admissions`

**Admit Patient**

- Permission: `admission.manage`
- operationId: `admit_patient_api_v1_ipd_admissions_post`
- Idempotency-Key: supported
- Request body: `AdmissionIn`
- Response: `201 AdmissionOut`

#### `GET /api/v1/ipd/admissions/{admission_id}`

**Get Admission**

- Permission: `bed.read`
- operationId: `get_admission_api_v1_ipd_admissions__admission_id__get`
- Request body: -
- Response: `200 AdmissionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/discharge`

**Discharge Admission**

- Permission: `discharge`
- operationId: `discharge_admission_api_v1_ipd_admissions__admission_id__discharge_post`
- Request body: `DischargeIn`
- Response: `200 AdmissionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/admissions/{admission_id}/nursing`

**List Nursing Records**

- Permission: `nursing.read`
- operationId: `list_nursing_records_api_v1_ipd_admissions__admission_id__nursing_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |
| `limit` | query | integer | no |
| `offset` | query | integer | no |

#### `POST /api/v1/ipd/admissions/{admission_id}/nursing`

**Add Nursing Record**

- Permission: `nursing.write`
- operationId: `add_nursing_record_api_v1_ipd_admissions__admission_id__nursing_post`
- Request body: `NursingRecordIn`
- Response: `201 NursingRecordOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/transfer`

**Transfer Admission**

- Permission: `admission.manage`
- operationId: `transfer_admission_api_v1_ipd_admissions__admission_id__transfer_post`
- Request body: `TransferIn`
- Response: `200 AdmissionOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/beds`

**List Beds**

- Permission: `bed.read`
- operationId: `list_beds_api_v1_ipd_beds_get`
- Request body: -
- Response: `200 list[BedOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `status` | query | string \| null | no |
| `ward_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/ipd/beds`

**Create Bed**

- Permission: `bed.manage`
- operationId: `create_bed_api_v1_ipd_beds_post`
- Request body: `BedIn`
- Response: `201 BedOut`

#### `PATCH /api/v1/ipd/beds/{bed_id}`

**Update Bed**

- Permission: `bed.manage`
- operationId: `update_bed_api_v1_ipd_beds__bed_id__patch`
- Request body: `BedUpdateIn`
- Response: `200 BedOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `bed_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/wards`

**List Wards**

- Permission: `bed.read`
- operationId: `list_wards_api_v1_ipd_wards_get`
- Request body: -
- Response: `200 list[WardOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/ipd/wards`

**Create Ward**

- Permission: `bed.manage`
- operationId: `create_ward_api_v1_ipd_wards_post`
- Request body: `WardIn`
- Response: `201 WardOut`

### ipd-billing

#### `GET /api/v1/ipd/admissions/{admission_id}/bill`

**Running Bill**

- Permission: `ipd.billing`
- operationId: `running_bill_api_v1_ipd_admissions__admission_id__bill_get`
- Request body: -
- Response: `200 BillOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/admissions/{admission_id}/charges`

**List Charges**

- Permission: `ipd.billing`
- operationId: `list_charges_api_v1_ipd_admissions__admission_id__charges_get`
- Request body: -
- Response: `200 list[ChargeOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |
| `include_void` | query | boolean | no |

#### `POST /api/v1/ipd/admissions/{admission_id}/charges`

**Post Charge** - Post a tariff item (its own rate and GST apply) or an ad-hoc line.

- Permission: `ipd.charge`
- operationId: `post_charge_api_v1_ipd_admissions__admission_id__charges_post`
- Idempotency-Key: supported
- Request body: `ChargeIn`
- Response: `201 ChargeOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/charges/from-lab`

**Post Lab** - Post a lab order of this patient, ordered during the stay. Each test is

- Permission: `ipd.charge`
- operationId: `post_lab_api_v1_ipd_admissions__admission_id__charges_from_lab_post`
- Request body: `PostLabIn`
- Response: `200 PostResultOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/charges/from-pharmacy`

**Post Pharmacy** - Post a ward dispense of this patient, made during the stay, at the

- Permission: `ipd.charge`
- operationId: `post_pharmacy_api_v1_ipd_admissions__admission_id__charges_from_pharmacy_post`
- Request body: `PostPharmacyIn`
- Response: `200 PostResultOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/credit-notes`

**Ipd Credit Note** - A correction after settlement (an adjustment credit note). Whatever is

- Permission: `ipd.discount_approve`
- operationId: `ipd_credit_note_api_v1_ipd_admissions__admission_id__credit_notes_post`
- Request body: `IpdCreditNoteIn`
- Response: `201 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/deposits`

**Take Deposit** - An advance (deposit) receipt. Recorded only; no live payment gateway.

- Permission: `ipd.billing`
- operationId: `take_deposit_api_v1_ipd_admissions__admission_id__deposits_post`
- Idempotency-Key: supported
- Request body: `DepositIn`
- Response: `201 DepositOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/deposits/refund`

**Refund Deposit** - Hand back part of the advance before settlement.

- Permission: `ipd.billing`
- operationId: `refund_deposit_api_v1_ipd_admissions__admission_id__deposits_refund_post`
- Request body: `DepositIn`
- Response: `201 DepositOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/discounts`

**Request Discount**

- Permission: `ipd.billing`
- operationId: `request_discount_api_v1_ipd_admissions__admission_id__discounts_post`
- Request body: `DiscountIn`
- Response: `201 DiscountOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/package`

**Apply Package**

- Permission: `ipd.billing`
- operationId: `apply_package_api_v1_ipd_admissions__admission_id__package_post`
- Request body: `ApplyPackageIn`
- Response: `201 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/package/void`

**Void Package**

- Permission: `ipd.billing`
- operationId: `void_package_api_v1_ipd_admissions__admission_id__package_void_post`
- Request body: `VoidIn`
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/settle`

**Settle** - Discharge settlement: freeze the running bill into the final IPD

- Permission: `ipd.billing`
- operationId: `settle_api_v1_ipd_admissions__admission_id__settle_post`
- Idempotency-Key: supported
- Request body: `SettleIn`
- Response: `201 InvoiceDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/billing/admissions`

**Billing Worklist** - Stays for the billing desk: in-house, discharged awaiting settlement, settled.

- Permission: `ipd.billing`
- operationId: `billing_worklist_api_v1_ipd_billing_admissions_get`
- Request body: -
- Response: `200 list[object]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `status` | query | string | no |

#### `GET /api/v1/ipd/billing/room-tariffs`

**List Ward Rooms**

- Permission: `ipd.billing`
- operationId: `list_ward_rooms_api_v1_ipd_billing_room_tariffs_get`
- Request body: -
- Response: `200 list[object]`

#### `GET /api/v1/ipd/billing/settings`

**Get Settings**

- Permission: `ipd.billing`
- operationId: `get_settings_api_v1_ipd_billing_settings_get`
- Request body: -
- Response: `200 IpdSettingsOut`

#### `PUT /api/v1/ipd/billing/settings`

**Put Settings** - The owner's bed-day rule and discount limit. A change applies to every

- Permission: `ipd.tariff`
- operationId: `put_settings_api_v1_ipd_billing_settings_put`
- Request body: `IpdSettingsIn`
- Response: `200 IpdSettingsOut`

#### `POST /api/v1/ipd/charges/{charge_id}/void`

**Void Charge**

- Permission: `ipd.charge`
- operationId: `void_charge_api_v1_ipd_charges__charge_id__void_post`
- Request body: `VoidIn`
- Response: `200 ChargeOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `charge_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/discounts/pending`

**Pending Discounts**

- Permission: `ipd.discount_approve`
- operationId: `pending_discounts_api_v1_ipd_discounts_pending_get`
- Request body: -
- Response: `200 list[object]`

#### `POST /api/v1/ipd/discounts/{discount_id}/decide`

**Decide Discount**

- Permission: `ipd.discount_approve`
- operationId: `decide_discount_api_v1_ipd_discounts__discount_id__decide_post`
- Request body: `DiscountDecisionIn`
- Response: `200 DiscountOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `discount_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/packages`

**List Packages**

- Permission: `ipd.billing`
- operationId: `list_packages_api_v1_ipd_packages_get`
- Request body: -
- Response: `200 list[PackageOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `include_inactive` | query | boolean | no |

#### `POST /api/v1/ipd/packages`

**Create Package**

- Permission: `ipd.tariff`
- operationId: `create_package_api_v1_ipd_packages_post`
- Request body: `PackageIn`
- Response: `201 PackageOut`

#### `PATCH /api/v1/ipd/packages/{package_id}`

**Update Package** - Stays that already carry the package keep the price frozen on them.

- Permission: `ipd.tariff`
- operationId: `update_package_api_v1_ipd_packages__package_id__patch`
- Request body: `PackageIn`
- Response: `200 PackageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `package_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/reports/outstanding`

**Outstanding Report** - In-house and unsettled stays (running bill against advance) and settled

- Permission: `ipd.reports`
- operationId: `outstanding_report_api_v1_ipd_reports_outstanding_get`
- Request body: -
- Response: `200 object`

#### `GET /api/v1/ipd/reports/revenue`

**Revenue Report** - Settled IPD invoices issued in the range (UTC dates), with the split by

- Permission: `ipd.reports`
- operationId: `revenue_report_api_v1_ipd_reports_revenue_get`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from` | query | string(date) \| null | no |
| `to` | query | string(date) \| null | no |

#### `GET /api/v1/ipd/tariff`

**List Tariff**

- Permission: `ipd.billing`
- operationId: `list_tariff_api_v1_ipd_tariff_get`
- Request body: -
- Response: `200 list[TariffOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `category` | query | string \| null | no |
| `include_inactive` | query | boolean | no |

#### `POST /api/v1/ipd/tariff`

**Create Tariff**

- Permission: `ipd.tariff`
- operationId: `create_tariff_api_v1_ipd_tariff_post`
- Request body: `TariffIn`
- Response: `201 TariffOut`

#### `PATCH /api/v1/ipd/tariff/{tariff_id}`

**Update Tariff** - A rate change applies to charges posted from now on and to bed days of

- Permission: `ipd.tariff`
- operationId: `update_tariff_api_v1_ipd_tariff__tariff_id__patch`
- Request body: `TariffPatch`
- Response: `200 TariffOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `tariff_id` | path | string(uuid) | yes |

#### `PUT /api/v1/ipd/wards/{ward_id}/room-tariff`

**Set Ward Room** - Give a ward its room category (a 'room' tariff item: the daily bed charge).

- Permission: `ipd.tariff`
- operationId: `set_ward_room_api_v1_ipd_wards__ward_id__room_tariff_put`
- Request body: `WardRoomIn`
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `ward_id` | path | string(uuid) | yes |

### lab

#### `GET /api/v1/lab/orders`

**List Lab Orders**

- Permission: `lab.read`
- operationId: `list_lab_orders_api_v1_lab_orders_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |
| `status` | query | string \| null | no |

#### `POST /api/v1/lab/orders`

**Post Lab Order**

- Permission: `lab.order`
- operationId: `post_lab_order_api_v1_lab_orders_post`
- Idempotency-Key: supported
- Request body: `LabOrderIn`
- Response: `201 LabOrderDetailOut`

#### `GET /api/v1/lab/orders/{order_id}`

**Get Lab Order**

- Permission: `lab.read`
- operationId: `get_lab_order_api_v1_lab_orders__order_id__get`
- Request body: -
- Response: `200 LabOrderDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/orders/{order_id}/cancel`

**Post Cancel Order**

- Permission: `lab.order`
- operationId: `post_cancel_order_api_v1_lab_orders__order_id__cancel_post`
- Request body: `CancelLabOrderIn`
- Response: `200 LabOrderDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/orders/{order_id}/results`

**Post Import Results**

- Permission: `lab.import`
- operationId: `post_import_results_api_v1_lab_orders__order_id__results_post`
- Idempotency-Key: supported
- Request body: `ImportResultsIn`
- Response: `201 LabOrderDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/orders/{order_id}/specimens`

**Post Collect Specimen**

- Permission: `lab.order`
- operationId: `post_collect_specimen_api_v1_lab_orders__order_id__specimens_post`
- Request body: `CollectSpecimenIn`
- Response: `201 LabSpecimenOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/results/{result_id}/amend`

**Post Amend Result** - Supersede a released result with a NEW audited version (four-eyes:

- Permission: `lab.import`
- operationId: `post_amend_result_api_v1_lab_results__result_id__amend_post`
- Request body: `AmendResultIn`
- Response: `201 LabResultOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `result_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/results/{result_id}/release`

**Post Release Result**

- Permission: `lab.release`
- operationId: `post_release_result_api_v1_lab_results__result_id__release_post`
- Request body: -
- Response: `200 LabResultOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `result_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/results/{result_id}/verify`

**Post Verify Result**

- Permission: `lab.verify`
- operationId: `post_verify_result_api_v1_lab_results__result_id__verify_post`
- Request body: -
- Response: `200 LabResultOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `result_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/specimens/{specimen_id}/reject`

**Post Reject Specimen**

- Permission: `lab.order`
- operationId: `post_reject_specimen_api_v1_lab_specimens__specimen_id__reject_post`
- Request body: `RejectSpecimenIn`
- Response: `200 LabSpecimenOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `specimen_id` | path | string(uuid) | yes |

#### `GET /api/v1/lab/tests`

**List Lab Tests**

- Permission: `lab.read`
- operationId: `list_lab_tests_api_v1_lab_tests_get`
- Request body: -
- Response: `200 list[LabTestOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `q` | query | string \| null | no |

### lab-commercial

#### `GET /api/v1/lab/critical`

**List Critical**

- Permission: `lab.read`
- operationId: `list_critical_api_v1_lab_critical_get`
- Request body: -
- Response: `200 list[CriticalRow]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `state` | query | string | no |

#### `POST /api/v1/lab/interface/messages`

**Import Message** - Accept one HL7 ORU^R01 or ASTM result message (plain text). The

- Permission: `lab.import`
- operationId: `import_message_api_v1_lab_interface_messages_post`
- Request body: `string (text/plain)`
- Response: `201 Hl7ImportOut`

#### `GET /api/v1/lab/orders/{order_id}/invoice`

**Get Order Invoice**

- Permission: `lab.read`
- operationId: `get_order_invoice_api_v1_lab_orders__order_id__invoice_get`
- Request body: -
- Response: `200 LabInvoiceOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/lab/orders/{order_id}/invoice`

**Bill Order** - Issue the lab invoice for an order from the organization's prices.

- Permission: `lab.bill`
- operationId: `bill_order_api_v1_lab_orders__order_id__invoice_post`
- Idempotency-Key: supported
- Request body: `LabInvoiceIn`
- Response: `201 LabInvoiceOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `GET /api/v1/lab/panels`

**List Panels**

- Permission: `lab.read`
- operationId: `list_panels_api_v1_lab_panels_get`
- Request body: -
- Response: `200 list[LabPanelOut]`

#### `POST /api/v1/lab/panels`

**Create Panel**

- Permission: `lab.price`
- operationId: `create_panel_api_v1_lab_panels_post`
- Request body: `LabPanelIn`
- Response: `201 LabPanelOut`

#### `PATCH /api/v1/lab/panels/{panel_id}`

**Update Panel**

- Permission: `lab.price`
- operationId: `update_panel_api_v1_lab_panels__panel_id__patch`
- Request body: `LabPanelPatch`
- Response: `200 LabPanelOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `panel_id` | path | string(uuid) | yes |

#### `GET /api/v1/lab/prices`

**List Prices**

- Permission: `lab.read`
- operationId: `list_prices_api_v1_lab_prices_get`
- Request body: -
- Response: `200 list[LabPriceRow]`

#### `PUT /api/v1/lab/prices/{test_id}`

**Set Price**

- Permission: `lab.price`
- operationId: `set_price_api_v1_lab_prices__test_id__put`
- Request body: `LabPriceIn`
- Response: `200 LabPriceRow`

| Parameter | In | Type | Required |
|---|---|---|---|
| `test_id` | path | string(uuid) | yes |

#### `GET /api/v1/lab/reference-ranges`

**List Ranges**

- Permission: `lab.read`
- operationId: `list_ranges_api_v1_lab_reference_ranges_get`
- Request body: -
- Response: `200 list[LabRangeOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `test_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/lab/reference-ranges`

**Create Range**

- Permission: `lab.price`
- operationId: `create_range_api_v1_lab_reference_ranges_post`
- Request body: `LabRangeIn`
- Response: `201 LabRangeOut`

#### `PATCH /api/v1/lab/reference-ranges/{range_id}`

**Update Range**

- Permission: `lab.price`
- operationId: `update_range_api_v1_lab_reference_ranges__range_id__patch`
- Request body: `LabRangePatch`
- Response: `200 LabRangeOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `range_id` | path | string(uuid) | yes |

#### `GET /api/v1/lab/reports/analytics`

**Analytics**

- Permission: `lab.reports`
- operationId: `analytics_api_v1_lab_reports_analytics_get`
- Request body: -
- Response: `200 LabAnalyticsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from` | query | string(date) | yes |
| `to` | query | string(date) | yes |

#### `POST /api/v1/lab/results/{result_id}/acknowledge`

**Acknowledge Critical**

- Permission: `lab.critical_ack`
- operationId: `acknowledge_critical_api_v1_lab_results__result_id__acknowledge_post`
- Request body: `CriticalAckIn`
- Response: `201 CriticalRow`

| Parameter | In | Type | Required |
|---|---|---|---|
| `result_id` | path | string(uuid) | yes |

### members

#### `GET /api/v1/members`

**List Members**

- Permission: `member.read`
- operationId: `list_members_api_v1_members_get`
- Request body: -
- Response: `200 list[MemberOut]`

#### `POST /api/v1/members`

**Create Member**

- Permission: `member.manage`
- operationId: `create_member_api_v1_members_post`
- Request body: `MemberCreateIn`
- Response: `201 MemberOut`

#### `GET /api/v1/members/invitations`

**List Invitations**

- Permission: `member.manage`
- operationId: `list_invitations_api_v1_members_invitations_get`
- Request body: -
- Response: `200 list[InvitationOut]`

#### `POST /api/v1/members/invitations`

**Create Invitation**

- Permission: `member.manage`
- operationId: `create_invitation_api_v1_members_invitations_post`
- Request body: `InvitationCreateIn`
- Response: `201 InvitationOut`

#### `POST /api/v1/members/invitations/{invitation_id}/revoke`

**Revoke Invitation**

- Permission: `member.manage`
- operationId: `revoke_invitation_api_v1_members_invitations__invitation_id__revoke_post`
- Request body: -
- Response: `200 InvitationOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invitation_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/members/{membership_id}`

**Update Member**

- Permission: `member.manage`
- operationId: `update_member_api_v1_members__membership_id__patch`
- Request body: `MemberUpdateIn`
- Response: `200 MemberOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `membership_id` | path | string(uuid) | yes |

#### `POST /api/v1/members/{membership_id}/sessions/revoke`

**Revoke Member Sessions**

- Permission: `member.manage`
- operationId: `revoke_member_sessions_api_v1_members__membership_id__sessions_revoke_post`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `membership_id` | path | string(uuid) | yes |

### nursing

#### `GET /api/v1/ipd/admissions/{admission_id}/care-plans`

**List Care Plans**

- Permission: -
- operationId: `list_care_plans_api_v1_ipd_admissions__admission_id__care_plans_get`
- Request body: -
- Response: `200 list[CarePlanOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/care-plans`

**Add Care Plan**

- Permission: -
- operationId: `add_care_plan_api_v1_ipd_admissions__admission_id__care_plans_post`
- Request body: `CarePlanIn`
- Response: `201 CarePlanOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/admissions/{admission_id}/io`

**Io Balance** - Intake/output per calendar day in the organization's time zone, newest first;

- Permission: -
- operationId: `io_balance_api_v1_ipd_admissions__admission_id__io_get`
- Request body: -
- Response: `200 list[IoDayOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/io`

**Add Io**

- Permission: -
- operationId: `add_io_api_v1_ipd_admissions__admission_id__io_post`
- Idempotency-Key: supported
- Request body: `IoIn`
- Response: `201 IoEntryOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `GET /api/v1/ipd/admissions/{admission_id}/mar`

**List Mar**

- Permission: -
- operationId: `list_mar_api_v1_ipd_admissions__admission_id__mar_get`
- Request body: -
- Response: `200 list[MarOrderOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/admissions/{admission_id}/mar`

**Prescribe**

- Permission: -
- operationId: `prescribe_api_v1_ipd_admissions__admission_id__mar_post`
- Request body: `MarOrderIn`
- Response: `201 MarOrderOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `admission_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/ipd/care-plans/{plan_id}`

**Update Care Plan**

- Permission: -
- operationId: `update_care_plan_api_v1_ipd_care_plans__plan_id__patch`
- Request body: `CarePlanPatch`
- Response: `200 CarePlanOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `plan_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/io/{entry_id}/void`

**Void Io**

- Permission: -
- operationId: `void_io_api_v1_ipd_io__entry_id__void_post`
- Request body: `IoVoidIn`
- Response: `200 IoEntryOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `entry_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/mar/{order_id}/administer`

**Administer**

- Permission: -
- operationId: `administer_api_v1_ipd_mar__order_id__administer_post`
- Idempotency-Key: supported
- Request body: `MarAdministerIn`
- Response: `201 MarOrderOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/ipd/mar/{order_id}/stop`

**Stop Order**

- Permission: -
- operationId: `stop_order_api_v1_ipd_mar__order_id__stop_post`
- Request body: `MarStopIn`
- Response: `200 MarOrderOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

### opd-queue

#### `GET /api/v1/opd/queue`

**Queue Board**

- Permission: `queue.read`
- operationId: `queue_board_api_v1_opd_queue_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `service_date` | query | string(date) \| null | no |
| `status_filter` | query | string \| null | no |

#### `POST /api/v1/opd/queue`

**Join Queue**

- Permission: `queue.manage`
- operationId: `join_queue_api_v1_opd_queue_post`
- Idempotency-Key: supported
- Request body: `QueueJoinIn`
- Response: `201 QueueEntryOut`

#### `GET /api/v1/opd/queue-display`

**Queue Display**

- Permission: -
- operationId: `queue_display_api_v1_opd_queue_display_get`
- Request body: -
- Response: `200 QueueDisplayOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) | yes |

#### `POST /api/v1/opd/queue/{entry_id}/call`

**Call Patient**

- Permission: `queue.manage`
- operationId: `call_patient_api_v1_opd_queue__entry_id__call_post`
- Request body: `QueueStatusIn`
- Response: `200 QueueEntryOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `entry_id` | path | string(uuid) | yes |

#### `POST /api/v1/opd/queue/{entry_id}/complete`

**Complete Consultation**

- Permission: `queue.manage`
- operationId: `complete_consultation_api_v1_opd_queue__entry_id__complete_post`
- Request body: -
- Response: `200 QueueEntryOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `entry_id` | path | string(uuid) | yes |

#### `POST /api/v1/opd/queue/{entry_id}/skip`

**Skip Patient**

- Permission: `queue.manage`
- operationId: `skip_patient_api_v1_opd_queue__entry_id__skip_post`
- Request body: -
- Response: `200 QueueEntryOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `entry_id` | path | string(uuid) | yes |

#### `POST /api/v1/opd/queue/{entry_id}/start`

**Start Consultation**

- Permission: `queue.manage`
- operationId: `start_consultation_api_v1_opd_queue__entry_id__start_post`
- Request body: `QueueStatusIn`
- Response: `200 QueueEntryOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `entry_id` | path | string(uuid) | yes |

### operation-theatre

#### `POST /api/v1/ot/bookings`

**Book**

- Permission: -
- operationId: `book_api_v1_ot_bookings_post`
- Request body: `OtBookingIn`
- Response: `201 OtBookingOut`

#### `GET /api/v1/ot/bookings/{booking_id}`

**Get Booking**

- Permission: -
- operationId: `get_booking_api_v1_ot_bookings__booking_id__get`
- Request body: -
- Response: `200 OtBookingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `booking_id` | path | string(uuid) | yes |

#### `POST /api/v1/ot/bookings/{booking_id}/cancel`

**Cancel Case**

- Permission: -
- operationId: `cancel_case_api_v1_ot_bookings__booking_id__cancel_post`
- Request body: `OtCancelIn`
- Response: `200 OtBookingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `booking_id` | path | string(uuid) | yes |

#### `POST /api/v1/ot/bookings/{booking_id}/checklist`

**Complete Checklist**

- Permission: -
- operationId: `complete_checklist_api_v1_ot_bookings__booking_id__checklist_post`
- Request body: `OtChecklistIn`
- Response: `200 OtBookingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `booking_id` | path | string(uuid) | yes |

#### `POST /api/v1/ot/bookings/{booking_id}/complete`

**Complete Case**

- Permission: -
- operationId: `complete_case_api_v1_ot_bookings__booking_id__complete_post`
- Request body: -
- Response: `200 OtBookingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `booking_id` | path | string(uuid) | yes |

#### `POST /api/v1/ot/bookings/{booking_id}/notes`

**Add Ot Note**

- Permission: -
- operationId: `add_ot_note_api_v1_ot_bookings__booking_id__notes_post`
- Request body: `OtNoteIn`
- Response: `201 OtBookingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `booking_id` | path | string(uuid) | yes |

#### `POST /api/v1/ot/bookings/{booking_id}/start`

**Start Case**

- Permission: -
- operationId: `start_case_api_v1_ot_bookings__booking_id__start_post`
- Request body: -
- Response: `200 OtBookingOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `booking_id` | path | string(uuid) | yes |

#### `GET /api/v1/ot/rooms`

**List Rooms**

- Permission: -
- operationId: `list_rooms_api_v1_ot_rooms_get`
- Request body: -
- Response: `200 list[OtRoomOut]`

#### `POST /api/v1/ot/rooms`

**Create Room**

- Permission: -
- operationId: `create_room_api_v1_ot_rooms_post`
- Request body: `OtRoomIn`
- Response: `201 OtRoomOut`

#### `GET /api/v1/ot/schedule`

**Schedule**

- Permission: -
- operationId: `schedule_api_v1_ot_schedule_get`
- Request body: -
- Response: `200 list[OtBookingOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `day` | query | string(date) \| null | no |
| `room_id` | query | string(uuid) \| null | no |

### organization

#### `GET /api/v1/organization`

**Get Organization**

- Permission: `org.read`
- operationId: `get_organization_api_v1_organization_get`
- Request body: -
- Response: `200 OrganizationProfileOut`

#### `PATCH /api/v1/organization`

**Update Organization**

- Permission: `org.manage`
- operationId: `update_organization_api_v1_organization_patch`
- Request body: `OrganizationProfileIn`
- Response: `200 OrganizationProfileOut`

#### `POST /api/v1/organization/export`

**Export Organization** - Every tenant table as JSON in one zip (data portability / offboarding).

- Permission: `org.offboard`
- operationId: `export_organization_api_v1_organization_export_post`
- Request body: -
- Response: `200 (no body)`

#### `POST /api/v1/organization/offboarding`

**Request Offboarding** - Record the owner's closure request. Nothing is deleted here: the vendor

- Permission: `org.offboard`
- operationId: `request_offboarding_api_v1_organization_offboarding_post`
- Request body: `OffboardingIn`
- Response: `200 OrganizationProfileOut`

#### `DELETE /api/v1/organization/offboarding`

**Cancel Offboarding**

- Permission: `org.offboard`
- operationId: `cancel_offboarding_api_v1_organization_offboarding_delete`
- Request body: -
- Response: `200 OrganizationProfileOut`

#### `GET /api/v1/organization/onboarding`

**Onboarding**

- Permission: `org.read`
- operationId: `onboarding_api_v1_organization_onboarding_get`
- Request body: -
- Response: `200 OnboardingOut`

### patient-portal

#### `GET /api/v1/portal/{slug}`

**Portal Info**

- Permission: public
- operationId: `portal_info_api_v1_portal__slug__get`
- Request body: -
- Response: `200 PortalOrgOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |

#### `GET /api/v1/portal/{slug}/appointments`

**My Appointments**

- Permission: public
- operationId: `my_appointments_api_v1_portal__slug__appointments_get`
- Request body: -
- Response: `200 list[PortalAppointmentOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `POST /api/v1/portal/{slug}/appointments`

**Book**

- Permission: public
- operationId: `book_api_v1_portal__slug__appointments_post`
- Request body: `PortalBookIn`
- Response: `201 PortalAppointmentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `POST /api/v1/portal/{slug}/appointments/{appointment_id}/cancel`

**Cancel**

- Permission: public
- operationId: `cancel_api_v1_portal__slug__appointments__appointment_id__cancel_post`
- Request body: -
- Response: `200 PortalAppointmentOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `appointment_id` | path | string(uuid) | yes |
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `POST /api/v1/portal/{slug}/logout`

**Logout**

- Permission: public
- operationId: `logout_api_v1_portal__slug__logout_post`
- Request body: -
- Response: `204 (no body)`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `GET /api/v1/portal/{slug}/me`

**Me**

- Permission: public
- operationId: `me_api_v1_portal__slug__me_get`
- Request body: -
- Response: `200 PortalMeOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `POST /api/v1/portal/{slug}/otp`

**Request Code**

- Permission: public
- operationId: `request_code_api_v1_portal__slug__otp_post`
- Request body: `PortalPhoneIn`
- Response: `200 PortalOtpOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |

#### `GET /api/v1/portal/{slug}/patients/{patient_id}/documents`

**Documents**

- Permission: public
- operationId: `documents_api_v1_portal__slug__patients__patient_id__documents_get`
- Request body: -
- Response: `200 list[PortalDocOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `GET /api/v1/portal/{slug}/patients/{patient_id}/invoices`

**Invoices**

- Permission: public
- operationId: `invoices_api_v1_portal__slug__patients__patient_id__invoices_get`
- Request body: -
- Response: `200 list[PortalInvoiceOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `GET /api/v1/portal/{slug}/patients/{patient_id}/lab-results`

**Lab Results**

- Permission: public
- operationId: `lab_results_api_v1_portal__slug__patients__patient_id__lab_results_get`
- Request body: -
- Response: `200 list[PortalLabOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `GET /api/v1/portal/{slug}/patients/{patient_id}/prescriptions`

**Prescriptions**

- Permission: public
- operationId: `prescriptions_api_v1_portal__slug__patients__patient_id__prescriptions_get`
- Request body: -
- Response: `200 list[PortalRxOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |
| `slug` | path | string | yes |
| `authorization` | header | string \| null | no |

#### `GET /api/v1/portal/{slug}/slots`

**Slots**

- Permission: public
- operationId: `slots_api_v1_portal__slug__slots_get`
- Request body: -
- Response: `200 list[PortalSlotOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |
| `branch_id` | query | string(uuid) | yes |
| `date` | query | string(date) | yes |
| `authorization` | header | string \| null | no |

#### `POST /api/v1/portal/{slug}/verify`

**Verify Code**

- Permission: public
- operationId: `verify_code_api_v1_portal__slug__verify_post`
- Request body: `PortalVerifyIn`
- Response: `200 PortalTokenOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `slug` | path | string | yes |

### patients

#### `GET /api/v1/patients`

**Search Patients**

- Permission: `patient.read`
- operationId: `search_patients_api_v1_patients_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `q` | query | string \| null | no |

#### `POST /api/v1/patients`

**Register Patient**

- Permission: `patient.write`
- operationId: `register_patient_api_v1_patients_post`
- Idempotency-Key: supported
- Request body: `PatientIn`
- Response: `201 PatientOut`

#### `GET /api/v1/patients/{patient_id}`

**Get Patient**

- Permission: `patient.read`
- operationId: `get_patient_api_v1_patients__patient_id__get`
- Request body: -
- Response: `200 PatientOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/patients/{patient_id}`

**Update Patient**

- Permission: `patient.write`
- operationId: `update_patient_api_v1_patients__patient_id__patch`
- Request body: `PatientUpdateIn`
- Response: `200 PatientOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |
| `If-Match` | header | string \| null | no |
| `X-Base-Version` | header | string \| null | no |

#### `POST /api/v1/patients/{patient_id}/merge`

**Merge Patient** - Supervised duplicate resolution: source record is retired into target.

- Permission: `patient.merge`
- operationId: `merge_patient_api_v1_patients__patient_id__merge_post`
- Request body: `PatientMergeIn`
- Response: `200 PatientOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `patient_id` | path | string(uuid) | yes |

### pharmacy

#### `GET /api/v1/pharmacy/dispenses`

**List Dispenses**

- Permission: `pharmacy.read`
- operationId: `list_dispenses_api_v1_pharmacy_dispenses_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/pharmacy/dispenses`

**Post Dispense**

- Permission: `pharmacy.dispense`
- operationId: `post_dispense_api_v1_pharmacy_dispenses_post`
- Idempotency-Key: supported
- Request body: `DispenseIn`
- Response: `201 DispenseOut`

#### `GET /api/v1/pharmacy/stock/alerts`

**Stock Alerts**

- Permission: `pharmacy.read`
- operationId: `stock_alerts_api_v1_pharmacy_stock_alerts_get`
- Request body: -
- Response: `200 StockAlertOut`

#### `GET /api/v1/pharmacy/stock/batches`

**List Stock Batches**

- Permission: `pharmacy.read`
- operationId: `list_stock_batches_api_v1_pharmacy_stock_batches_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `drug_id` | query | string(uuid) \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `status` | query | string \| null | no |

#### `POST /api/v1/pharmacy/stock/batches`

**Post Receive Stock**

- Permission: `pharmacy.manage`
- operationId: `post_receive_stock_api_v1_pharmacy_stock_batches_post`
- Idempotency-Key: supported
- Request body: `ReceiveStockIn`
- Response: `201 StockBatchOut`

#### `POST /api/v1/pharmacy/stock/batches/{batch_id}/adjust`

**Post Adjust Stock**

- Permission: `pharmacy.manage`
- operationId: `post_adjust_stock_api_v1_pharmacy_stock_batches__batch_id__adjust_post`
- Request body: `AdjustStockIn`
- Response: `201 StockMovementOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `batch_id` | path | string(uuid) | yes |

#### `GET /api/v1/pharmacy/stock/movements`

**List Stock Movements**

- Permission: `pharmacy.read`
- operationId: `list_stock_movements_api_v1_pharmacy_stock_movements_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `batch_id` | query | string(uuid) \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |

### pharmacy-billing

#### `GET /api/v1/pharmacy/grns`

**List Grns**

- Permission: `pharmacy.read`
- operationId: `list_grns_api_v1_pharmacy_grns_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `supplier_id` | query | string(uuid) \| null | no |

#### `POST /api/v1/pharmacy/grns`

**Create Grn** - Receive goods: each line creates a batch (MRP, selling price) and a

- Permission: `pharmacy.purchase`
- operationId: `create_grn_api_v1_pharmacy_grns_post`
- Idempotency-Key: supported
- Request body: `GRNIn`
- Response: `201 GRNOut`

#### `GET /api/v1/pharmacy/grns/{grn_id}`

**Get Grn**

- Permission: `pharmacy.read`
- operationId: `get_grn_api_v1_pharmacy_grns__grn_id__get`
- Request body: -
- Response: `200 GRNOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `grn_id` | path | string(uuid) | yes |

#### `GET /api/v1/pharmacy/lookup`

**Lookup** - Barcode scan or batch number → the product and its sellable batches.

- Permission: `pharmacy.read`
- operationId: `lookup_api_v1_pharmacy_lookup_get`
- Request body: -
- Response: `200 LookupOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `code` | query | string | yes |

#### `GET /api/v1/pharmacy/products`

**List Products**

- Permission: `pharmacy.read`
- operationId: `list_products_api_v1_pharmacy_products_get`
- Request body: -
- Response: `200 list[ProductOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `configured_only` | query | boolean | no |
| `limit` | query | integer | no |
| `q` | query | string | no |

#### `PUT /api/v1/pharmacy/products/{drug_id}`

**Put Product**

- Permission: `pharmacy.settings`
- operationId: `put_product_api_v1_pharmacy_products__drug_id__put`
- Request body: `ProductIn`
- Response: `200 ProductOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `drug_id` | path | string(uuid) | yes |

#### `GET /api/v1/pharmacy/purchase-orders`

**List Pos**

- Permission: `pharmacy.read`
- operationId: `list_pos_api_v1_pharmacy_purchase_orders_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `po_status` | query | string \| null | no |

#### `POST /api/v1/pharmacy/purchase-orders`

**Create Po**

- Permission: `pharmacy.purchase`
- operationId: `create_po_api_v1_pharmacy_purchase_orders_post`
- Request body: `POIn`
- Response: `201 POOut`

#### `GET /api/v1/pharmacy/purchase-orders/{po_id}`

**Get Po**

- Permission: `pharmacy.read`
- operationId: `get_po_api_v1_pharmacy_purchase_orders__po_id__get`
- Request body: -
- Response: `200 POOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `po_id` | path | string(uuid) | yes |

#### `POST /api/v1/pharmacy/purchase-orders/{po_id}/cancel`

**Cancel Po**

- Permission: `pharmacy.purchase`
- operationId: `cancel_po_api_v1_pharmacy_purchase_orders__po_id__cancel_post`
- Request body: -
- Response: `200 POOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `po_id` | path | string(uuid) | yes |

#### `POST /api/v1/pharmacy/purchase-orders/{po_id}/order`

**Mark Po Ordered**

- Permission: `pharmacy.purchase`
- operationId: `mark_po_ordered_api_v1_pharmacy_purchase_orders__po_id__order_post`
- Request body: -
- Response: `200 POOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `po_id` | path | string(uuid) | yes |

#### `GET /api/v1/pharmacy/reports/hsn`

**Report Hsn** - HSN-wise outward supply summary (sales less returns), for GST returns.

- Permission: `pharmacy.reports`
- operationId: `report_hsn_api_v1_pharmacy_reports_hsn_get`
- Request body: -
- Response: `200 list[object]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from_date` | query | string(date) \| null | no |
| `to_date` | query | string(date) \| null | no |

#### `GET /api/v1/pharmacy/reports/profit`

**Report Profit** - Per drug: units, revenue excluding GST, cost of goods (batch cost) and margin,

- Permission: `pharmacy.reports`
- operationId: `report_profit_api_v1_pharmacy_reports_profit_get`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from_date` | query | string(date) \| null | no |
| `to_date` | query | string(date) \| null | no |

#### `GET /api/v1/pharmacy/reports/purchases`

**Report Purchases**

- Permission: `pharmacy.reports`
- operationId: `report_purchases_api_v1_pharmacy_reports_purchases_get`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from_date` | query | string(date) \| null | no |
| `to_date` | query | string(date) \| null | no |

#### `GET /api/v1/pharmacy/reports/sales`

**Report Sales** - Day-wise sales, payment methods, returns and GST by rate (net of credit notes).

- Permission: `pharmacy.reports`
- operationId: `report_sales_api_v1_pharmacy_reports_sales_get`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `from_date` | query | string(date) \| null | no |
| `to_date` | query | string(date) \| null | no |

#### `GET /api/v1/pharmacy/reports/schedule-register`

**Report Schedule Register** - DRAFT register of scheduled-drug sales (date, patient, prescriber, drug,

- Permission: `pharmacy.reports`
- operationId: `report_schedule_register_api_v1_pharmacy_reports_schedule_register_get`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from_date` | query | string(date) \| null | no |
| `schedule` | query | string | no |
| `to_date` | query | string(date) \| null | no |

#### `GET /api/v1/pharmacy/reports/stock-alerts`

**Report Stock Alerts** - Batches expiring within ``days`` and products at or below their reorder level.

- Permission: `pharmacy.read`
- operationId: `report_stock_alerts_api_v1_pharmacy_reports_stock_alerts_get`
- Request body: -
- Response: `200 object`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `days` | query | integer | no |

#### `GET /api/v1/pharmacy/sales`

**List Sales**

- Permission: `pharmacy.read`
- operationId: `list_sales_api_v1_pharmacy_sales_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | query | string(uuid) \| null | no |
| `from_date` | query | string(date) \| null | no |
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `to_date` | query | string(date) \| null | no |

#### `POST /api/v1/pharmacy/sales`

**Create Sale**

- Permission: `pharmacy.sell`
- operationId: `create_sale_api_v1_pharmacy_sales_post`
- Idempotency-Key: supported
- Request body: `SaleIn`
- Response: `201 SaleOut`

#### `GET /api/v1/pharmacy/sales/{invoice_id}`

**Get Sale**

- Permission: `pharmacy.read`
- operationId: `get_sale_api_v1_pharmacy_sales__invoice_id__get`
- Request body: -
- Response: `200 SaleOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `POST /api/v1/pharmacy/sales/{invoice_id}/cancel`

**Cancel Sale** - Cancel = credit every unit not yet returned, restock it, refund in full.

- Permission: `pharmacy.sell`
- operationId: `cancel_sale_api_v1_pharmacy_sales__invoice_id__cancel_post`
- Idempotency-Key: supported
- Request body: `CancelIn`
- Response: `200 SaleOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `POST /api/v1/pharmacy/sales/{invoice_id}/returns`

**Return Items**

- Permission: `pharmacy.sell`
- operationId: `return_items_api_v1_pharmacy_sales__invoice_id__returns_post`
- Idempotency-Key: supported
- Request body: `ReturnIn`
- Response: `201 SaleOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `GET /api/v1/pharmacy/settings`

**Get Pharmacy Settings**

- Permission: `pharmacy.read`
- operationId: `get_pharmacy_settings_api_v1_pharmacy_settings_get`
- Request body: -
- Response: `200 PharmacySettingsOut`

#### `PUT /api/v1/pharmacy/settings`

**Put Pharmacy Settings**

- Permission: `pharmacy.settings`
- operationId: `put_pharmacy_settings_api_v1_pharmacy_settings_put`
- Request body: `PharmacySettingsIn`
- Response: `200 PharmacySettingsOut`

#### `GET /api/v1/pharmacy/suppliers`

**List Suppliers**

- Permission: `pharmacy.read`
- operationId: `list_suppliers_api_v1_pharmacy_suppliers_get`
- Request body: -
- Response: `200 list[SupplierOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `include_inactive` | query | boolean | no |

#### `POST /api/v1/pharmacy/suppliers`

**Create Supplier**

- Permission: `pharmacy.purchase`
- operationId: `create_supplier_api_v1_pharmacy_suppliers_post`
- Request body: `SupplierIn`
- Response: `201 SupplierOut`

#### `PATCH /api/v1/pharmacy/suppliers/{supplier_id}`

**Update Supplier**

- Permission: `pharmacy.purchase`
- operationId: `update_supplier_api_v1_pharmacy_suppliers__supplier_id__patch`
- Request body: `SupplierUpdateIn`
- Response: `200 SupplierOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `supplier_id` | path | string(uuid) | yes |

### platform

#### `GET /api/v1/platform/billing/credit-packs`

**Platform Packs**

- Permission: -
- operationId: `platform_packs_api_v1_platform_billing_credit_packs_get`
- Request body: -
- Response: `200 list[CatalogPack]`

#### `PUT /api/v1/platform/billing/credit-packs/{code}`

**Platform Put Pack**

- Permission: -
- operationId: `platform_put_pack_api_v1_platform_billing_credit_packs__code__put`
- Request body: `CreditPackIn`
- Response: `200 CatalogPack`

| Parameter | In | Type | Required |
|---|---|---|---|
| `code` | path | string | yes |

#### `POST /api/v1/platform/billing/lifecycle`

**Platform Lifecycle**

- Permission: -
- operationId: `platform_lifecycle_api_v1_platform_billing_lifecycle_post`
- Request body: -
- Response: `200 LifecycleOut`

#### `GET /api/v1/platform/billing/orders`

**Platform Orders**

- Permission: -
- operationId: `platform_orders_api_v1_platform_billing_orders_get`
- Request body: -
- Response: `200 list[OrderOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `organization_id` | query | string(uuid) \| null | no |
| `status` | query | string \| null | no |

#### `GET /api/v1/platform/billing/reconciliation`

**Platform Reconciliation**

- Permission: -
- operationId: `platform_reconciliation_api_v1_platform_billing_reconciliation_get`
- Request body: -
- Response: `200 ReconciliationOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `check_provider` | query | boolean | no |

#### `GET /api/v1/platform/billing/refunds`

**Platform Refunds**

- Permission: -
- operationId: `platform_refunds_api_v1_platform_billing_refunds_get`
- Request body: -
- Response: `200 list[app__schemas_billing__RefundOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `status` | query | string \| null | no |

#### `POST /api/v1/platform/billing/refunds/{refund_id}/decide`

**Platform Decide Refund**

- Permission: -
- operationId: `platform_decide_refund_api_v1_platform_billing_refunds__refund_id__decide_post`
- Request body: `RefundDecisionIn`
- Response: `200 app__schemas_billing__RefundOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `refund_id` | path | string(uuid) | yes |

#### `POST /api/v1/platform/billing/refunds/{refund_id}/resume`

**Platform Resume Refund** - Re-check an approved refund whose provider outcome is not yet known

- Permission: -
- operationId: `platform_resume_refund_api_v1_platform_billing_refunds__refund_id__resume_post`
- Request body: -
- Response: `200 app__schemas_billing__RefundOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `refund_id` | path | string(uuid) | yes |

#### `GET /api/v1/platform/catalog`

**Catalog**

- Permission: public
- operationId: `catalog_api_v1_platform_catalog_get`
- Request body: -
- Response: `200 CatalogOut`

#### `GET /api/v1/platform/overview`

**Overview**

- Permission: public
- operationId: `overview_api_v1_platform_overview_get`
- Request body: -
- Response: `200 PlatformOverviewOut`

#### `GET /api/v1/platform/plans`

**List Plans**

- Permission: public
- operationId: `list_plans_api_v1_platform_plans_get`
- Request body: -
- Response: `200 list[PlanOut]`

#### `PATCH /api/v1/platform/plans/{code}`

**Update Plan**

- Permission: public
- operationId: `update_plan_api_v1_platform_plans__code__patch`
- Request body: `PlanUpdateIn`
- Response: `200 PlanOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `code` | path | string | yes |

#### `PUT /api/v1/platform/plans/{code}/features`

**Set Plan Features**

- Permission: public
- operationId: `set_plan_features_api_v1_platform_plans__code__features_put`
- Request body: `PlanFeaturesIn`
- Response: `200 PlanOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `code` | path | string | yes |

#### `PUT /api/v1/platform/plans/{code}/limits`

**Set Plan Limits**

- Permission: public
- operationId: `set_plan_limits_api_v1_platform_plans__code__limits_put`
- Request body: `PlanLimitsIn`
- Response: `200 PlanOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `code` | path | string | yes |

#### `GET /api/v1/platform/support/tickets`

**Support Queue**

- Permission: public
- operationId: `support_queue_api_v1_platform_support_tickets_get`
- Request body: -
- Response: `200 list[SupportTicketOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `status` | query | string \| null | no |

#### `GET /api/v1/platform/support/tickets/{ticket_id}`

**Support Ticket**

- Permission: public
- operationId: `support_ticket_api_v1_platform_support_tickets__ticket_id__get`
- Request body: -
- Response: `200 SupportTicketDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `ticket_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/platform/support/tickets/{ticket_id}`

**Support Update**

- Permission: public
- operationId: `support_update_api_v1_platform_support_tickets__ticket_id__patch`
- Request body: `PlatformTicketUpdateIn`
- Response: `200 SupportTicketOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `ticket_id` | path | string(uuid) | yes |

#### `POST /api/v1/platform/support/tickets/{ticket_id}/messages`

**Support Reply**

- Permission: public
- operationId: `support_reply_api_v1_platform_support_tickets__ticket_id__messages_post`
- Request body: `PlatformSupportMessageIn`
- Response: `200 SupportTicketDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `ticket_id` | path | string(uuid) | yes |

#### `GET /api/v1/platform/tenants`

**List Tenants**

- Permission: public
- operationId: `list_tenants_api_v1_platform_tenants_get`
- Request body: -
- Response: `200 list[PlatformTenantOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `q` | query | string \| null | no |
| `status` | query | string \| null | no |

#### `GET /api/v1/platform/tenants/{org_id}`

**Tenant Detail**

- Permission: public
- operationId: `tenant_detail_api_v1_platform_tenants__org_id__get`
- Request body: -
- Response: `200 PlatformTenantDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `org_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/platform/tenants/{org_id}`

**Update Tenant**

- Permission: public
- operationId: `update_tenant_api_v1_platform_tenants__org_id__patch`
- Request body: `PlatformTenantUpdateIn`
- Response: `200 PlatformTenantOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `org_id` | path | string(uuid) | yes |

#### `PUT /api/v1/platform/tenants/{org_id}/subscription`

**Set Subscription**

- Permission: public
- operationId: `set_subscription_api_v1_platform_tenants__org_id__subscription_put`
- Request body: `PlatformSubscriptionIn`
- Response: `200 PlatformTenantDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `org_id` | path | string(uuid) | yes |

### prescriptions

#### `GET /api/v1/prescriptions`

**List Prescriptions**

- Permission: `prescription.read`
- operationId: `list_prescriptions_api_v1_prescriptions_get`
- Request body: -
- Response: `200 PageOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `offset` | query | integer | no |
| `patient_id` | query | string(uuid) \| null | no |
| `rx_status` | query | string \| null | no |

#### `POST /api/v1/prescriptions`

**Create Draft**

- Permission: `prescription.sign`
- operationId: `create_draft_api_v1_prescriptions_post`
- Idempotency-Key: supported
- Request body: `PrescriptionIn`
- Response: `201 PrescriptionDetailOut`

#### `GET /api/v1/prescriptions/drugs`

**List Drugs**

- Permission: `prescription.read`
- operationId: `list_drugs_api_v1_prescriptions_drugs_get`
- Request body: -
- Response: `200 list[DrugOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |
| `q` | query | string \| null | no |

#### `GET /api/v1/prescriptions/{rx_id}`

**Get Prescription**

- Permission: `prescription.read`
- operationId: `get_prescription_api_v1_prescriptions__rx_id__get`
- Request body: -
- Response: `200 PrescriptionDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `rx_id` | path | string(uuid) | yes |

#### `POST /api/v1/prescriptions/{rx_id}/amend`

**Amend Prescription** - Create version N+1. The old row is flipped to 'superseded' — the only

- Permission: `prescription.sign`
- operationId: `amend_prescription_api_v1_prescriptions__rx_id__amend_post`
- Request body: `AmendRxIn`
- Response: `201 PrescriptionDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `rx_id` | path | string(uuid) | yes |

#### `POST /api/v1/prescriptions/{rx_id}/sign`

**Sign Prescription**

- Permission: `prescription.sign`
- operationId: `sign_prescription_api_v1_prescriptions__rx_id__sign_post`
- Request body: `SignRxIn`
- Response: `200 PrescriptionDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `rx_id` | path | string(uuid) | yes |

#### `POST /api/v1/prescriptions/{rx_id}/warnings`

**Check Warnings** - Pre-flight safety check (allergy + duplicate) without signing.

- Permission: `prescription.sign`
- operationId: `check_warnings_api_v1_prescriptions__rx_id__warnings_post`
- Request body: -
- Response: `200 RxWarningsOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `rx_id` | path | string(uuid) | yes |

### printers

#### `GET /api/v1/setup/printers`

**List Profiles**

- Permission: `setup.read`
- operationId: `list_profiles_api_v1_setup_printers_get`
- Request body: -
- Response: `200 list[PrinterProfileOut]`

#### `POST /api/v1/setup/printers`

**Create Profile**

- Permission: `setup.manage`
- operationId: `create_profile_api_v1_setup_printers_post`
- Request body: `PrinterProfileIn`
- Response: `201 PrinterProfileOut`

#### `GET /api/v1/setup/printers/defaults`

**Defaults**

- Permission: `setup.read`
- operationId: `defaults_api_v1_setup_printers_defaults_get`
- Request body: -
- Response: `200 PrinterDefaultsOut`

#### `GET /api/v1/setup/printers/{profile_id}`

**Get Profile**

- Permission: `setup.read`
- operationId: `get_profile_api_v1_setup_printers__profile_id__get`
- Request body: -
- Response: `200 PrinterProfileOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `profile_id` | path | string(uuid) | yes |

#### `PATCH /api/v1/setup/printers/{profile_id}`

**Update Profile**

- Permission: `setup.manage`
- operationId: `update_profile_api_v1_setup_printers__profile_id__patch`
- Request body: `PrinterProfileUpdateIn`
- Response: `200 PrinterProfileOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `profile_id` | path | string(uuid) | yes |

#### `DELETE /api/v1/setup/printers/{profile_id}`

**Delete Profile**

- Permission: `setup.manage`
- operationId: `delete_profile_api_v1_setup_printers__profile_id__delete`
- Request body: -
- Response: `204 (no body)`

| Parameter | In | Type | Required |
|---|---|---|---|
| `profile_id` | path | string(uuid) | yes |

### reports

#### `GET /api/v1/reports/doctor-performance`

**Doctor Performance**

- Permission: -
- operationId: `doctor_performance_api_v1_reports_doctor_performance_get`
- Request body: -
- Response: `200 DoctorPerfOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from` | query | string(date) \| null | no |
| `to` | query | string(date) \| null | no |

#### `GET /api/v1/reports/profit`

**Profit**

- Permission: -
- operationId: `profit_api_v1_reports_profit_get`
- Request body: -
- Response: `200 ProfitOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from` | query | string(date) \| null | no |
| `to` | query | string(date) \| null | no |

#### `GET /api/v1/reports/summary`

**Report Summary**

- Permission: `report.read`
- operationId: `report_summary_api_v1_reports_summary_get`
- Request body: -
- Response: `200 ReportSummaryOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `from` | query | string(date) \| null | no |
| `to` | query | string(date) \| null | no |

### saas-billing

#### `GET /api/v1/saas/catalog`

**Catalog**

- Permission: -
- operationId: `catalog_api_v1_saas_catalog_get`
- Request body: -
- Response: `200 BillingCatalog`

#### `GET /api/v1/saas/credits`

**Ai Credits**

- Permission: -
- operationId: `ai_credits_api_v1_saas_credits_get`
- Request body: -
- Response: `200 CreditsOut`

#### `GET /api/v1/saas/invoices`

**List Invoices**

- Permission: -
- operationId: `list_invoices_api_v1_saas_invoices_get`
- Request body: -
- Response: `200 list[app__schemas_billing__InvoiceOut]`

#### `GET /api/v1/saas/invoices/{invoice_id}`

**Get Invoice**

- Permission: -
- operationId: `get_invoice_api_v1_saas_invoices__invoice_id__get`
- Request body: -
- Response: `200 app__schemas_billing__InvoiceOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `invoice_id` | path | string(uuid) | yes |

#### `GET /api/v1/saas/orders`

**List Orders**

- Permission: -
- operationId: `list_orders_api_v1_saas_orders_get`
- Request body: -
- Response: `200 list[OrderOut]`

| Parameter | In | Type | Required |
|---|---|---|---|
| `limit` | query | integer | no |

#### `POST /api/v1/saas/orders`

**Create Order**

- Permission: -
- operationId: `create_order_api_v1_saas_orders_post`
- Idempotency-Key: supported
- Request body: `OrderIn`
- Response: `201 OrderCreated`

#### `POST /api/v1/saas/orders/{order_id}/retry`

**Retry Order** - Failed-payment recovery: a fresh order for the same item at today's price.

- Permission: -
- operationId: `retry_order_api_v1_saas_orders__order_id__retry_post`
- Idempotency-Key: supported
- Request body: -
- Response: `201 OrderCreated`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/saas/orders/{order_id}/simulate`

**Simulate Payment** - Development demo only: plays the hosted checkout AND the provider's

- Permission: -
- operationId: `simulate_payment_api_v1_saas_orders__order_id__simulate_post`
- Request body: `SimulateIn`
- Response: `200 PaymentResult`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `POST /api/v1/saas/orders/{order_id}/verify`

**Verify Payment** - Browser callback after the hosted checkout. The signature is checked

- Permission: -
- operationId: `verify_payment_api_v1_saas_orders__order_id__verify_post`
- Request body: `VerifyIn`
- Response: `200 PaymentResult`

| Parameter | In | Type | Required |
|---|---|---|---|
| `order_id` | path | string(uuid) | yes |

#### `GET /api/v1/saas/payments`

**List Payments**

- Permission: -
- operationId: `list_payments_api_v1_saas_payments_get`
- Request body: -
- Response: `200 list[app__schemas_billing__PaymentOut]`

#### `GET /api/v1/saas/refunds`

**List Refunds**

- Permission: -
- operationId: `list_refunds_api_v1_saas_refunds_get`
- Request body: -
- Response: `200 list[app__schemas_billing__RefundOut]`

#### `POST /api/v1/saas/refunds`

**Request Refund**

- Permission: -
- operationId: `request_refund_api_v1_saas_refunds_post`
- Request body: `app__schemas_billing__RefundIn`
- Response: `201 app__schemas_billing__RefundOut`

#### `POST /api/v1/saas/webhooks/razorpay`

**Razorpay Webhook**

- Permission: -
- operationId: `razorpay_webhook_api_v1_saas_webhooks_razorpay_post`
- Request body: -
- Response: `200 (no body)`

### setup

#### `GET /api/v1/setup/branches/{branch_id}/working-hours`

**Get Working Hours**

- Permission: `setup.read`
- operationId: `get_working_hours_api_v1_setup_branches__branch_id__working_hours_get`
- Request body: -
- Response: `200 WorkingHoursOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | path | string(uuid) | yes |

#### `PUT /api/v1/setup/branches/{branch_id}/working-hours`

**Put Working Hours** - Replace the branch's whole week (validated: ranges, breaks, overlaps).

- Permission: `setup.manage`
- operationId: `put_working_hours_api_v1_setup_branches__branch_id__working_hours_put`
- Request body: `WorkingHoursIn`
- Response: `200 WorkingHoursOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `branch_id` | path | string(uuid) | yes |

#### `GET /api/v1/setup/fees`

**List Fees**

- Permission: `setup.read`
- operationId: `list_fees_api_v1_setup_fees_get`
- Request body: -
- Response: `200 FeesOut`

#### `PUT /api/v1/setup/fees/default`

**Put Default Fee**

- Permission: `setup.manage`
- operationId: `put_default_fee_api_v1_setup_fees_default_put`
- Request body: `FeeIn`
- Response: `200 FeeOut`

#### `GET /api/v1/setup/fees/effective`

**Effective Fee** - The fee to pre-fill on a consultation invoice: the doctor's own fee,

- Permission: `setup.read`
- operationId: `effective_fee_api_v1_setup_fees_effective_get`
- Request body: -
- Response: `200 EffectiveFeeOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `provider_user_id` | query | string(uuid) \| null | no |

#### `PUT /api/v1/setup/fees/providers/{user_id}`

**Put Provider Fee**

- Permission: `setup.manage`
- operationId: `put_provider_fee_api_v1_setup_fees_providers__user_id__put`
- Request body: `FeeIn`
- Response: `200 FeeOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `user_id` | path | string(uuid) | yes |

#### `DELETE /api/v1/setup/fees/providers/{user_id}`

**Delete Provider Fee**

- Permission: `setup.manage`
- operationId: `delete_provider_fee_api_v1_setup_fees_providers__user_id__delete`
- Request body: -
- Response: `204 (no body)`

| Parameter | In | Type | Required |
|---|---|---|---|
| `user_id` | path | string(uuid) | yes |

#### `GET /api/v1/setup/settings`

**Get Settings Doc**

- Permission: `setup.read`
- operationId: `get_settings_doc_api_v1_setup_settings_get`
- Request body: -
- Response: `200 OrgSettingsOut`

#### `PATCH /api/v1/setup/settings`

**Patch Settings Doc**

- Permission: `setup.manage`
- operationId: `patch_settings_doc_api_v1_setup_settings_patch`
- Request body: `OrgSettingsPatch`
- Response: `200 OrgSettingsOut`

#### `GET /api/v1/setup/wizard`

**Get Wizard**

- Permission: `setup.read`
- operationId: `get_wizard_api_v1_setup_wizard_get`
- Request body: -
- Response: `200 WizardOut`

#### `PATCH /api/v1/setup/wizard`

**Patch Wizard**

- Permission: `setup.manage`
- operationId: `patch_wizard_api_v1_setup_wizard_patch`
- Request body: `WizardPatchIn`
- Response: `200 WizardOut`

#### `POST /api/v1/setup/wizard/steps/{step_key}`

**Mark Step**

- Permission: `setup.manage`
- operationId: `mark_step_api_v1_setup_wizard_steps__step_key__post`
- Request body: `WizardStepIn`
- Response: `200 WizardOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `step_key` | path | string (identity, branch, staff, language, working_hours, fees, prescription, billing, printer, schedule, edition) | yes |

### subscription

#### `GET /api/v1/plans`

**List Public Plans** - Public catalogue (no auth). A null price means "not configured yet".

- Permission: public
- operationId: `list_public_plans_api_v1_plans_get`
- Request body: -
- Response: `200 list[PlanOut]`

#### `GET /api/v1/subscription`

**Get Subscription**

- Permission: `subscription.read`
- operationId: `get_subscription_api_v1_subscription_get`
- Request body: -
- Response: `200 SubscriptionOut`

#### `POST /api/v1/subscription/change-request`

**Request Plan Change**

- Permission: `subscription.manage`
- operationId: `request_plan_change_api_v1_subscription_change_request_post`
- Request body: `ChangeRequestIn`
- Response: `201 SupportTicketOut`

### support

#### `GET /api/v1/support/tickets`

**List Tickets**

- Permission: `support.read`
- operationId: `list_tickets_api_v1_support_tickets_get`
- Request body: -
- Response: `200 list[SupportTicketOut]`

#### `POST /api/v1/support/tickets`

**Create Ticket**

- Permission: `support.write`
- operationId: `create_ticket_api_v1_support_tickets_post`
- Request body: `SupportTicketIn`
- Response: `201 SupportTicketOut`

#### `GET /api/v1/support/tickets/{ticket_id}`

**Get Ticket**

- Permission: `support.read`
- operationId: `get_ticket_api_v1_support_tickets__ticket_id__get`
- Request body: -
- Response: `200 SupportTicketDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `ticket_id` | path | string(uuid) | yes |

#### `POST /api/v1/support/tickets/{ticket_id}/close`

**Close**

- Permission: `support.write`
- operationId: `close_api_v1_support_tickets__ticket_id__close_post`
- Request body: -
- Response: `200 SupportTicketOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `ticket_id` | path | string(uuid) | yes |

#### `POST /api/v1/support/tickets/{ticket_id}/messages`

**Reply**

- Permission: `support.write`
- operationId: `reply_api_v1_support_tickets__ticket_id__messages_post`
- Request body: `SupportMessageIn`
- Response: `200 SupportTicketDetailOut`

| Parameter | In | Type | Required |
|---|---|---|---|
| `ticket_id` | path | string(uuid) | yes |

### system

#### `GET /api/v1/health`

**Health**

- Permission: public
- operationId: `health_api_v1_health_get`
- Request body: -
- Response: `200 HealthOut`

#### `GET /api/v1/health/ready`

**Ready**

- Permission: public
- operationId: `ready_api_v1_health_ready_get`
- Request body: -
- Response: `200 (no body)`

## Schemas

Field lists of the request/response schemas referenced above (`*` = required).

### AcceptIn

| Field | Type |
|---|---|
| `surface`* | string (web, android) |
| `note` | string |
| `confirm_patient`* | boolean |

### AddressCheckIn

| Field | Type |
|---|---|
| `ble_address`* | string |

### AddressCheckOut

| Field | Type |
|---|---|
| `match`* | boolean |
| `active`* | boolean |

### AdjustStockIn

| Field | Type |
|---|---|
| `quantity` | integer |
| `reason`* | string |
| `write_off` | boolean |

### AdmissionIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `ward_id`* | string(uuid) |
| `bed_id`* | string(uuid) |
| `reason`* | string |
| `attending_user_id` | string(uuid) \| null |

### AdmissionOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `ward_id`* | string(uuid) |
| `bed_id`* | string(uuid) |
| `reason`* | string |
| `attending_user_id`* | string(uuid) \| null |
| `status`* | string |
| `admitted_at`* | string(date-time) |
| `discharge_outcome`* | string \| null |
| `discharge_summary`* | string |
| `discharged_at`* | string(date-time) \| null |
| `patient_uhid` | string |
| `patient_full_name` | string |

### AgentRunIn

| Field | Type |
|---|---|
| `agent`* | string (appointment_followups, inventory_monitor, billing_reconciliation, ops_daily_report) |
| `branch_id` | string(uuid) \| null |
| `older_than_days` | integer |

### AgentRunOut

| Field | Type |
|---|---|
| `agent`* | string |
| `created`* | list[ProposalOut] |
| `skipped_duplicates`* | integer |
| `inference` | string |
| `note`* | string |

### AiRequestOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `feature`* | string |
| `task`* | string |
| `provider`* | string |
| `model`* | string |
| `inference`* | string |
| `data_class`* | string |
| `status`* | string |
| `credits`* | integer |
| `latency_ms`* | integer \| null |
| `created_at`* | string(date-time) |

### AiSettingsIn

| Field | Type |
|---|---|
| `enabled_features`* | list[string] |

### AiSettingsOut

| Field | Type |
|---|---|
| `enabled_features`* | list[string] |
| `entitled_features`* | list[string] |
| `live_inference`* | boolean |
| `copilot_provider`* | string |
| `copilot_provider_region`* | string |

### AiUsageOut

| Field | Type |
|---|---|
| `period`* | string |
| `used_credits`* | integer |
| `limit_credits`* | integer \| null |
| `purchased_balance` | integer |

### AmbulanceIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `vehicle_number`* | string |
| `label` | string |
| `vehicle_type` | string |
| `driver_name` | string |
| `driver_phone` | string |

### AmbulanceOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `vehicle_number`* | string |
| `label`* | string |
| `vehicle_type`* | string |
| `status`* | string |
| `driver_name`* | string |
| `driver_phone`* | string |

### AmbulanceStatusIn

| Field | Type |
|---|---|
| `status`* | string |

### AmendResultIn

| Field | Type |
|---|---|
| `value_text` | string |
| `value_numeric` | number \| null |
| `flag` | string |
| `reason`* | string |

### AmendRxIn

| Field | Type |
|---|---|
| `reason`* | string |
| `diagnosis_text` | string |
| `advice` | string |
| `follow_up` | string |
| `items`* | list[RxItemIn] |
| `acknowledge_allergies` | boolean |

### ApplyPackageIn

| Field | Type |
|---|---|
| `package_id`* | string(uuid) |

### AppointmentIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `provider_user_id` | string(uuid) \| null |
| `starts_at`* | string(date-time) |
| `ends_at`* | string(date-time) |
| `reason` | string |
| `notes` | string |

### AppointmentOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `provider_user_id`* | string(uuid) \| null |
| `starts_at`* | string(date-time) |
| `ends_at`* | string(date-time) |
| `reason`* | string |
| `status`* | string |
| `notes`* | string |
| `created_at`* | string(date-time) |

### AppointmentUpdateIn

| Field | Type |
|---|---|
| `starts_at` | string(date-time) \| null |
| `ends_at` | string(date-time) \| null |
| `provider_user_id` | string(uuid) \| null |
| `reason` | string \| null |
| `notes` | string \| null |
| `status` | string \| null |

### AudioMetaIn

| Field | Type |
|---|---|
| `duration_s`* | number |
| `mime`* | string |

### AuthSessionOut

| Field | Type |
|---|---|
| `user`* | UserOut |
| `organization`* | OrganizationOut |
| `role`* | string |
| `permissions`* | list[string] |
| `tokens`* | TokenPair |

### BedIn

| Field | Type |
|---|---|
| `ward_id`* | string(uuid) |
| `label`* | string |

### BedOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `ward_id`* | string(uuid) |
| `label`* | string |
| `status`* | string |
| `admission_id` | string(uuid) \| null |
| `patient_id` | string(uuid) \| null |
| `admitted_at` | string(date-time) \| null |

### BedUpdateIn

| Field | Type |
|---|---|
| `status`* | string |

### BillLine

| Field | Type |
|---|---|
| `key`* | string |
| `category`* | string |
| `description`* | string |
| `quantity`* | number |
| `unit_rate`* | number |
| `gst_rate`* | number |
| `amount`* | number |
| `tax`* | number |
| `included_in_package` | boolean |
| `sac_code` | string |
| `charge_id` | string(uuid) \| null |

### BillOut

| Field | Type |
|---|---|
| `admission_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `patient_name`* | string |
| `patient_uhid`* | string |
| `admitted_at`* | string(date-time) |
| `discharged_at`* | string(date-time) \| null |
| `status`* | string |
| `configured`* | boolean |
| `bed_days`* | integer |
| `unpriced_wards`* | list[string] |
| `lines`* | list[BillLine] |
| `subtotal`* | number |
| `discount`* | number |
| `tax_total`* | number |
| `total`* | number |
| `deposits`* | number |
| `balance`* | number |
| `pending_discounts`* | number |
| `package`* | string \| null |
| `settled`* | boolean |
| `invoice_id`* | string(uuid) \| null |
| `invoice_number`* | string \| null |
| `amount_paid` | number |
| `credited_total` | number |
| `balance_due` | number |
| `deposits_list` | list[DepositOut] |
| `discounts` | list[DiscountOut] |

### BillingCatalog

| Field | Type |
|---|---|
| `provider`* | string |
| `mode`* | string |
| `gst_rate_bp`* | integer |
| `currency` | string |
| `plans`* | list[CatalogPlan] |
| `credit_packs`* | list[CatalogPack] |
| `notice`* | string |

### BillingSettings

| Field | Type |
|---|---|
| `invoice_prefix` | string |
| `show_gstin` | boolean |
| `default_payment_methods` | list[string] |
| `receipt_footer` | string |

### BranchIn

| Field | Type |
|---|---|
| `name`* | string |
| `code`* | string |
| `address` | string \| null |
| `phone` | string \| null |
| `gstin` | string \| null |

### BranchOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `name`* | string |
| `code`* | string |
| `status`* | string |
| `address` | string \| null |
| `phone` | string \| null |
| `gstin` | string \| null |
| `created_at`* | string(date-time) |

### BranchUpdateIn

| Field | Type |
|---|---|
| `name` | string \| null |
| `address` | string \| null |
| `phone` | string \| null |
| `gstin` | string \| null |
| `status` | string \| null |

### CancelIn

| Field | Type |
|---|---|
| `reason`* | string |

### CancelLabOrderIn

| Field | Type |
|---|---|
| `reason`* | string |

### CarePlanIn

| Field | Type |
|---|---|
| `problem`* | string |
| `goal`* | string |
| `interventions`* | string |

### CarePlanOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `admission_id`* | string(uuid) |
| `problem`* | string |
| `goal`* | string |
| `interventions`* | string |
| `evaluation`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |
| `updated_at`* | string(date-time) |
| `resolved_at`* | string(date-time) \| null |

### CarePlanPatch

| Field | Type |
|---|---|
| `evaluation` | string \| null |
| `status` | string \| null |

### CatalogEntryOut

| Field | Type |
|---|---|
| `key`* | string |
| `label`* | string |

### CatalogOut

| Field | Type |
|---|---|
| `features`* | list[CatalogEntryOut] |
| `limits`* | list[CatalogEntryOut] |

### CatalogPack

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |
| `credits`* | integer |
| `price_paise`* | integer \| null |
| `purchasable`* | boolean |

### CatalogPlan

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |
| `tier`* | integer |
| `price_monthly_paise`* | integer \| null |
| `price_annual_paise`* | integer \| null |
| `purchasable`* | boolean |

### ChangeRequestIn

| Field | Type |
|---|---|
| `plan_code`* | string |
| `billing_cycle`* | string (monthly, annual) |
| `note` | string |

### ChannelUsage

| Field | Type |
|---|---|
| `channel`* | string |
| `entitled`* | boolean |
| `provider`* | string |
| `mock`* | boolean |
| `live`* | boolean |
| `used`* | integer |
| `limit`* | integer \| null |
| `cost_paise`* | integer |
| `cost_per_message_paise`* | integer |

### ChargeIn

| Field | Type |
|---|---|
| `tariff_item_id` | string(uuid) \| null |
| `quantity` | number |
| `service_date` | string(date) \| null |
| `note` | string |
| `category` | string \| null |
| `description` | string \| null |
| `unit_rate` | number \| null |
| `gst_rate` | number |

### ChargeOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `tariff_item_id`* | string(uuid) \| null |
| `category`* | string |
| `description`* | string |
| `quantity`* | number |
| `unit_rate`* | number |
| `gst_rate`* | number |
| `amount`* | number |
| `tax`* | number |
| `service_date`* | string(date) |
| `source`* | string |
| `status`* | string |
| `void_reason`* | string |
| `created_at`* | string(date-time) |

### CheckinCodeIn

| Field | Type |
|---|---|
| `code`* | string |

### CheckinConfirmOut

| Field | Type |
|---|---|
| `status`* | string (checked_in, already_checked_in) |
| `appointment_id`* | string(uuid) |
| `queue_entry`* | CheckinQueueOut |

### CheckinIssueOut

| Field | Type |
|---|---|
| `appointment_id`* | string(uuid) |
| `token`* | string |
| `expires_at`* | string(date-time) |

### CheckinQueueOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `token_number`* | integer |
| `status`* | string |
| `service_date`* | string(date) |

### CheckinVerifyOut

| Field | Type |
|---|---|
| `status`* | string (ready, already_checked_in) |
| `appointment_id`* | string(uuid) |
| `patient_display_name`* | string |
| `appointment_starts_at`* | string(date-time) |
| `branch_name`* | string |
| `queue_token_number`* | integer \| null |

### CheckoutParams

| Field | Type |
|---|---|
| `provider`* | string |
| `mode`* | string |
| `key_id`* | string |
| `provider_order_id`* | string |
| `amount`* | integer |
| `currency`* | string |

### ClaimEventOut

| Field | Type |
|---|---|
| `from_status`* | string |
| `to_status`* | string |
| `amount`* | number \| null |
| `note`* | string |
| `created_at`* | string(date-time) |

### ClaimIn

| Field | Type |
|---|---|
| `admission_id`* | string(uuid) |
| `policy_id`* | string(uuid) |
| `diagnosis` | string |
| `procedure` | string |
| `estimated_amount` | number \| null |

### ClaimOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `admission_id`* | string(uuid) |
| `policy_id`* | string(uuid) |
| `claim_number`* | string |
| `payer_reference`* | string |
| `status`* | string |
| `estimated_amount`* | number \| null |
| `preauth_approved_amount`* | number \| null |
| `claimed_amount`* | number \| null |
| `settled_amount`* | number \| null |
| `deduction_amount`* | number \| null |
| `diagnosis`* | string |
| `procedure`* | string |
| `created_at`* | string(date-time) |
| `updated_at`* | string(date-time) |
| `patient_name` | string |
| `patient_uhid` | string |
| `payer_name` | string |
| `policy_number` | string |
| `next_statuses` | list[string] |
| `events` | list[ClaimEventOut] |

### ClaimTransitionIn

| Field | Type |
|---|---|
| `to_status`* | string |
| `amount` | number \| null |
| `deduction_amount` | number \| null |
| `payer_reference` | string \| null |
| `note` | string |

### CollectSpecimenIn

| Field | Type |
|---|---|
| `specimen_type`* | string |

### CommsOverview

| Field | Type |
|---|---|
| `period`* | string |
| `live_enabled`* | boolean |
| `mock_notice`* | string |
| `channels`* | list[ChannelUsage] |
| `spend_paise`* | integer |
| `spend_cap_paise`* | integer \| null |
| `consent`* | list[ConsentStats] |
| `active_patients`* | integer |
| `settings`* | CommsSettingsOut |
| `in_quiet_hours`* | boolean |

### CommsSettingsIn

| Field | Type |
|---|---|
| `monthly_spend_cap_paise` | integer \| null |
| `quiet_start_hour` | integer |
| `quiet_end_hour` | integer |
| `reminder_hours_ahead` | integer |
| `reminder_channels` | list[string] |

### CommsSettingsOut

| Field | Type |
|---|---|
| `monthly_spend_cap_paise`* | integer \| null |
| `quiet_start_hour`* | integer |
| `quiet_end_hour`* | integer |
| `reminder_hours_ahead`* | integer |
| `reminder_channels`* | list[string] |
| `updated_at`* | string(date-time) |

### ConsentEventOut

| Field | Type |
|---|---|
| `channel`* | string |
| `status`* | string |
| `source`* | string |
| `recorded_at`* | string(date-time) |
| `actor_name`* | string \| null |

### ConsentIn

| Field | Type |
|---|---|
| `channel`* | string (email, sms, whatsapp) |
| `status`* | string (opted_in, opted_out) |
| `source`* | string (registration_form, patient_request, patient_reply, staff_update) |

### ConsentOut

| Field | Type |
|---|---|
| `channel`* | string |
| `status`* | string \| null |
| `source`* | string \| null |
| `recorded_at`* | string(date-time) \| null |
| `actor_name`* | string \| null |

### ConsentStats

| Field | Type |
|---|---|
| `channel`* | string |
| `opted_in`* | integer |
| `opted_out`* | integer |
| `unknown`* | integer |

### CopilotAnswerOut

| Field | Type |
|---|---|
| `request_id`* | string(uuid) |
| `answered`* | boolean |
| `language`* | string |
| `answer`* | string |
| `figures`* | object |
| `rows`* | list[object] |
| `computed_with`* | CopilotComputedWith \| null |
| `inference`* | string |
| `provider`* | string |
| `model`* | string |
| `credits_charged`* | integer |
| `note` | string \| null |

### CopilotAskIn

| Field | Type |
|---|---|
| `question`* | string |
| `language` | string \| null |

### CopilotCatalogEntry

| Field | Type |
|---|---|
| `function`* | string |
| `label`* | string |
| `args`* | list[string] |

### CopilotComputedWith

| Field | Type |
|---|---|
| `function`* | string |
| `args`* | object |
| `method`* | string |

### CreditNoteItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `invoice_item_id`* | string(uuid) |
| `quantity`* | integer |
| `restocked`* | boolean |
| `taxable`* | number |
| `tax`* | number |
| `amount`* | number |

### CreditNoteOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `invoice_id`* | string(uuid) |
| `cn_number`* | string |
| `reason`* | string |
| `kind`* | string |
| `taxable_total`* | number |
| `tax_total`* | number |
| `total`* | number |
| `refunded_amount`* | number |
| `refund_method`* | string |
| `created_at`* | string(date-time) |
| `items` | list[CreditNoteItemOut] |

### CreditPackIn

| Field | Type |
|---|---|
| `name`* | string |
| `credits`* | integer |
| `price_paise` | integer \| null |
| `is_active` | boolean |

### CreditsOut

| Field | Type |
|---|---|
| `period`* | string |
| `plan_allowance`* | integer \| null |
| `allowance_used`* | integer |
| `purchased`* | integer |
| `purchased_total`* | integer |
| `used`* | integer |
| `remaining`* | integer \| null |
| `purchased_expire` | boolean |

### CriticalAckIn

| Field | Type |
|---|---|
| `communicated_to`* | string |
| `note` | string |

### CriticalRow

| Field | Type |
|---|---|
| `result_id`* | string(uuid) |
| `order_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `patient_name`* | string |
| `uhid`* | string |
| `test_code`* | string |
| `test_name`* | string |
| `value_text`* | string |
| `value_numeric`* | number \| null |
| `unit`* | string |
| `reference_range`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |
| `acknowledged_at` | string(date-time) \| null |
| `acknowledged_by` | string(uuid) \| null |
| `communicated_to` | string |

### DecisionOut

| Field | Type |
|---|---|
| `decision`* | string |
| `reason`* | string |
| `surface`* | string |
| `vitals_id`* | string(uuid) \| null |
| `decided_by`* | string(uuid) \| null |
| `decided_at`* | string(date-time) |

### DeliveryOut

| Field | Type |
|---|---|
| `id`* | integer |
| `channel`* | string |
| `purpose`* | string |
| `language`* | string \| null |
| `template_id`* | string(uuid) \| null |
| `patient_id`* | string(uuid) \| null |
| `appointment_id`* | string(uuid) \| null |
| `follow_up_id`* | string(uuid) \| null |
| `recipient_masked`* | string \| null |
| `provider`* | string |
| `status`* | string |
| `cost_paise`* | integer |
| `trigger`* | string |
| `error`* | string \| null |
| `created_at`* | string(date-time) |

### DeliveryPage

| Field | Type |
|---|---|
| `items`* | list[DeliveryOut] |
| `total`* | integer |
| `limit`* | integer |
| `offset`* | integer |

### DepositIn

| Field | Type |
|---|---|
| `amount`* | number |
| `method`* | string |
| `reference` | string |

### DepositOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `receipt_number`* | string |
| `kind`* | string |
| `amount`* | number |
| `method`* | string |
| `reference`* | string |
| `created_at`* | string(date-time) |

### DeviceIn

| Field | Type |
|---|---|
| `kind`* | string (bp_monitor, pulse_oximeter, glucometer, thermometer, weighing_scale) |
| `label`* | string |
| `ble_address`* | string |
| `manufacturer` | string |
| `model` | string |
| `serial` | string |
| `firmware` | string |
| `branch_id` | string(uuid) \| null |
| `is_simulator` | boolean |

### DeviceOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `kind`* | string |
| `label`* | string |
| `manufacturer`* | string |
| `model`* | string |
| `serial`* | string |
| `firmware`* | string |
| `branch_id`* | string(uuid) \| null |
| `is_simulator`* | boolean |
| `status`* | string |
| `created_at`* | string(date-time) |
| `retired_at`* | string(date-time) \| null |
| `hardware_validated` | boolean |

### DiagnosisIn

| Field | Type |
|---|---|
| `code`* | string |
| `label`* | string |
| `kind` | string |
| `status` | string |

### DiagnosisOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `encounter_id`* | string(uuid) |
| `code`* | string |
| `label`* | string |
| `kind`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |

### DischargeIn

| Field | Type |
|---|---|
| `outcome`* | string |
| `summary`* | string |

### DiscountDecisionIn

| Field | Type |
|---|---|
| `approve`* | boolean |
| `note` | string |

### DiscountIn

| Field | Type |
|---|---|
| `amount`* | number |
| `reason`* | string |

### DiscountOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `amount`* | number |
| `reason`* | string |
| `status`* | string |
| `decision_note`* | string |
| `requested_by`* | string(uuid) \| null |
| `decided_by`* | string(uuid) \| null |
| `created_at`* | string(date-time) |
| `decided_at`* | string(date-time) \| null |

### DispenseIn

| Field | Type |
|---|---|
| `prescription_id` | string(uuid) \| null |
| `patient_id` | string(uuid) \| null |
| `branch_id` | string(uuid) \| null |
| `notes` | string |
| `items`* | list[DispenseItemIn] |

### DispenseItemIn

| Field | Type |
|---|---|
| `drug_id`* | string(uuid) |
| `quantity`* | integer |

### DispenseItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `batch_id`* | string(uuid) |
| `drug_id`* | string(uuid) |
| `quantity`* | integer |
| `unit_price`* | number |

### DispenseOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `prescription_id`* | string(uuid) \| null |
| `patient_id`* | string(uuid) \| null |
| `notes`* | string |
| `created_at`* | string(date-time) |
| `items` | list[DispenseItemOut] |

### DoctorPerfOut

| Field | Type |
|---|---|
| `date_from`* | string(date) |
| `date_to`* | string(date) |
| `rows`* | list[DoctorPerfRow] |
| `note`* | string |

### DoctorPerfRow

| Field | Type |
|---|---|
| `user_id`* | string(uuid) \| null |
| `name`* | string |
| `consultations`* | integer |
| `patients`* | integer |
| `prescriptions_signed`* | integer |
| `avg_wait_minutes`* | number \| null |
| `avg_consult_minutes`* | number \| null |
| `revenue`* | number |

### DocumentIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `admission_id` | string(uuid) \| null |
| `kind`* | string |
| `content` | dict[str, string] |

### DocumentOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `patient_name` | string |
| `patient_uhid` | string |
| `admission_id`* | string(uuid) \| null |
| `doc_number`* | string |
| `kind`* | string |
| `content`* | object |
| `status`* | string |
| `signed_at`* | string(date-time) \| null |
| `signer_name`* | string |
| `signer_registration`* | string |
| `void_reason`* | string |
| `created_at`* | string(date-time) |
| `updated_at`* | string(date-time) |
| `missing` | list[string] |
| `organization_name` | string |
| `admitted_at` | string(date-time) \| null |
| `discharged_at` | string(date-time) \| null |

### DocumentPatch

| Field | Type |
|---|---|
| `content`* | dict[str, string] |

### DocumentSignIn

| Field | Type |
|---|---|
| `registration_number`* | string |

### DocumentVoidIn

| Field | Type |
|---|---|
| `reason`* | string |

### DrugOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `generic_name`* | string |
| `brand_hint`* | string |
| `drug_class`* | string |

### EditionRef

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |

### EffectiveFeeOut

| Field | Type |
|---|---|
| `provider_user_id`* | string(uuid) \| null |
| `source`* | string (provider, default, none) |
| `consultation_fee`* | string \| null |
| `follow_up_fee`* | string \| null |
| `follow_up_valid_days`* | integer \| null |

### EncounterDetailOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `appointment_id`* | string(uuid) \| null |
| `queue_entry_id`* | string(uuid) \| null |
| `provider_user_id`* | string(uuid) \| null |
| `chief_complaint`* | string |
| `history`* | string |
| `examination`* | string |
| `assessment`* | string |
| `plan`* | string |
| `status`* | string |
| `started_at`* | string(date-time) |
| `ended_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |
| `vitals` | list[VitalsOut] |
| `diagnoses` | list[DiagnosisOut] |
| `prescription_ids` | list[string(uuid)] |

### EncounterIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `appointment_id` | string(uuid) \| null |
| `queue_entry_id` | string(uuid) \| null |
| `provider_user_id` | string(uuid) \| null |
| `chief_complaint` | string |
| `history` | string |
| `examination` | string |

### EncounterOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `appointment_id`* | string(uuid) \| null |
| `queue_entry_id`* | string(uuid) \| null |
| `provider_user_id`* | string(uuid) \| null |
| `chief_complaint`* | string |
| `history`* | string |
| `examination`* | string |
| `assessment`* | string |
| `plan`* | string |
| `status`* | string |
| `started_at`* | string(date-time) |
| `ended_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |

### EncounterUpdateIn

| Field | Type |
|---|---|
| `chief_complaint` | string \| null |
| `history` | string \| null |
| `examination` | string \| null |
| `assessment` | string \| null |
| `plan` | string \| null |
| `provider_user_id` | string(uuid) \| null |

### ErDisposeIn

| Field | Type |
|---|---|
| `disposition`* | string |
| `note`* | string |
| `admission_id` | string(uuid) \| null |

### ErEventOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `kind`* | string |
| `text`* | string |
| `created_by`* | string(uuid) \| null |
| `created_at`* | string(date-time) |

### ErLinkIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |

### ErMlcIn

| Field | Type |
|---|---|
| `mlc_number` | string |
| `police_station` | string |
| `details`* | string |

### ErNoteIn

| Field | Type |
|---|---|
| `text`* | string |

### ErStatusIn

| Field | Type |
|---|---|
| `status`* | string |

### ErTriageIn

| Field | Type |
|---|---|
| `level`* | integer |
| `vitals` | Vitals |
| `note` | string |

### ErVisitIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `patient_id` | string(uuid) \| null |
| `unidentified_label` | string |
| `arrival_mode` | string |
| `chief_complaint`* | string |

### ErVisitOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `er_number`* | string |
| `patient_id`* | string(uuid) \| null |
| `patient_name` | string |
| `patient_uhid` | string |
| `unidentified_label`* | string |
| `arrival_mode`* | string |
| `arrived_at`* | string(date-time) |
| `triage_level`* | integer \| null |
| `triaged_at`* | string(date-time) \| null |
| `chief_complaint`* | string |
| `vitals`* | object |
| `is_mlc`* | boolean |
| `mlc_number`* | string |
| `police_station`* | string |
| `mlc_details`* | string |
| `status`* | string |
| `disposition_at`* | string(date-time) \| null |
| `disposition_note`* | string |
| `admission_id`* | string(uuid) \| null |
| `events` | list[ErEventOut] |

### ExpenseIn

| Field | Type |
|---|---|
| `category`* | string |
| `amount`* | number |
| `expense_date`* | string(date) |
| `description` | string |
| `reference` | string |
| `branch_id` | string(uuid) \| null |

### ExpenseOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) \| null |
| `category`* | string |
| `amount`* | number |
| `expense_date`* | string(date) |
| `description`* | string |
| `reference`* | string |
| `status`* | string |
| `void_reason`* | string |
| `created_at`* | string(date-time) |

### ExpenseVoidIn

| Field | Type |
|---|---|
| `reason`* | string |

### FeeIn

| Field | Type |
|---|---|
| `consultation_fee`* | number \| string |
| `follow_up_fee` | number \| string \| null |
| `follow_up_valid_days` | integer \| null |

### FeeOut

| Field | Type |
|---|---|
| `provider_user_id`* | string(uuid) \| null |
| `consultation_fee`* | string |
| `follow_up_fee`* | string \| null |
| `follow_up_valid_days`* | integer \| null |
| `updated_at`* | string(date-time) |

### FeesOut

| Field | Type |
|---|---|
| `default`* | FeeOut \| null |
| `providers`* | list[FeeOut] |

### FinanceCategoryRow

| Field | Type |
|---|---|
| `category`* | string |
| `total`* | number |

### FinanceReport

| Field | Type |
|---|---|
| `revenue` | number |
| `refunds` | number |
| `expenses` | number |
| `net` | number |
| `by_category` | list[FinanceCategoryRow] |

### FollowUpActionIn

| Field | Type |
|---|---|
| `note` | string |

### FollowUpBookIn

| Field | Type |
|---|---|
| `appointment_id`* | string(uuid) |
| `note` | string |

### FollowUpIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `due_date`* | string(date) |
| `reason`* | string |
| `branch_id` | string(uuid) \| null |
| `assigned_user_id` | string(uuid) \| null |

### FollowUpOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `patient_name`* | string |
| `patient_uhid`* | string |
| `branch_id`* | string(uuid) \| null |
| `due_date`* | string(date) |
| `reason`* | string |
| `status`* | string |
| `bucket`* | string |
| `assigned_user_id`* | string(uuid) \| null |
| `assigned_name`* | string \| null |
| `created_by_name`* | string \| null |
| `appointment_id`* | string(uuid) \| null |
| `appointment_starts_at`* | string(date-time) \| null |
| `status_note`* | string |
| `reminded_at`* | string(date-time) \| null |
| `closed_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |

### ForecastOut

| Field | Type |
|---|---|
| `status`* | string (ok, insufficient_data) |
| `kind`* | string |
| `label`* | string |
| `inference`* | string |

### GRNIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `supplier_id`* | string(uuid) |
| `purchase_order_id` | string(uuid) \| null |
| `supplier_invoice_no` | string |
| `supplier_invoice_date` | string(date) \| null |
| `notes` | string |
| `items`* | list[GRNItemIn] |

### GRNItemIn

| Field | Type |
|---|---|
| `drug_id`* | string(uuid) |
| `purchase_order_item_id` | string(uuid) \| null |
| `batch_number`* | string |
| `expiry_date`* | string(date) |
| `quantity`* | integer |
| `free_quantity` | integer |
| `purchase_rate`* | number |
| `gst_rate` | number |
| `mrp` | number |
| `selling_price` | number |
| `barcode` | string |

### GRNItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `drug_id`* | string(uuid) |
| `batch_id`* | string(uuid) |
| `batch_number`* | string |
| `expiry_date`* | string(date) |
| `quantity`* | integer |
| `free_quantity`* | integer |
| `purchase_rate`* | number |
| `mrp`* | number |
| `selling_price`* | number |
| `gst_rate`* | number |
| `line_taxable`* | number |
| `line_tax`* | number |

### GRNOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `supplier_id`* | string(uuid) |
| `purchase_order_id`* | string(uuid) \| null |
| `grn_number`* | string |
| `supplier_invoice_no`* | string |
| `supplier_invoice_date`* | string(date) \| null |
| `taxable_total`* | number |
| `tax_total`* | number |
| `total`* | number |
| `notes`* | string |
| `created_at`* | string(date-time) |
| `items` | list[GRNItemOut] |

### HTTPValidationError

| Field | Type |
|---|---|
| `detail` | list[ValidationError] |

### HealthOut

| Field | Type |
|---|---|
| `status`* | string |
| `service`* | string |
| `version`* | string |
| `environment`* | string |

### Hl7ImportOut

| Field | Type |
|---|---|
| `order_id`* | string(uuid) |
| `imported`* | integer |
| `message_control_id`* | string |
| `order_status`* | string |

### IcuObsIn

| Field | Type |
|---|---|
| `observed_at` | string(date-time) \| null |
| `vitals` | IcuVitals |
| `ventilator` | Ventilator |
| `infusions` | list[Infusion] |
| `note` | string |

### IcuObsOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `observed_at`* | string(date-time) |
| `vitals`* | object |
| `ventilator`* | object |
| `infusions`* | list[-] |
| `note`* | string |
| `recorded_by`* | string(uuid) \| null |
| `status`* | string |
| `void_reason`* | string |

### IcuVitals

| Field | Type |
|---|---|
| `bp_systolic` | integer \| null |
| `bp_diastolic` | integer \| null |
| `pulse` | integer \| null |
| `spo2` | integer \| null |
| `temp_c` | number \| null |
| `resp_rate` | integer \| null |
| `gcs` | integer \| null |
| `pain` | integer \| null |
| `glucose_mg_dl` | integer \| null |
| `map_mmhg` | integer \| null |
| `cvp_cm_h2o` | integer \| null |
| `urine_ml_h` | integer \| null |

### ImportResultsIn

| Field | Type |
|---|---|
| `specimen_id` | string(uuid) \| null |
| `results`* | list[LabResultValueIn] |

### Infusion

| Field | Type |
|---|---|
| `drug`* | string |
| `rate`* | number |
| `unit`* | string |

### InventoryItemIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `name`* | string |
| `sku` | string |
| `unit` | string |
| `reorder_level` | integer |
| `unit_cost` | number |

### InventoryItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `name`* | string |
| `sku`* | string |
| `unit`* | string |
| `quantity_on_hand`* | integer |
| `reorder_level`* | integer |
| `unit_cost`* | number |
| `status`* | string |
| `created_at`* | string(date-time) |
| `low_stock` | boolean |

### InventoryItemUpdateIn

| Field | Type |
|---|---|
| `unit` | string \| null |
| `reorder_level` | integer \| null |
| `unit_cost` | number \| null |
| `status` | string \| null |

### InventoryMovementIn

| Field | Type |
|---|---|
| `movement_type`* | string |
| `quantity`* | integer |
| `reason`* | string |
| `write_off` | boolean |

### InventoryMovementOut

| Field | Type |
|---|---|
| `id`* | integer |
| `item_id`* | string(uuid) |
| `movement_type`* | string |
| `direction`* | string |
| `quantity`* | integer |
| `reason`* | string |
| `created_at`* | string(date-time) |

### InventoryReport

| Field | Type |
|---|---|
| `items_active` | integer |
| `low_stock` | list[object] |

### InvitationAcceptIn

| Field | Type |
|---|---|
| `token`* | string |
| `password`* | string |
| `full_name` | string \| null |

### InvitationCreateIn

| Field | Type |
|---|---|
| `email`* | string(email) |
| `role_key`* | string |
| `branch_id` | string(uuid) \| null |

### InvitationOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `email`* | string |
| `role_key`* | string |
| `branch_id`* | string(uuid) \| null |
| `status`* | string |
| `expires_at`* | string(date-time) |
| `created_at`* | string(date-time) |

### InvoiceDetailOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `patient_id`* | string(uuid) \| null |
| `encounter_id`* | string(uuid) \| null |
| `invoice_number`* | string |
| `status`* | string |
| `subtotal`* | number |
| `discount`* | number |
| `tax_total`* | number |
| `total`* | number |
| `amount_paid`* | number |
| `notes`* | string |
| `issued_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |
| `invoice_kind` | string |
| `customer_name` | string |
| `dispense_id` | string(uuid) \| null |
| `prices_include_tax` | boolean |
| `credited_total` | number |
| `items` | list[InvoiceItemOut] |
| `payments` | list[app__schemas__PaymentOut] |

### InvoiceIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `encounter_id` | string(uuid) \| null |
| `discount` | number |
| `notes` | string |
| `items`* | list[InvoiceItemIn] |

### InvoiceItemIn

| Field | Type |
|---|---|
| `item_type`* | string |
| `description`* | string |
| `quantity` | integer |
| `unit_price`* | number |
| `tax_rate` | number |

### InvoiceItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `invoice_id`* | string(uuid) |
| `item_type`* | string |
| `description`* | string |
| `quantity`* | integer |
| `unit_price`* | number |
| `tax_rate`* | number |
| `line_total`* | number |
| `seq`* | integer |
| `drug_id` | string(uuid) \| null |
| `batch_id` | string(uuid) \| null |
| `hsn_code` | string |
| `mrp` | number |
| `line_tax` | number |

### IoDayOut

| Field | Type |
|---|---|
| `date`* | string |
| `intake_ml`* | integer |
| `output_ml`* | integer |
| `balance_ml`* | integer |
| `by_route`* | dict[str, integer] |
| `entries`* | list[IoEntryOut] |

### IoEntryOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `kind`* | string |
| `route`* | string |
| `volume_ml`* | integer |
| `recorded_at`* | string(date-time) |
| `note`* | string |
| `status`* | string |
| `void_reason`* | string |

### IoIn

| Field | Type |
|---|---|
| `kind`* | string |
| `route`* | string |
| `volume_ml`* | integer |
| `note` | string |
| `recorded_at` | string(date-time) \| null |

### IoVoidIn

| Field | Type |
|---|---|
| `reason`* | string |

### IpdCreditNoteIn

| Field | Type |
|---|---|
| `amount`* | number |
| `reason`* | string |

### IpdReport

| Field | Type |
|---|---|
| `currently_admitted` | integer |
| `admissions_in_period` | integer |
| `discharges_in_period` | integer |
| `deaths_in_period` | integer |
| `beds_total` | integer |
| `beds_occupied` | integer |
| `beds_maintenance` | integer |

### IpdSettingsIn

| Field | Type |
|---|---|
| `bed_day_rule`* | string |
| `grace_hours` | integer |
| `count_discharge_day` | boolean |
| `max_discount_pct` | number |

### IpdSettingsOut

| Field | Type |
|---|---|
| `configured`* | boolean |
| `bed_day_rule` | string \| null |
| `grace_hours` | integer |
| `count_discharge_day` | boolean |
| `max_discount_pct` | number |

### KbAnswerOut

| Field | Type |
|---|---|
| `request_id`* | string(uuid) \| null |
| `answered`* | boolean |
| `language`* | string |
| `answer`* | list[KbSentence] |
| `refusal`* | string \| null |
| `retrieved`* | list[KbCitation] |
| `inference`* | string |
| `provider`* | string |
| `model`* | string |
| `method`* | string |
| `grounded`* | boolean |
| `note` | string \| null |

### KbAskIn

| Field | Type |
|---|---|
| `question`* | string |
| `language` | string \| null |

### KbCitation

| Field | Type |
|---|---|
| `chunk_id`* | string(uuid) |
| `document_id`* | string(uuid) |
| `document_title`* | string |
| `section`* | string |
| `version`* | integer |
| `score`* | number |

### KbDocumentDetailOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `title`* | string |
| `doc_type`* | string |
| `language`* | string |
| `version`* | integer |
| `status`* | string |
| `visibility_roles`* | list[string] |
| `injection_flags`* | integer |
| `chunk_count`* | integer |
| `uploaded_by`* | string(uuid) \| null |
| `approved_by`* | string(uuid) \| null |
| `approved_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |
| `body`* | string |

### KbDocumentIn

| Field | Type |
|---|---|
| `title`* | string |
| `doc_type` | string (sop, manual, policy, training, other) |
| `language` | string \| null |
| `text`* | string |
| `visibility_roles` | list[string] |
| `contains_patient_data`* | boolean |
| `file_name` | string \| null |

### KbDocumentOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `title`* | string |
| `doc_type`* | string |
| `language`* | string |
| `version`* | integer |
| `status`* | string |
| `visibility_roles`* | list[string] |
| `injection_flags`* | integer |
| `chunk_count`* | integer |
| `uploaded_by`* | string(uuid) \| null |
| `approved_by`* | string(uuid) \| null |
| `approved_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |

### KbSentence

| Field | Type |
|---|---|
| `text`* | string |
| `citation`* | KbCitation |

### KioskCheckinOut

| Field | Type |
|---|---|
| `status`* | string (checked_in, already_checked_in) |
| `token_number`* | integer |

### LabAnalyticsOut

| Field | Type |
|---|---|
| `date_from`* | string |
| `date_to`* | string |
| `orders`* | integer |
| `orders_by_status`* | dict[str, integer] |
| `top_tests`* | list[TestCount] |
| `released_results`* | integer |
| `median_tat_hours`* | number \| null |
| `critical_results`* | integer |
| `critical_unacknowledged`* | integer |
| `lab_invoices`* | integer |
| `lab_revenue`* | number |

### LabInvoiceIn

| Field | Type |
|---|---|
| `panel_ids` | list[string(uuid)] |
| `discount` | number |

### LabInvoiceOut

| Field | Type |
|---|---|
| `order_id`* | string(uuid) |
| `invoice_id`* | string(uuid) |
| `invoice_number`* | string |
| `total`* | number |
| `status`* | string |

### LabOrderDetailOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `encounter_id`* | string(uuid) \| null |
| `branch_id`* | string(uuid) |
| `status`* | string |
| `priority`* | string |
| `clinical_notes`* | string |
| `cancel_reason`* | string |
| `created_at`* | string(date-time) |
| `items` | list[LabOrderItemOut] |
| `specimens` | list[LabSpecimenOut] |
| `results` | list[LabResultOut] |

### LabOrderIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `encounter_id` | string(uuid) \| null |
| `priority` | string |
| `clinical_notes` | string |
| `test_ids`* | list[string(uuid)] |

### LabOrderItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `test_id`* | string(uuid) |
| `test_code`* | string |
| `test_name`* | string |
| `status`* | string |

### LabPanelIn

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |
| `price`* | number |
| `gst_rate` | number |
| `test_ids`* | list[string(uuid)] |

### LabPanelOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `code`* | string |
| `name`* | string |
| `price`* | number |
| `gst_rate`* | number |
| `test_ids`* | list[string(uuid)] |
| `is_active`* | boolean |

### LabPanelPatch

| Field | Type |
|---|---|
| `name` | string \| null |
| `price` | number \| null |
| `is_active` | boolean \| null |

### LabPriceIn

| Field | Type |
|---|---|
| `price`* | number |
| `gst_rate` | number |
| `sac_code` | string |
| `is_active` | boolean |

### LabPriceRow

| Field | Type |
|---|---|
| `test_id`* | string(uuid) |
| `code`* | string |
| `name`* | string |
| `specimen_type`* | string |
| `unit`* | string |
| `price` | number \| null |
| `gst_rate` | number |
| `sac_code` | string |
| `is_active` | boolean |

### LabRangeIn

| Field | Type |
|---|---|
| `test_id`* | string(uuid) |
| `sex` | string |
| `age_min_years` | integer |
| `age_max_years` | integer |
| `low` | number \| null |
| `high` | number \| null |
| `critical_low` | number \| null |
| `critical_high` | number \| null |
| `ref_text` | string |

### LabRangeOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `test_id`* | string(uuid) |
| `sex`* | string |
| `age_min_years`* | integer |
| `age_max_years`* | integer |
| `low`* | number \| null |
| `high`* | number \| null |
| `critical_low`* | number \| null |
| `critical_high`* | number \| null |
| `ref_text`* | string |
| `is_active`* | boolean |

### LabRangePatch

| Field | Type |
|---|---|
| `is_active`* | boolean |

### LabResultOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `order_id`* | string(uuid) |
| `test_id`* | string(uuid) |
| `specimen_id`* | string(uuid) \| null |
| `value_text`* | string |
| `value_numeric`* | number \| null |
| `unit`* | string |
| `reference_range`* | string |
| `flag`* | string |
| `status`* | string |
| `superseded_by_id`* | string(uuid) \| null |
| `amendment_reason`* | string |
| `verified_at`* | string(date-time) \| null |
| `released_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |

### LabResultValueIn

| Field | Type |
|---|---|
| `test_id`* | string(uuid) |
| `value_text` | string |
| `value_numeric` | number \| null |
| `flag` | string |

### LabSpecimenOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `order_id`* | string(uuid) |
| `barcode`* | string |
| `specimen_type`* | string |
| `status`* | string |
| `rejection_reason`* | string |
| `collected_at`* | string(date-time) |

### LabTestOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `code`* | string |
| `name`* | string |
| `specimen_type`* | string |
| `unit`* | string |
| `reference_range`* | string |

### LedgerEntryOut

| Field | Type |
|---|---|
| `id`* | integer |
| `invoice_id`* | string(uuid) |
| `payment_id`* | string(uuid) \| null |
| `refund_id`* | string(uuid) \| null |
| `credit_note_id` | string(uuid) \| null |
| `entry_type`* | string |
| `direction`* | string |
| `amount`* | number |
| `description`* | string |
| `created_at`* | string(date-time) |

### LifecycleOut

| Field | Type |
|---|---|
| `past_due`* | integer |
| `read_only`* | integer |
| `orders_expired`* | integer |

### LoginIn

| Field | Type |
|---|---|
| `email`* | string(email) |
| `password`* | string |
| `organization_slug` | string \| null |

### LookupBatchOut

| Field | Type |
|---|---|
| `batch_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `batch_number`* | string |
| `expiry_date`* | string(date) |
| `quantity_on_hand`* | integer |
| `mrp`* | number |
| `selling_price`* | number |
| `unit_price`* | number \| null |

### LookupOut

| Field | Type |
|---|---|
| `product`* | ProductOut |
| `matched_batch_id` | string(uuid) \| null |
| `batches` | list[LookupBatchOut] |

### MarAdministerIn

| Field | Type |
|---|---|
| `status` | string |
| `dose_given` | string |
| `note` | string |
| `administered_at` | string(date-time) \| null |

### MarAdministrationOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `status`* | string |
| `dose_given`* | string |
| `administered_at`* | string(date-time) |
| `note`* | string |
| `administered_by`* | string(uuid) \| null |

### MarOrderIn

| Field | Type |
|---|---|
| `drug_id` | string(uuid) \| null |
| `drug_name`* | string |
| `dose`* | string |
| `route`* | string |
| `frequency`* | string |
| `prn` | boolean |
| `instructions` | string |

### MarOrderOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `admission_id`* | string(uuid) |
| `drug_id`* | string(uuid) \| null |
| `drug_name`* | string |
| `dose`* | string |
| `route`* | string |
| `frequency`* | string |
| `prn`* | boolean |
| `instructions`* | string |
| `start_at`* | string(date-time) |
| `stop_at`* | string(date-time) \| null |
| `status`* | string |
| `stop_reason`* | string |
| `prescribed_by`* | string(uuid) \| null |
| `administrations` | list[MarAdministrationOut] |

### MarStopIn

| Field | Type |
|---|---|
| `reason`* | string |

### MeOut

| Field | Type |
|---|---|
| `user`* | UserOut |
| `organization`* | OrganizationOut |
| `membership_id`* | string(uuid) |
| `branch_id`* | string(uuid) \| null |
| `role`* | string |
| `permissions`* | list[string] |
| `edition` | EditionRef \| null |
| `subscription_status` | string |
| `features` | list[string] |
| `mfa_enrollment_required` | boolean |
| `is_platform_admin` | boolean |

### MemberCreateIn

| Field | Type |
|---|---|
| `email`* | string(email) |
| `full_name`* | string |
| `password`* | string |
| `role_key`* | string |
| `branch_id` | string(uuid) \| null |

### MemberOut

| Field | Type |
|---|---|
| `membership_id`* | string(uuid) |
| `user_id`* | string(uuid) |
| `email`* | string(email) |
| `full_name`* | string |
| `registration_number` | string \| null |
| `role_key`* | string |
| `branch_id`* | string(uuid) \| null |
| `status`* | string |
| `created_at`* | string(date-time) |

### MemberUpdateIn

| Field | Type |
|---|---|
| `registration_number` | string \| null |
| `role_key` | string \| null |
| `status` | string \| null |
| `branch_id` | string(uuid) \| null |

### MfaChallengeOut

| Field | Type |
|---|---|
| `mfa_required` | boolean |
| `mfa_token`* | string |
| `methods`* | list[string] |
| `expires_in`* | integer |

### MfaDisableIn

| Field | Type |
|---|---|
| `password`* | string |
| `code`* | string |

### MfaStatusOut

| Field | Type |
|---|---|
| `totp_enabled`* | boolean |
| `recovery_codes_remaining`* | integer |

### MfaVerifyIn

| Field | Type |
|---|---|
| `mfa_token`* | string |
| `code`* | string |

### MissedAppointmentOut

| Field | Type |
|---|---|
| `appointment_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `patient_name`* | string |
| `patient_uhid`* | string |
| `starts_at`* | string(date-time) |
| `status`* | string |
| `provider_name`* | string \| null |
| `notified`* | boolean |
| `open_follow_up_id`* | string(uuid) \| null |

### ModelRunOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `kind`* | string |
| `scope`* | string |
| `engine_version`* | string |
| `method`* | string |
| `status`* | string |
| `params`* | object |
| `metrics`* | object |
| `baseline_metrics`* | object |
| `data_start`* | string(date) \| null |
| `data_end`* | string(date) \| null |
| `n_obs`* | integer |
| `trained_at`* | string(date-time) |

### NotifyIn

| Field | Type |
|---|---|
| `channels` | list[string] \| null |

### NursingRecordIn

| Field | Type |
|---|---|
| `note_type` | string |
| `note` | string |
| `bp_systolic` | integer \| null |
| `bp_diastolic` | integer \| null |
| `pulse` | integer \| null |
| `respiratory_rate` | integer \| null |
| `temperature_c` | number \| null |
| `spo2` | integer \| null |

### NursingRecordOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `admission_id`* | string(uuid) |
| `note_type`* | string |
| `note`* | string |
| `bp_systolic`* | integer \| null |
| `bp_diastolic`* | integer \| null |
| `pulse`* | integer \| null |
| `respiratory_rate`* | integer \| null |
| `temperature_c`* | number \| null |
| `spo2`* | integer \| null |
| `recorded_at`* | string(date-time) |
| `recorded_by`* | string(uuid) \| null |

### OcrAcceptIn

| Field | Type |
|---|---|
| `reviewed_text`* | string |
| `compared_with_original`* | boolean |

### OcrDiscardIn

| Field | Type |
|---|---|
| `reason`* | string |

### OcrExtractionOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `encounter_id`* | string(uuid) \| null |
| `title`* | string |
| `languages`* | list[string] |
| `status`* | string (pending_review, accepted, discarded) |
| `engine`* | string |
| `mean_confidence`* | number \| null |
| `word_count`* | integer |
| `draft_text`* | string |
| `low_confidence_words`* | list[string] |
| `reviewed_text`* | string \| null |
| `image_sha256`* | string |
| `image_bytes`* | integer |
| `edit_ratio`* | number \| null |
| `discard_reason`* | string |
| `created_by`* | string(uuid) \| null |
| `reviewed_by`* | string(uuid) \| null |
| `reviewed_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |

### OcrIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `encounter_id` | string(uuid) \| null |
| `title`* | string |
| `languages`* | list[string] |
| `image_base64`* | string |

### OffboardingIn

| Field | Type |
|---|---|
| `password`* | string |
| `reason`* | string |

### OnboardingOut

| Field | Type |
|---|---|
| `completed`* | boolean |
| `steps`* | list[OnboardingStepOut] |

### OnboardingStepOut

| Field | Type |
|---|---|
| `key`* | string |
| `done`* | boolean |

### OptOutIn

| Field | Type |
|---|---|
| `channels` | list[string] \| null |
| `source` | string (registration_form, patient_request, patient_reply, staff_update) |

### OrderCreated

| Field | Type |
|---|---|
| `order`* | OrderOut |
| `checkout`* | CheckoutParams |

### OrderIn

| Field | Type |
|---|---|
| `kind`* | string (subscription, ai_credits) |
| `plan_code` | string \| null |
| `billing_cycle` | string \| null |
| `pack_code` | string \| null |

### OrderOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `kind`* | string |
| `description`* | string |
| `billing_cycle`* | string \| null |
| `credits`* | integer \| null |
| `amount_paise`* | integer |
| `tax_paise`* | integer |
| `total_paise`* | integer |
| `currency`* | string |
| `provider`* | string |
| `provider_order_id`* | string |
| `status`* | string |
| `failure_reason`* | string \| null |
| `created_at`* | string(date-time) |
| `paid_at`* | string(date-time) \| null |

### OrgSettings

| Field | Type |
|---|---|
| `version` | integer |
| `prescription` | PrescriptionSettings |
| `billing` | BillingSettings |
| `schedule` | ScheduleSettings |

### OrgSettingsOut

| Field | Type |
|---|---|
| `schema_version`* | integer |
| `settings`* | OrgSettings |
| `updated_at`* | string(date-time) \| null |

### OrgSettingsPatch

| Field | Type |
|---|---|
| `prescription` | PrescriptionSettings \| null |
| `billing` | BillingSettings \| null |
| `schedule` | ScheduleSettings \| null |

### OrganizationOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `slug`* | string |
| `status`* | string |

### OrganizationProfileIn

| Field | Type |
|---|---|
| `name` | string \| null |
| `legal_name` | string \| null |
| `address_line1` | string \| null |
| `address_line2` | string \| null |
| `city` | string \| null |
| `state` | string \| null |
| `pincode` | string \| null |
| `phone` | string \| null |
| `email` | string(email) \| null |
| `gstin` | string \| null |
| `registration_number` | string \| null |
| `letterhead_note` | string \| null |
| `default_language` | string \| null |
| `timezone` | string \| null |
| `mfa_required_roles` | list[string] \| null |

### OrganizationProfileOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `slug`* | string |
| `status`* | string |
| `legal_name`* | string \| null |
| `address_line1`* | string \| null |
| `address_line2`* | string \| null |
| `city`* | string \| null |
| `state`* | string \| null |
| `pincode`* | string \| null |
| `phone`* | string \| null |
| `email`* | string \| null |
| `gstin`* | string \| null |
| `registration_number`* | string \| null |
| `letterhead_note`* | string \| null |
| `default_language`* | string |
| `timezone`* | string |
| `mfa_required_roles`* | list[string] |
| `offboarding_requested_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |

### OtBookingIn

| Field | Type |
|---|---|
| `room_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `admission_id` | string(uuid) \| null |
| `procedure_name`* | string |
| `surgeon_user_id` | string(uuid) \| null |
| `surgeon_name` | string |
| `anaesthetist_name` | string |
| `anaesthesia_type` | string |
| `scheduled_start`* | string(date-time) |
| `scheduled_end`* | string(date-time) |
| `notes` | string |

### OtBookingOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `room_id`* | string(uuid) |
| `room_code` | string |
| `patient_id`* | string(uuid) |
| `patient_name` | string |
| `patient_uhid` | string |
| `admission_id`* | string(uuid) \| null |
| `procedure_name`* | string |
| `surgeon_user_id`* | string(uuid) \| null |
| `surgeon_name`* | string |
| `anaesthetist_name`* | string |
| `anaesthesia_type`* | string |
| `scheduled_start`* | string(date-time) |
| `scheduled_end`* | string(date-time) |
| `actual_start`* | string(date-time) \| null |
| `actual_end`* | string(date-time) \| null |
| `status`* | string |
| `cancel_reason`* | string |
| `notes`* | string |
| `checklists` | list[OtChecklistOut] |
| `op_notes` | list[OtNoteOut] |
| `next_checklist` | string \| null |

### OtCancelIn

| Field | Type |
|---|---|
| `reason`* | string |

### OtChecklistIn

| Field | Type |
|---|---|
| `phase`* | string |
| `items`* | dict[str, boolean] |
| `note` | string |

### OtChecklistOut

| Field | Type |
|---|---|
| `phase`* | string |
| `items`* | object |
| `note`* | string |
| `completed_by`* | string(uuid) \| null |
| `completed_at`* | string(date-time) |

### OtNoteIn

| Field | Type |
|---|---|
| `note_type`* | string |
| `text`* | string |

### OtNoteOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `note_type`* | string |
| `text`* | string |
| `created_by`* | string(uuid) \| null |
| `created_at`* | string(date-time) |

### OtRoomIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `code`* | string |
| `name`* | string |

### OtRoomOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `code`* | string |
| `name`* | string |
| `is_active`* | boolean |

### OutboxMessageOut

| Field | Type |
|---|---|
| `id`* | integer |
| `channel`* | string |
| `to`* | string |
| `subject`* | string |
| `body`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |

### POIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `supplier_id`* | string(uuid) |
| `expected_date` | string(date) \| null |
| `notes` | string |
| `items`* | list[POItemIn] |

### POItemIn

| Field | Type |
|---|---|
| `drug_id`* | string(uuid) |
| `quantity`* | integer |
| `rate` | number |
| `gst_rate` | number |

### POItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `drug_id`* | string(uuid) |
| `generic_name` | string |
| `quantity`* | integer |
| `rate`* | number |
| `gst_rate`* | number |
| `received_quantity`* | integer |

### POOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `supplier_id`* | string(uuid) |
| `supplier_name` | string |
| `po_number`* | string |
| `status`* | string |
| `expected_date`* | string(date) \| null |
| `notes`* | string |
| `estimated_total`* | number |
| `created_at`* | string(date-time) |
| `items` | list[POItemOut] |

### PackageIn

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |
| `price`* | number |
| `gst_rate` | number |
| `covered_categories` | list[string] |
| `notes` | string |
| `is_active` | boolean |

### PackageOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `code`* | string |
| `name`* | string |
| `price`* | number |
| `gst_rate`* | number |
| `covered_categories`* | list[string] |
| `notes`* | string |
| `is_active`* | boolean |

### Page

| Field | Type |
|---|---|
| `items`* | list[-] |
| `total`* | integer |
| `limit`* | integer |
| `offset`* | integer |

### PageOut

| Field | Type |
|---|---|
| `items`* | list[-] |
| `total`* | integer |
| `limit`* | integer |
| `offset`* | integer |

### PasswordChangeIn

| Field | Type |
|---|---|
| `current_password`* | string |
| `new_password`* | string |

### PasswordForgotIn

| Field | Type |
|---|---|
| `email`* | string(email) |

### PasswordResetIn

| Field | Type |
|---|---|
| `token`* | string |
| `new_password`* | string |

### PatientCommsOut

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `preferred_language`* | string \| null |
| `email`* | string \| null |
| `phone_masked`* | string \| null |
| `consents`* | list[ConsentOut] |
| `history`* | list[ConsentEventOut] |

### PatientIn

| Field | Type |
|---|---|
| `full_name`* | string |
| `gender`* | string |
| `date_of_birth` | string(date-time) \| null |
| `dob_estimated` | boolean |
| `phone` | string \| null |
| `address` | string |
| `blood_group` | string \| null |
| `allergies` | string |
| `allow_duplicates` | boolean |

### PatientMergeIn

| Field | Type |
|---|---|
| `target_patient_id`* | string(uuid) |

### PatientOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `uhid`* | string |
| `full_name`* | string |
| `gender`* | string |
| `date_of_birth`* | string(date-time) \| null |
| `dob_estimated`* | boolean |
| `phone`* | string \| null |
| `address`* | string |
| `blood_group`* | string \| null |
| `allergies`* | string |
| `status`* | string |
| `merged_into_id`* | string(uuid) \| null |
| `created_at`* | string(date-time) |
| `version` | integer |

### PatientUpdateIn

| Field | Type |
|---|---|
| `full_name` | string \| null |
| `gender` | string \| null |
| `date_of_birth` | string(date-time) \| null |
| `dob_estimated` | boolean \| null |
| `phone` | string \| null |
| `address` | string \| null |
| `blood_group` | string \| null |
| `allergies` | string \| null |
| `status` | string \| null |

### PayerIn

| Field | Type |
|---|---|
| `name`* | string |
| `kind`* | string |
| `contact` | string |

### PayerOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `kind`* | string |
| `contact`* | string |
| `is_active`* | boolean |

### PaymentIn

| Field | Type |
|---|---|
| `amount`* | number |
| `method` | string |
| `gateway` | string |

### PaymentResult

| Field | Type |
|---|---|
| `outcome`* | string |
| `order`* | OrderOut |

### PharmacySettingsIn

| Field | Type |
|---|---|
| `default_margin_pct` | number |
| `max_discount_pct` | number |
| `round_to_rupee` | boolean |
| `require_rx_for_scheduled` | boolean |

### PharmacySettingsOut

| Field | Type |
|---|---|
| `default_margin_pct` | number |
| `max_discount_pct` | number |
| `round_to_rupee` | boolean |
| `require_rx_for_scheduled` | boolean |
| `configured` | boolean |

### PlaceholderCatalog

| Field | Type |
|---|---|
| `allowed`* | dict[str, string] |
| `disallowed`* | list[string] |
| `sample_values`* | dict[str, string] |
| `rule`* | string |

### PlanFeaturesIn

| Field | Type |
|---|---|
| `features`* | list[string] |

### PlanLimitsIn

| Field | Type |
|---|---|
| `limits`* | dict[str, integer \| null] |

### PlanOut

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |
| `description`* | string |
| `tier`* | integer |
| `price_monthly_paise`* | integer \| null |
| `price_annual_paise`* | integer \| null |
| `currency`* | string |
| `trial_days`* | integer |
| `features`* | list[string] |
| `limits`* | dict[str, integer \| null] |
| `is_active` | boolean \| null |
| `is_public` | boolean \| null |

### PlanUpdateIn

| Field | Type |
|---|---|
| `name` | string \| null |
| `description` | string \| null |
| `price_monthly_paise` | integer \| null |
| `price_annual_paise` | integer \| null |
| `trial_days` | integer \| null |
| `is_active` | boolean \| null |
| `is_public` | boolean \| null |

### PlatformOverviewOut

| Field | Type |
|---|---|
| `tenants_by_status`* | dict[str, integer] |
| `tenants_by_plan`* | dict[str, integer] |
| `trials_expiring_7d`* | integer |
| `open_tickets`* | integer |
| `mrr_paise`* | integer |
| `unpriced_active_subscriptions`* | integer |

### PlatformSubscriptionIn

| Field | Type |
|---|---|
| `plan_code`* | string |
| `status`* | string (trialing, active, past_due, read_only, suspended, cancelled) |
| `billing_cycle` | string (monthly, annual) |
| `trial_ends_at` | string(date-time) \| null |
| `current_period_end` | string(date-time) \| null |
| `limit_overrides` | dict[str, integer \| null] \| null |
| `feature_overrides` | dict[str, boolean] \| null |
| `reason`* | string |

### PlatformSupportMessageIn

| Field | Type |
|---|---|
| `body`* | string |
| `internal` | boolean |

### PlatformTenantDetailOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `slug`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |
| `plan_code`* | string \| null |
| `subscription_status`* | string \| null |
| `effective_status`* | string \| null |
| `trial_ends_at`* | string(date-time) \| null |
| `users`* | integer |
| `branches`* | integer |
| `beds`* | integer |
| `patients`* | integer |
| `offboarding_requested_at`* | string(date-time) \| null |
| `subscription`* | SubscriptionOut \| null |
| `limit_overrides` | dict[str, integer \| null] |
| `feature_overrides` | dict[str, boolean] |
| `events`* | list[SubscriptionEventOut] |

### PlatformTenantOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `slug`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |
| `plan_code`* | string \| null |
| `subscription_status`* | string \| null |
| `effective_status`* | string \| null |
| `trial_ends_at`* | string(date-time) \| null |
| `users`* | integer |
| `branches`* | integer |
| `beds`* | integer |
| `patients`* | integer |
| `offboarding_requested_at`* | string(date-time) \| null |

### PlatformTenantUpdateIn

| Field | Type |
|---|---|
| `status`* | string (active, suspended) |
| `reason`* | string |

### PlatformTicketUpdateIn

| Field | Type |
|---|---|
| `status` | string \| null |
| `priority` | string \| null |

### PolicyIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `payer_id`* | string(uuid) |
| `policy_number`* | string |
| `member_id` | string |
| `holder_name` | string |
| `valid_from` | string(date) \| null |
| `valid_to` | string(date) \| null |
| `sum_insured` | number \| null |

### PolicyOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `payer_id`* | string(uuid) |
| `payer_name` | string |
| `policy_number`* | string |
| `member_id`* | string |
| `holder_name`* | string |
| `valid_from`* | string(date) \| null |
| `valid_to`* | string(date) \| null |
| `sum_insured`* | number \| null |
| `is_active`* | boolean |

### PortalAppointmentOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `branch_name`* | string |
| `starts_at`* | string(date-time) |
| `ends_at`* | string(date-time) |
| `status`* | string |
| `reason`* | string |
| `booked_online`* | boolean |

### PortalBookIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `starts_at`* | string(date-time) |
| `reason` | string |

### PortalBranchOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `address` | string \| null |
| `phone` | string \| null |

### PortalDocOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `doc_number`* | string |
| `kind`* | string |
| `signed_at`* | string(date-time) \| null |
| `signer_name`* | string |
| `content`* | object |

### PortalInvoiceOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `invoice_number`* | string |
| `invoice_kind`* | string |
| `issued_at`* | string(date-time) \| null |
| `total`* | number |
| `amount_paid`* | number |
| `balance`* | number |
| `status`* | string |

### PortalLabOut

| Field | Type |
|---|---|
| `order_id`* | string(uuid) |
| `test_name`* | string |
| `value`* | string |
| `unit`* | string |
| `reference_range`* | string |
| `flag`* | string |
| `released_at`* | string(date-time) \| null |

### PortalMeOut

| Field | Type |
|---|---|
| `organization_name`* | string |
| `phone_masked`* | string |
| `patients`* | list[PortalPatientOut] |
| `branches`* | list[PortalBranchOut] |

### PortalOrgOut

| Field | Type |
|---|---|
| `slug`* | string |
| `name`* | string |

### PortalOtpOut

| Field | Type |
|---|---|
| `sent` | boolean |
| `expires_in`* | integer |
| `message` | string |

### PortalPatientOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `uhid`* | string |
| `full_name`* | string |
| `gender`* | string |
| `date_of_birth`* | string(date) \| null |

### PortalPhoneIn

| Field | Type |
|---|---|
| `phone`* | string |

### PortalRxItemOut

| Field | Type |
|---|---|
| `drug`* | string |
| `dose`* | string |
| `route`* | string |
| `frequency`* | string |
| `duration_days`* | integer |
| `instructions`* | string |

### PortalRxOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `signed_at`* | string(date-time) \| null |
| `prescriber_name`* | string |
| `diagnosis_text`* | string |
| `advice`* | string |
| `follow_up`* | string |
| `items`* | list[PortalRxItemOut] |

### PortalSlotOut

| Field | Type |
|---|---|
| `starts_at`* | string(date-time) |
| `ends_at`* | string(date-time) |
| `available`* | boolean |

### PortalTokenOut

| Field | Type |
|---|---|
| `token`* | string |
| `expires_at`* | string(date-time) |

### PortalVerifyIn

| Field | Type |
|---|---|
| `phone`* | string |
| `code`* | string |

### PostLabIn

| Field | Type |
|---|---|
| `lab_order_id`* | string(uuid) |

### PostPharmacyIn

| Field | Type |
|---|---|
| `dispense_id`* | string(uuid) |

### PostResultOut

| Field | Type |
|---|---|
| `posted`* | list[ChargeOut] |
| `skipped`* | integer |

### PreferencesIn

| Field | Type |
|---|---|
| `preferred_language` | string \| null |
| `email` | string(email) \| null |

### PrescriberOut

| Field | Type |
|---|---|
| `user_id`* | string(uuid) |
| `full_name`* | string |
| `registration_number` | string \| null |

### PrescriptionDetailOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `encounter_id`* | string(uuid) \| null |
| `patient_id`* | string(uuid) |
| `prescriber_user_id`* | string(uuid) \| null |
| `status`* | string |
| `version`* | integer |
| `supersedes_id`* | string(uuid) \| null |
| `diagnosis_text`* | string |
| `advice`* | string |
| `follow_up`* | string |
| `allergy_acknowledged`* | boolean |
| `signed_at`* | string(date-time) \| null |
| `amendment_reason`* | string |
| `created_at`* | string(date-time) |
| `items` | list[RxItemOut] |
| `prescriber` | PrescriberOut \| null |

### PrescriptionIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `encounter_id` | string(uuid) \| null |
| `diagnosis_text` | string |
| `advice` | string |
| `follow_up` | string |
| `items`* | list[RxItemIn] |

### PrescriptionSettings

| Field | Type |
|---|---|
| `header_text` | string |
| `footer_text` | string |
| `show_registration_number` | boolean |
| `paper_size` | string (A4, A5) |
| `language` | string (en, mr, hi, trilingual) |

### PreviewIn

| Field | Type |
|---|---|
| `channel` | string (email, sms, whatsapp) |
| `body`* | string |
| `subject` | string |

### PreviewOut

| Field | Type |
|---|---|
| `body`* | string |
| `subject`* | string |
| `errors`* | list[string] |
| `characters`* | integer |
| `sms_segments`* | integer |
| `sample_values`* | dict[str, string] |

### PrinterDefaultsOut

| Field | Type |
|---|---|
| `prescription`* | PrinterProfileOut \| null |
| `receipt`* | PrinterProfileOut \| null |
| `lab_report`* | PrinterProfileOut \| null |

### PrinterProfileIn

| Field | Type |
|---|---|
| `name`* | string |
| `kind`* | string (a4, a5, thermal_80mm, thermal_58mm) |
| `default_for` | list[string] |
| `margin_top_mm` | number \| string |
| `margin_right_mm` | number \| string |
| `margin_bottom_mm` | number \| string |
| `margin_left_mm` | number \| string |
| `font_scale` | number \| string |
| `notes` | string |

### PrinterProfileOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `kind`* | string |
| `default_for`* | list[string] |
| `margin_top_mm`* | string |
| `margin_right_mm`* | string |
| `margin_bottom_mm`* | string |
| `margin_left_mm`* | string |
| `font_scale`* | string |
| `notes`* | string |
| `created_at`* | string(date-time) |
| `updated_at`* | string(date-time) |

### PrinterProfileUpdateIn

| Field | Type |
|---|---|
| `name` | string \| null |
| `kind` | string \| null |
| `default_for` | list[string] \| null |
| `margin_top_mm` | number \| string \| null |
| `margin_right_mm` | number \| string \| null |
| `margin_bottom_mm` | number \| string \| null |
| `margin_left_mm` | number \| string \| null |
| `font_scale` | number \| string \| null |
| `notes` | string \| null |

### ProductIn

| Field | Type |
|---|---|
| `hsn_code` | string |
| `gst_rate` | number |
| `margin_pct` | number \| null |
| `reorder_level` | integer |
| `barcode` | string |
| `schedule` | string |
| `pack_label` | string |
| `is_active` | boolean |

### ProductOut

| Field | Type |
|---|---|
| `drug_id`* | string(uuid) |
| `generic_name`* | string |
| `hsn_code` | string |
| `gst_rate` | number |
| `margin_pct` | number \| null |
| `reorder_level` | integer |
| `barcode` | string |
| `schedule` | string |
| `pack_label` | string |
| `is_active` | boolean |
| `configured` | boolean |
| `on_hand` | integer |

### ProfileUpdateIn

| Field | Type |
|---|---|
| `full_name` | string \| null |
| `registration_number` | string \| null |

### ProfitOut

| Field | Type |
|---|---|
| `date_from`* | string(date) |
| `date_to`* | string(date) |
| `streams`* | list[ProfitStream] |
| `revenue_net`* | number |
| `pharmacy_cost_of_goods`* | number |
| `gross_profit`* | number |
| `expenses`* | number |
| `expense_by_category`* | list[object] |
| `net_profit`* | number |
| `basis`* | string |

### ProfitStream

| Field | Type |
|---|---|
| `stream`* | string |
| `collected`* | number |
| `refunded`* | number |
| `net`* | number |

### ProposalDecisionIn

| Field | Type |
|---|---|
| `note` | string |

### ProposalOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `agent`* | string |
| `kind`* | string |
| `status`* | string |
| `branch_id`* | string(uuid) \| null |
| `title`* | string |
| `payload`* | object |
| `rationale`* | string |
| `evidence`* | list[-] |
| `args_sha256`* | string |
| `created_by`* | string(uuid) \| null |
| `created_at`* | string(date-time) |
| `expires_at`* | string(date-time) |
| `decided_by`* | string(uuid) \| null |
| `decided_at`* | string(date-time) \| null |
| `decision_note`* | string |
| `executed_at`* | string(date-time) \| null |
| `result`* | object \| null |
| `approve_requires` | list[string] |
| `executable` | boolean |

### QueueDisplayOut

| Field | Type |
|---|---|
| `branch_name`* | string |
| `service_date`* | string(date) |
| `now_serving`* | list[QueueDisplayRow] |
| `waiting`* | list[QueueDisplayRow] |
| `waiting_count`* | integer |
| `generated_at`* | string(date-time) |

### QueueDisplayRow

| Field | Type |
|---|---|
| `token_number`* | integer |
| `status`* | string |
| `doctor_name`* | string |
| `patient_initials`* | string |

### QueueEntryOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `appointment_id`* | string(uuid) \| null |
| `service_date`* | string(date-time) |
| `token_number`* | integer |
| `status`* | string |
| `priority`* | string |
| `doctor_user_id`* | string(uuid) \| null |
| `called_at`* | string(date-time) \| null |
| `started_at`* | string(date-time) \| null |
| `completed_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |

### QueueJoinIn

| Field | Type |
|---|---|
| `patient_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `appointment_id` | string(uuid) \| null |
| `priority` | string |

### QueueStatusIn

| Field | Type |
|---|---|
| `doctor_user_id` | string(uuid) \| null |

### ReadingIn

| Field | Type |
|---|---|
| `capture_id`* | string(uuid) |
| `device_id`* | string(uuid) |
| `ble_address`* | string |
| `encounter_id`* | string(uuid) |
| `characteristic`* | string (2a35, 2a5e, 2a5f, 2a18, 2a1c, 2a9d) |
| `raw_hex`* | string |
| `source`* | string (ble, simulator) |
| `captured_at`* | string(date-time) |
| `app_version` | string |
| `client_parsed` | object \| null |

### ReadingOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `device_id`* | string(uuid) |
| `device_label`* | string |
| `device_is_simulator`* | boolean |
| `patient_id`* | string(uuid) |
| `encounter_id`* | string(uuid) |
| `capture_id`* | string(uuid) |
| `kind`* | string |
| `characteristic`* | string |
| `values`* | object |
| `exact`* | object |
| `unit`* | string |
| `flags`* | list[string] |
| `raw_hex`* | string |
| `raw_sha256`* | string |
| `source`* | string |
| `device_time`* | string(date-time) \| null |
| `captured_at`* | string(date-time) |
| `received_at`* | string(date-time) |
| `clock_skew`* | boolean |
| `captured_by`* | string(uuid) \| null |
| `app_version`* | string |
| `status`* | string (pending_review, accepted, rejected) |
| `decision`* | DecisionOut \| null |

### ReceiptOut

| Field | Type |
|---|---|
| `invoice`* | app__schemas__InvoiceOut |
| `items` | list[InvoiceItemOut] |
| `payments` | list[app__schemas__PaymentOut] |
| `refunds` | list[app__schemas__RefundOut] |
| `ledger` | list[LedgerEntryOut] |
| `balance_due`* | number |
| `org_name`* | string |
| `branch_name`* | string |
| `patient_name`* | string |
| `patient_uhid`* | string |

### ReceiveStockIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `drug_id`* | string(uuid) |
| `batch_number`* | string |
| `expiry_date`* | string(date) |
| `quantity`* | integer |
| `unit_cost` | number |
| `supplier` | string |

### ReconciliationOut

| Field | Type |
|---|---|
| `checked_at`* | string(date-time) |
| `issues`* | list[object] |

### RecoveryCodesOut

| Field | Type |
|---|---|
| `recovery_codes`* | list[string] |

### RefreshIn

| Field | Type |
|---|---|
| `refresh_token`* | string |

### RefundDecisionIn

| Field | Type |
|---|---|
| `approve`* | boolean |
| `note` | string |

### RegisterIn

| Field | Type |
|---|---|
| `organization_name`* | string |
| `organization_slug`* | string |
| `full_name`* | string |
| `email`* | string(email) |
| `password`* | string |
| `plan_code` | string \| null |

### RejectIn

| Field | Type |
|---|---|
| `surface`* | string (web, android) |
| `reason`* | string |

### RejectSpecimenIn

| Field | Type |
|---|---|
| `reason`* | string |

### ReminderRunIn

| Field | Type |
|---|---|
| `hours_ahead` | integer \| null |
| `include_follow_ups` | boolean |

### ReminderRunOut

| Field | Type |
|---|---|
| `window_start`* | string(date-time) |
| `window_end`* | string(date-time) |
| `channels`* | list[string] |
| `quiet_hours`* | boolean |
| `appointments`* | integer |
| `follow_ups`* | integer |
| `sent`* | integer |
| `by_status`* | dict[str, integer] |
| `mock_notice`* | string |

### ReorderDraftOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `proposal_id`* | string(uuid) \| null |
| `lines`* | list[-] |
| `status`* | string |
| `created_at`* | string(date-time) |

### ReportSummaryOut

| Field | Type |
|---|---|
| `from_date`* | string(date) |
| `to_date`* | string(date) |
| `ipd`* | IpdReport |
| `finance`* | FinanceReport |
| `inventory`* | InventoryReport |

### ReturnIn

| Field | Type |
|---|---|
| `items`* | list[ReturnItemIn] |
| `reason`* | string |

### ReturnItemIn

| Field | Type |
|---|---|
| `invoice_item_id`* | string(uuid) |
| `quantity`* | integer |
| `restock` | boolean |

### RxItemIn

| Field | Type |
|---|---|
| `drug_id`* | string(uuid) |
| `dose`* | string |
| `route` | string |
| `frequency`* | string |
| `duration_days`* | integer |
| `quantity` | string |
| `instructions` | string |
| `dispense_quantity` | integer \| null |

### RxItemOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `prescription_id`* | string(uuid) |
| `drug_id`* | string(uuid) |
| `dose`* | string |
| `route`* | string |
| `frequency`* | string |
| `duration_days`* | integer |
| `quantity`* | string |
| `instructions`* | string |
| `seq`* | integer |
| `dispense_quantity` | integer \| null |
| `drug_name` | string |
| `generic_name` | string |
| `strength` | string |

### RxWarning

| Field | Type |
|---|---|
| `kind`* | string |
| `message`* | string |
| `drug_ids` | list[string(uuid)] |

### RxWarningsOut

| Field | Type |
|---|---|
| `warnings` | list[RxWarning] |
| `blocking` | boolean |

### SaleIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `prescription_id` | string(uuid) \| null |
| `patient_id` | string(uuid) \| null |
| `customer_name` | string |
| `items`* | list[SaleItemIn] |
| `discount` | number |
| `payments` | list[SalePaymentIn] |
| `notes` | string |

### SaleItemIn

| Field | Type |
|---|---|
| `drug_id`* | string(uuid) |
| `quantity`* | integer |
| `batch_id` | string(uuid) \| null |

### SaleLineOut

| Field | Type |
|---|---|
| `invoice_item_id`* | string(uuid) |
| `drug_id`* | string(uuid) \| null |
| `generic_name`* | string |
| `batch_id`* | string(uuid) \| null |
| `batch_number`* | string |
| `expiry_date`* | string(date) \| null |
| `hsn_code`* | string |
| `quantity`* | integer |
| `returned_quantity`* | integer |
| `mrp`* | number |
| `unit_price`* | number |
| `gst_rate`* | number |
| `taxable`* | number |
| `cgst`* | number |
| `sgst`* | number |
| `line_total`* | number |
| `schedule`* | string |

### SaleOut

| Field | Type |
|---|---|
| `invoice`* | InvoiceDetailOut |
| `lines` | list[SaleLineOut] |
| `credit_notes` | list[CreditNoteOut] |
| `patient_name` | string |
| `patient_uhid` | string |
| `prescription_id` | string(uuid) \| null |
| `balance_due` | number |
| `gst_summary` | list[object] |

### SalePaymentIn

| Field | Type |
|---|---|
| `method`* | string |
| `amount`* | number |

### ScheduleSettings

| Field | Type |
|---|---|
| `slot_minutes` | integer |
| `max_per_slot` | integer |
| `online_booking_enabled` | boolean |

### ScribeAcceptIn

| Field | Type |
|---|---|
| `chief_complaint` | string |
| `history` | string |
| `examination` | string |
| `assessment` | string |
| `plan` | string |
| `reviewed`* | boolean |

### ScribeConsentIn

| Field | Type |
|---|---|
| `patient_verbal_consent`* | boolean |
| `notice_language` | string (en, mr, hi) |

### ScribeSessionIn

| Field | Type |
|---|---|
| `encounter_id`* | string(uuid) |
| `consent`* | ScribeConsentIn |

### ScribeSessionOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `encounter_id`* | string(uuid) |
| `patient_id`* | string(uuid) |
| `clinician_id`* | string(uuid) |
| `consent_id`* | string(uuid) |
| `consent_given_at`* | string(date-time) |
| `consent_obtained_by`* | string(uuid) |
| `status`* | string |
| `transcriber`* | string |
| `transcriber_label`* | string |
| `segments` | list[object] |
| `draft` | object \| null |
| `draft_valid` | boolean \| null |
| `validation_problems` | list[string] |
| `prefill` | object \| null |
| `inference`* | string |
| `provider`* | string |
| `model`* | string |
| `audio_stored`* | boolean |
| `audio_retention`* | string |
| `accepted_by` | string(uuid) \| null |
| `accepted_at` | string(date-time) \| null |
| `accepted_fields` | list[string] |
| `disclaimer`* | string |

### ScribeTranscriptIn

| Field | Type |
|---|---|
| `transcript` | string \| null |
| `audio` | AudioMetaIn \| null |

### SendResultOut

| Field | Type |
|---|---|
| `results`* | list[dict[str, string \| integer \| null]] |
| `mock_notice`* | string |

### SessionOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `created_at`* | string(date-time) |
| `expires_at`* | string(date-time) |
| `user_agent`* | string \| null |
| `ip_address`* | string \| null |
| `current`* | boolean |

### SettleIn

| Field | Type |
|---|---|
| `payments` | list[DepositIn] |
| `notes` | string |

### SignRxIn

| Field | Type |
|---|---|
| `acknowledge_allergies` | boolean |

### SimulateIn

| Field | Type |
|---|---|
| `outcome` | string (success, failure) |

### SlotOut

| Field | Type |
|---|---|
| `starts_at`* | string(date-time) |
| `ends_at`* | string(date-time) |
| `booked`* | integer |
| `available`* | boolean |

### SlotsOut

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `date`* | string(date) |
| `provider_user_id`* | string(uuid) \| null |
| `configured`* | boolean |
| `slot_minutes`* | integer |
| `max_per_slot`* | integer |
| `slots`* | list[SlotOut] |

### StaffTaskOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) \| null |
| `proposal_id`* | string(uuid) \| null |
| `kind`* | string |
| `title`* | string |
| `subject_type`* | string \| null |
| `subject_id`* | string(uuid) \| null |
| `due_date`* | string(date) \| null |
| `priority`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |

### StockAlertOut

| Field | Type |
|---|---|
| `expiring_soon` | list[StockBatchOut] |
| `expired` | list[StockBatchOut] |
| `low_stock` | list[object] |

### StockBatchOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `drug_id`* | string(uuid) |
| `generic_name` | string |
| `batch_number`* | string |
| `expiry_date`* | string(date) |
| `quantity_received`* | integer |
| `quantity_on_hand`* | integer |
| `unit_cost`* | number |
| `supplier`* | string |
| `status`* | string |
| `received_at`* | string(date-time) |

### StockMovementOut

| Field | Type |
|---|---|
| `id`* | integer |
| `batch_id`* | string(uuid) |
| `movement_type`* | string |
| `direction`* | string |
| `quantity`* | integer |
| `dispense_id`* | string(uuid) \| null |
| `reason`* | string |
| `created_at`* | string(date-time) |

### SubscriptionEventOut

| Field | Type |
|---|---|
| `id`* | integer |
| `from_plan`* | string \| null |
| `to_plan`* | string \| null |
| `from_status`* | string \| null |
| `to_status`* | string \| null |
| `reason`* | string |
| `actor_name`* | string \| null |
| `created_at`* | string(date-time) |

### SubscriptionOut

| Field | Type |
|---|---|
| `plan`* | PlanOut |
| `status`* | string |
| `effective_status`* | string |
| `billing_cycle`* | string |
| `trial_ends_at`* | string(date-time) \| null |
| `current_period_end`* | string(date-time) \| null |
| `read_only_reason`* | string \| null |
| `features`* | list[string] |
| `usage`* | dict[str, UsageOut] |

### SupplierIn

| Field | Type |
|---|---|
| `name`* | string |
| `gstin` | string |
| `drug_licence_no` | string |
| `phone` | string |
| `email` | string |
| `address` | string |

### SupplierOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `name`* | string |
| `gstin`* | string |
| `drug_licence_no`* | string |
| `phone`* | string |
| `email`* | string |
| `address`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |

### SupplierUpdateIn

| Field | Type |
|---|---|
| `gstin` | string \| null |
| `drug_licence_no` | string \| null |
| `phone` | string \| null |
| `email` | string \| null |
| `address` | string \| null |
| `status` | string \| null |

### SupportMessageIn

| Field | Type |
|---|---|
| `body`* | string |

### SupportMessageOut

| Field | Type |
|---|---|
| `id`* | integer |
| `author_name`* | string \| null |
| `author_side`* | string |
| `body`* | string |
| `internal` | boolean |
| `created_at`* | string(date-time) |

### SupportTicketDetailOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `number`* | string |
| `subject`* | string |
| `category`* | string |
| `priority`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |
| `updated_at`* | string(date-time) |
| `created_by_name` | string \| null |
| `organization_name` | string \| null |
| `messages`* | list[SupportMessageOut] |

### SupportTicketIn

| Field | Type |
|---|---|
| `subject`* | string |
| `category`* | string (technical, billing, account, feature_request, data_request, other) |
| `priority` | string (low, normal, high, urgent) |
| `body`* | string |

### SupportTicketOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `number`* | string |
| `subject`* | string |
| `category`* | string |
| `priority`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |
| `updated_at`* | string(date-time) |
| `created_by_name` | string \| null |
| `organization_name` | string \| null |

### TariffIn

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |
| `category`* | string |
| `unit` | string |
| `rate`* | number |
| `gst_rate` | number |
| `sac_code` | string |
| `lab_test_id` | string(uuid) \| null |
| `is_active` | boolean |

### TariffOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `code`* | string |
| `name`* | string |
| `category`* | string |
| `unit`* | string |
| `rate`* | number |
| `gst_rate`* | number |
| `sac_code`* | string |
| `lab_test_id`* | string(uuid) \| null |
| `is_active`* | boolean |

### TariffPatch

| Field | Type |
|---|---|
| `name` | string \| null |
| `rate` | number \| null |
| `gst_rate` | number \| null |
| `sac_code` | string \| null |
| `is_active` | boolean \| null |

### TemplateIn

| Field | Type |
|---|---|
| `channel`* | string (email, sms, whatsapp) |
| `purpose`* | string (appointment_reminder, follow_up, missed_appointment, generic) |
| `language`* | string (en, mr, hi) |
| `name`* | string |
| `subject` | string |
| `body`* | string |
| `dlt_template_id` | string \| null |
| `whatsapp_template_name` | string \| null |
| `is_active` | boolean |

### TemplateOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `channel`* | string |
| `purpose`* | string |
| `language`* | string |
| `name`* | string |
| `subject`* | string |
| `body`* | string |
| `dlt_template_id`* | string \| null |
| `whatsapp_template_name`* | string \| null |
| `is_active`* | boolean |
| `is_default`* | boolean |
| `placeholders` | list[string] |
| `updated_at`* | string(date-time) |

### TemplateUpdateIn

| Field | Type |
|---|---|
| `name` | string \| null |
| `subject` | string \| null |
| `body` | string \| null |
| `dlt_template_id` | string \| null |
| `whatsapp_template_name` | string \| null |
| `is_active` | boolean \| null |

### TestCount

| Field | Type |
|---|---|
| `code`* | string |
| `name`* | string |
| `count`* | integer |

### TokenPair

| Field | Type |
|---|---|
| `access_token`* | string |
| `refresh_token`* | string |
| `token_type` | string |
| `expires_in`* | integer |

### TotpCodeIn

| Field | Type |
|---|---|
| `code`* | string |

### TotpSetupOut

| Field | Type |
|---|---|
| `secret`* | string |
| `otpauth_uri`* | string |

### TransferIn

| Field | Type |
|---|---|
| `to_bed_id`* | string(uuid) |
| `reason`* | string |

### TripActionIn

| Field | Type |
|---|---|
| `action`* | string |
| `ambulance_id` | string(uuid) \| null |
| `odometer` | integer \| null |
| `er_visit_id` | string(uuid) \| null |
| `reason` | string |
| `notes` | string |

### TripIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `trip_type` | string |
| `patient_id` | string(uuid) \| null |
| `caller_name` | string |
| `caller_phone` | string |
| `pickup_location`* | string |
| `destination` | string |
| `patient_description` | string |

### TripOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `trip_number`* | string |
| `trip_type`* | string |
| `ambulance_id`* | string(uuid) \| null |
| `vehicle_number` | string |
| `patient_id`* | string(uuid) \| null |
| `er_visit_id`* | string(uuid) \| null |
| `caller_name`* | string |
| `caller_phone`* | string |
| `pickup_location`* | string |
| `destination`* | string |
| `patient_description`* | string |
| `status`* | string |
| `requested_at`* | string(date-time) |
| `dispatched_at`* | string(date-time) \| null |
| `arrived_at`* | string(date-time) \| null |
| `completed_at`* | string(date-time) \| null |
| `cancel_reason`* | string |
| `odometer_start`* | integer \| null |
| `odometer_end`* | integer \| null |
| `notes`* | string |

### UsageBreakdownOut

| Field | Type |
|---|---|
| `period`* | string |
| `used_credits`* | integer |
| `limit_credits`* | integer \| null |
| `purchased_balance` | integer |
| `rows`* | list[UsageBreakdownRow] |
| `features`* | object |

### UsageBreakdownRow

| Field | Type |
|---|---|
| `feature`* | string |
| `task`* | string |
| `inference`* | string |
| `requests`* | integer |
| `ok`* | integer |
| `credits`* | integer |

### UsageOut

| Field | Type |
|---|---|
| `limit`* | integer \| null |
| `used`* | integer |

### UserOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `email`* | string(email) |
| `full_name`* | string |
| `status`* | string |
| `registration_number` | string \| null |

### ValidationError

| Field | Type |
|---|---|
| `loc`* | list[string \| integer] |
| `msg`* | string |
| `type`* | string |
| `input` | any |
| `ctx` | object |

### Ventilator

| Field | Type |
|---|---|
| `mode` | string |
| `fio2_pct` | integer \| null |
| `peep_cm_h2o` | integer \| null |
| `tidal_volume_ml` | integer \| null |
| `rate` | integer \| null |

### VerifyIn

| Field | Type |
|---|---|
| `provider_payment_id`* | string |
| `signature`* | string |

### Vitals

| Field | Type |
|---|---|
| `bp_systolic` | integer \| null |
| `bp_diastolic` | integer \| null |
| `pulse` | integer \| null |
| `spo2` | integer \| null |
| `temp_c` | number \| null |
| `resp_rate` | integer \| null |
| `gcs` | integer \| null |
| `pain` | integer \| null |
| `glucose_mg_dl` | integer \| null |

### VitalsIn

| Field | Type |
|---|---|
| `bp_systolic` | integer \| null |
| `bp_diastolic` | integer \| null |
| `pulse` | integer \| null |
| `temperature_c` | number \| null |
| `spo2` | integer \| null |
| `respiratory_rate` | integer \| null |
| `weight_kg` | number \| null |
| `height_cm` | number \| null |
| `blood_glucose_mg_dl` | integer \| null |
| `notes` | string |

### VitalsOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `encounter_id`* | string(uuid) |
| `bp_systolic`* | integer \| null |
| `bp_diastolic`* | integer \| null |
| `pulse`* | integer \| null |
| `temperature_c`* | number \| null |
| `spo2`* | integer \| null |
| `respiratory_rate`* | integer \| null |
| `weight_kg`* | number \| null |
| `height_cm`* | number \| null |
| `blood_glucose_mg_dl` | integer \| null |
| `notes`* | string |
| `recorded_at`* | string(date-time) |
| `device_reading_id` | string(uuid) \| null |

### VoidIn

| Field | Type |
|---|---|
| `reason`* | string |

### WardIn

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `name`* | string |
| `code`* | string |
| `ward_type` | string |

### WardOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `name`* | string |
| `code`* | string |
| `ward_type`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |
| `bed_count` | integer |
| `occupied_count` | integer |
| `available_count` | integer |

### WardRoomIn

| Field | Type |
|---|---|
| `room_tariff_id`* | string(uuid) \| null |

### WizardOut

| Field | Type |
|---|---|
| `steps`* | list[WizardStepOut] |
| `current_step`* | string |
| `finished`* | boolean |
| `finished_at`* | string(date-time) \| null |
| `should_show`* | boolean |
| `progress_percent`* | integer |

### WizardPatchIn

| Field | Type |
|---|---|
| `current_step` | string \| null |
| `finished` | boolean \| null |

### WizardStepIn

| Field | Type |
|---|---|
| `status`* | string (done, skipped, todo) |

### WizardStepOut

| Field | Type |
|---|---|
| `key`* | string |
| `status`* | string (done, skipped, todo) |
| `data_ready`* | boolean |

### WorkingHoursIn

| Field | Type |
|---|---|
| `sessions`* | list[WorkingSessionIn] |

### WorkingHoursOut

| Field | Type |
|---|---|
| `branch_id`* | string(uuid) |
| `sessions`* | list[WorkingSessionOut] |

### WorkingSessionIn

| Field | Type |
|---|---|
| `weekday`* | integer |
| `opens_at`* | string(time) |
| `closes_at`* | string(time) |
| `break_starts_at` | string(time) \| null |
| `break_ends_at` | string(time) \| null |

### WorkingSessionOut

| Field | Type |
|---|---|
| `weekday`* | integer |
| `opens_at`* | string(time) |
| `closes_at`* | string(time) |
| `break_starts_at`* | string(time) \| null |
| `break_ends_at`* | string(time) \| null |

### app__schemas__InvoiceOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `branch_id`* | string(uuid) |
| `patient_id`* | string(uuid) \| null |
| `encounter_id`* | string(uuid) \| null |
| `invoice_number`* | string |
| `status`* | string |
| `subtotal`* | number |
| `discount`* | number |
| `tax_total`* | number |
| `total`* | number |
| `amount_paid`* | number |
| `notes`* | string |
| `issued_at`* | string(date-time) \| null |
| `created_at`* | string(date-time) |
| `invoice_kind` | string |
| `customer_name` | string |
| `dispense_id` | string(uuid) \| null |
| `prices_include_tax` | boolean |
| `credited_total` | number |

### app__schemas__PaymentOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `invoice_id`* | string(uuid) |
| `amount`* | number |
| `method`* | string |
| `gateway`* | string |
| `status`* | string |
| `gateway_ref`* | string |
| `failure_reason`* | string |
| `created_at`* | string(date-time) |

### app__schemas__RefundIn

| Field | Type |
|---|---|
| `amount`* | number |
| `reason`* | string |

### app__schemas__RefundOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `payment_id`* | string(uuid) |
| `amount`* | number |
| `reason`* | string |
| `status`* | string |
| `created_at`* | string(date-time) |

### app__schemas_billing__InvoiceOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `number`* | string |
| `kind`* | string |
| `order_id`* | string(uuid) |
| `related_invoice_id`* | string(uuid) \| null |
| `issued_at`* | string(date-time) |
| `period_start`* | string(date-time) \| null |
| `period_end`* | string(date-time) \| null |
| `seller`* | object |
| `buyer`* | object |
| `lines`* | list[-] |
| `subtotal_paise`* | integer |
| `tax_breakdown`* | object |
| `tax_paise`* | integer |
| `total_paise`* | integer |
| `currency`* | string |

### app__schemas_billing__PaymentOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `order_id`* | string(uuid) |
| `provider`* | string |
| `provider_payment_id`* | string |
| `amount_paise`* | integer |
| `currency`* | string |
| `status`* | string |
| `method`* | string \| null |
| `source`* | string |
| `error`* | string \| null |
| `created_at`* | string(date-time) |

### app__schemas_billing__RefundIn

| Field | Type |
|---|---|
| `payment_id`* | string(uuid) |
| `amount_paise`* | integer |
| `reason`* | string |

### app__schemas_billing__RefundOut

| Field | Type |
|---|---|
| `id`* | string(uuid) |
| `organization_id`* | string(uuid) |
| `payment_id`* | string(uuid) |
| `amount_paise`* | integer |
| `reason`* | string |
| `status`* | string |
| `requested_by`* | string(uuid) \| null |
| `decided_by`* | string(uuid) \| null |
| `decided_at`* | string(date-time) \| null |
| `decision_note`* | string \| null |
| `provider_refund_id`* | string \| null |
| `error`* | string \| null |
| `created_at`* | string(date-time) |
