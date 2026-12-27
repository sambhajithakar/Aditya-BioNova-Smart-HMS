# Continuation checkpoint

Read this first when resuming work in a new session. It is kept current at every
milestone. The live tracker is `PENDING_TASKS.md`; criteria and percentages are in
`MODULE_COMPLETION_MATRIX.md`; owner decisions are in `OWNER_DECISIONS_REQUIRED.md`.

## Rules the owner set (do not relax)

- Work on branch `claude/pensive-albattani-n0zcba`. Draft PR #1 targets `main`;
  never merge it, never commit to `main`.
- Do not rebuild from scratch; preserve architecture, branding, security controls.
- Never report an untested feature as complete; never fabricate results.
- Synthetic data only. No production deployment, live payments, live messaging,
  paid services, Play Store publication or hardware purchase without approval.
- No signing secrets or keys in git.
- AI stays assistive: clinicians approve clinical output; no identifiable data to
  unapproved providers; no autonomous diagnosis or prescribing.
- Prices and tariffs are owner-configured; nothing is hard-coded.
- Commits end with the `Co-Authored-By` / `Claude-Session` trailer used in the
  git log. Never put model names in commits or PRs.
- Ask the owner only for money, credentials, legal/clinical validation,
  production or live services, hardware, irreversible decisions.
- Milestone reports to the owner are written in Marathi.

## Local environment (cloud container)

```bash
# PostgreSQL 16 on 5433 (user hms / change_me); restart after a container restart
su postgres -c "/usr/lib/postgresql/16/bin/pg_ctl -D /var/tmp/pgdata -o '-p 5433 -k /tmp' -l /var/tmp/pgdata/log start"
# If the data dir is gone, see CONTRIBUTING / CI api job for initdb + roles (hms, hms_app).

# API tests (create a venv from apps/api/requirements*.txt if missing)
cd apps/api
export HMS_TEST_PORT=5433 HMS_APP_PASSWORD=change_me PGPASSWORD=change_me
pytest -p no:cacheprovider -q -W ignore          # CI adds --cov=app --cov-fail-under=90
ruff check app tests ../../scripts --select F,E --line-length 100

# Migration round trip (scratch DB)
MIGRATION_DATABASE_URL=postgresql+psycopg2://hms:change_me@127.0.0.1:5433/hms_rt \
  alembic upgrade head && alembic downgrade <prev> && alembic upgrade head && alembic check

# Contracts + API docs after any API change (repo root)
PYTHON=<venv>/bin/python ./scripts/generate-contracts.sh
<venv>/bin/python scripts/generate_api_docs.py

# Web
cd apps/web && npm run -s typecheck && npm run -s lint && npx vitest run && npm run -s build

# E2E: see .github/workflows/ci.yml job "E2E" (API on 8100, web on 3100, seeded DB)
```

GitHub: only `gh api` REST works (no GraphQL, no `gh pr`). CI status:
`gh api repos/sambhajithakar/Aditya-BioNova-Smart-HMS/commits/<sha>/check-runs`.

## Patterns

- Tenancy: RLS on `app.current_org_id`; branch limit on `app.current_branch_id`
  (migration 0023; use `db.org_wide(db)` only for server-side numbering/uniqueness).
- New tables: ENABLE RLS + `{table}_tenant` policy, `REVOKE DELETE FROM hms_app`,
  guard triggers for immutable rows, permissions seeded with role grants in the migration.
- Edition gating: mount routers in `main.py` `gated` list with a feature key.
- Idempotency: `idempotent_replay` / `idempotent_store` (services/clinical.py).
- Money: append-only ledger, `assert_ledger_consistent`; invoices frozen once issued.
- Web strings: en/mr/hi with identical key sets (`src/lib/i18n*.ts`).

## Milestone state (update at every milestone)

| Milestone | State | Commit |
|---|---|---|
| M9.0 audit, M9.0b stabilization | verified in CI | `cc097ba` … |
| M9.1 pharmacy billing | verified in CI | `c254792`, `015f20b` |
| M9.2 IPD billing | verified in CI | `dfce5a8`, `86530ce` |
| M9.0c branch-scoped access | verified in CI | `f923694` |
| M9.3 lab commercial (+ demo seed prices) | verified in CI (27/27) | `2e72be8` |
| Android pharmacy sale + IPD billing screens | verified in CI (250 Flutter tests) | `4ed196e`, `c65ada6` |
| M9.4 emergency + OT, M9.5 MAR / I-O / care plans | done locally; API suite + E2E 33/33 | `4752aa6` |
| M9.6 discharge summary, certificates, referral, TPA, ambulance, ICU chart | next (migration 0026) | |
| M9.7 Android completion | pending | |
| M9.8 portal, M9.9 AI, M9.10 devices/ABDM, M9.11 editions, M9.12 deployment prep | pending | |
| Release documents and ZIP package | pending | |

## Exact next actions

1. Check CI on `4752aa6` (M9.4/M9.5).
2. M9.6 (migration 0026): `clinical_documents` (discharge summary, sick-leave and
   fitness certificates, referral letter; draft → signed by a doctor → immutable, void
   with reason; printable trilingual), `tpa_payers` / `insurance_policies` /
   `insurance_claims` + `claim_events` (pre-auth → approval → claim → settlement,
   manual tracking only, no portal integration), `ambulances` / `ambulance_trips`,
   `icu_observations` (hourly flowsheet, immutable). Web pages + E2E.
3. Android: lab screens / ER board if feasible (M9.7); demo APK is built by CI.
4. M9.8 portal, M9.9 AI, M9.10 ABDM/FHIR sandbox, M9.11 editions matrix,
   M9.12 deployment package.
5. Release documents (user manual, onboarding, Android install, security
   assessment, test report, pilot readiness), CHANGELOG, final ZIP, PR #1
   description, Marathi final report (no production-readiness claim).

E2E stack helper: `$S/e2e_stack.sh [nobuild]` (recreates hms_e2e, migrates, seeds,
builds web with API_ORIGIN, starts API :8100 and web :3100 with API_ORIGIN set at
runtime too — the login proxy reads it at runtime).
