# Validation locale

This procedure separates the repository-local gate from broader diagnostic/browser campaigns. Always use disposable test data and a dedicated PostgreSQL test database. Never point automated validation at production.

Dated evidence is recorded under `docs/status/`; this file is the reusable procedure, not a historical result log.

## Repository-local gate

Requirements:

- Node.js 22+
- npm
- PostgreSQL 16

From a clean checkout:

```bash
npm ci
export TEST_DATABASE_URL='postgresql://USER:PASSWORD@localhost:5432/orgo_test?connection_limit=5'
npm run validate:local
```

`TEST_DATABASE_URL` is mandatory and the database name must contain `test` or `validation`. The launcher maps it to `DATABASE_URL`, generates Prisma, applies migrations, checks architecture and TypeScript, executes unit/integration tests and production builds, stops on the first failure and writes evidence under `validation/local-<date>/`.

The native `FOR UPDATE SKIP LOCKED` behavior must be exercised on PostgreSQL, not inferred from PGlite.

## Fast disposable integration check

For a quick local integration run without provisioning a PostgreSQL database:

```bash
npm run test:pglite
```

This applies the current migration set to a disposable PGlite instance and runs the integration tests. It is useful for fast feedback, but it does not replace the native PostgreSQL gate.

## Fresh database baseline

Orgo now uses one initial Prisma migration baseline:

```text
apps/api/prisma/migrations/
├── migration_lock.toml
└── 00000000000000_initial/
    └── migration.sql
```

For a disposable Docker Compose environment, `.env` must define a URL-safe `POSTGRES_PASSWORD`. A full local reset destroys the Compose database volume:

```bash
docker compose down -v --remove-orphans
docker compose up -d --build
docker compose run --rm seed
```

Use this only for disposable local data. The repository does not provide an automatic migration/import path from an unrelated predecessor schema.

## Comprehensive diagnostic/browser validation

If `LevelUpDiag-Orgo` is available separately, it may invoke Orgo's public validators without being copied into this repository.

For the broad automated local gate, prepare a dedicated PostgreSQL test database and run the diagnostic application's `deep` selection. Browser acceptance requires a disposable local Orgo runtime plus explicit consent for test writes.

Browser evidence does not by itself prove real external-provider or OIDC-provider interoperability.

## Browser and functional review boundaries

Where deployment context requires it, verify:

- connection/logout and immediate effect of revoked roles/permissions;
- Case/Task creation, edits, transitions, revision conflicts, Case linkage, restricted visibility and scope behavior;
- attachment upload/download/removal, timeline/relations and tenant isolation;
- manual/email Signals, pinned workflow versions and worker restart between acceptance and processing;
- durable processes waiting on human/timer/external receipts, predicate mismatch, timeout, adoption and declared compensation;
- users/roles/tokens, invitations and password recovery with a test SMTP service;
- real OIDC on HTTPS with a test IdP, including invalid state/nonce, wrong issuer/audience/signature, disabled account and reused code;
- Maintenance overlap behavior, HR confidentiality and Education membership/support work;
- notifications/templates and selected SMTP/SMS/webhook gateways;
- offline queue replay/conflict correction and account isolation;
- CSV safety, pagination, keyboard navigation and deployment-specific responsive/accessibility requirements;
- standalone mode and, when available, hosted mode against real host contracts.

## Operations and external contracts

Exercise failure behavior appropriate to the deployment: unavailable SMTP/providers, late/duplicate/contradictory callbacks, worker death after send-before-acknowledgement and restart with backlog. Provider-side idempotency remains required for externally unique effects.

`GET /api/v3/system/overview` exposes queue/process/worker state. `GET /api/v3/system/metrics` exposes authenticated Prometheus gauges. Deployment collectors, alerts, scheduled backups and retention policy remain operator responsibilities.

Native Kristal/Konnaxion/Architect/kOA and host contracts must be supplied and validated separately. The shipped Orgo bridge/public contracts do not claim native compatibility that has not been demonstrated.

<!-- operations-documentary-20261211:begin -->
## Candidate recovery qualification — organisation-operations (2026-12-11)

The target described in TARGET_ARCHITECTURE.md section 10.2 is not yet implemented. These are acceptance requirements, not executed results. Use isolated fixtures on PostgreSQL 16; PGlite is a fast disposable check, not native lock or durability evidence. Never use a live Koali or production database as a fixture.

- Define a complete model/field/relation and external-content inventory; explain every exclusion and check referential integrity for two independent fictional tenants.
- Capture a consistent point during concurrent writes; restore into an isolated schema-compatible target and compare logical data, IDs, relations, versions and authorized attachments.
- Test corruption, missing references, schema incompatibility, concurrent checkpoints, storage failure and interruption; preserve the last verified recovery point.
- Test delivered, pending and uncertain outbox effects, durable processes and timers; disable worker/external delivery during restore and reconcile before explicit activation. No blind replay.
- Demonstrate tenant isolation, authorization, confidentiality and key/retention policy; measure declared RPO/RTO. Validate the native Kristal contract and provenance separately from database recovery.

A passing semantic artifact validator or HTTP readiness does not demonstrate recovery. Add owner tests and diagnostic evidence only after the recovery contract is adopted. Do not claim a recovery command exists until implemented and qualified.
<!-- operations-documentary-20261211:end -->
