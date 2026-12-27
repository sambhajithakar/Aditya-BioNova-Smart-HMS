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
| M9.4 emergency + OT, M9.5 MAR / I-O / care plans | verified in CI | `4752aa6` |
| M9.6 documents, TPA, ambulance, ICU chart (0026) | verified in CI (27/27) | `83ba0b4` |
| M9.7 Android: ER board, nursing chart, transient 409, background sync, tablet, Devanagari PDF | 307 Flutter tests; merged | `62fdbbf` |
| M9.8 patient portal, queue display, doctor/profit reports (0027) | verified locally; E2E | `80502ee` |
| M9.9 local OCR with review (0029, `ai_document`) | verified locally; E2E | `0dc2055`, `b7713e3` |
| M9.10 FHIR R4 export, glucose/thermometer/scale profiles (0028) | verified locally | `fa3af2b` |
| M9.11 editions matrix (regenerated), M9.12 release packaging script | done | `b7713e3` |
| Release documents (manual, onboarding, Android, security, tests, pilot) | done | `123eac2` |
| **1.0.0-rc1** release candidate package | built with `scripts/make_release.sh` | |

## Exact next actions

1. Watch CI on the latest commit; fix any red job (`gh api .../commits/<sha>/check-runs`).
2. Product gaps found while writing the manual (PENDING_TASKS.md): web sign-up page,
   clinic-local medicine and lab-test entries, working-hours editor in branch
   settings.
3. Android: run the real-device checklist when the owner provides phones; Dart
   parsers for the three new BLE profiles (server-only today).
4. Owner-blocked items are listed in OWNER_DECISIONS_REQUIRED.md and
   docs/PILOT_READINESS_REPORT.md: hosting, SMS DLT, payments live, AI provider,
   ABDM sandbox, signing key, independent reviews. Do not work around them.

Tesseract (OCR) in a fresh container: `apt-get install -y tesseract-ocr
tesseract-ocr-mar tesseract-ocr-hin`. Release package:
`scripts/make_release.sh 1.0.0-rc1 <demo.apk>` (from a clean tree).

E2E stack helper: `$S/e2e_stack.sh [nobuild]` (recreates hms_e2e, migrates, seeds,
builds web with API_ORIGIN, starts API :8100 and web :3100 with API_ORIGIN set at
runtime too — the login proxy reads it at runtime).
