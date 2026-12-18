# Target architecture → active code → local acceptance

Paths are relative to `apps/api/src/orgo/` unless otherwise specified. This is an architecture coverage map, not a claim of exhaustive acceptance for every historical draft.

| Requirement | Active implementation | UI/API entry | Local verification |
| --- | --- | --- | --- |
| Transactional core / Work owner | `modules/work/work.service.ts`, `platform/database.ts` | Cases, Tasks | Tenant, revision, lifecycle tests |
| Persist Signal before effects | `modules/intake/intake.service.ts` | Signals, ingress | Durable acceptance / rollback tests |
| Pure evaluator | `modules/orchestration/evaluator.ts` | Workflow simulation | Pure unit tests, architecture rule |
| Frozen runtime versions | `modules/orchestration/workflow.service.ts` | Workflow versions | Version pinning / immutable SQL trigger |
| Internal and external action split | `modules/orchestration/actions.ts` | Workflow execution | Transaction rollback / queued operation tests |
| Durable process managers | `modules/orchestration/process-manager.service.ts` | Processes; `START_PROCESS` | Human revision / async callback tests; timers/restarts locally |
| External ACLs | `integrations/*`, `modules/integrations/operations.service.ts` | Operations / receipts | Bridge tests; native provider contracts still required |
| Tenant + actor context | `platform/contracts.ts`, `modules/identity/*` | Auth boundary | Spoofed tenant and revoked actor tests |
| Scoped Work authorization | `WorkService` filters/assertions; `IdentityService.workGrants` | Access / Work scope fields | Team alpha/beta regression test |
| Idempotency | `platform/database.ts` | Mutation keys / offline command IDs | Repeated/concurrent commands, conflicts |
| Outbox reliability | `platform/outbox/worker.service.ts` | System / redrive | Lease fencing, native skip-locked test |
| Signal/email evidence | HTTP ingress + `scripts/email-ingress.py` | Signal inspector | Attachment isolation test; IMAP/mbox fixture runs locally |
| Work evidence/history | `modules/work/evidence.service.ts` | Work inspector | Upload/replay/tenant/tombstone tests |
| Operational relationships | `WorkService.linkCase`, `EvidenceService.relate` | Work editor / relations | Scope, visibility and revision checks locally |
| Routing and SLA | `modules/orchestration/routing.service.ts`, `escalation.service.ts` | Routing / worker | Routing / canonical escalation tests |
| Identity administration | `modules/identity/identity-admin.service.ts` | Access, account page | Token/recovery/revocation acceptance locally |
| Optional SSO | `modules/identity/oidc.service.ts` | Login / subject enrollment | Provider + negative JWT/state/nonce cases locally |
| Notifications/templates | `modules/communications/*` | Messages / notifications | In-app and template tests; SMTP/gateway locally |
| Maintenance | `modules/domains/domain-management.service.ts`, `domains.service.ts` | Maintenance | Task-link and overlap tests |
| HR | Same domain owner services | HR | Atomic creation tests; review/participants locally |
| Education | Same domain owner services | Education | Extension tests; membership lifecycle locally |
| Read queries and export | `modules/insights/*`, operations HTTP controller | Insights, Reports | Visibility tests; CSV boundary/browser locally |
| Offline resilience | `apps/web/src/orgo/offline.ts`, HTTP sync | Offline | Replay tests; browser disconnect/conflicts locally |
| Optional hosted composition | `apps/web/src/orgo/hosted-entry.tsx`, `public-contract.ts` | Shared Orgo app | Real host + CSS/bundling/admission when contracts supplied |
| Observability | `platform/telemetry.ts`, worker heartbeat, system endpoints | System / metrics | Collector/failure/load acceptance locally |
| Lifecycle / preservation | SQL migrations, retention endpoint, operations scripts | Admin commands / deployment | Native migrations + backup/restore locally |
| Packaging / enforcement | RuntimeModule, package scripts, Dockerfiles, CI | Same-release API/worker/web | `validate:local`, Compose and browser locally |

`API_IMPLEMENTED.md` inventories routes. `COMPLETION_DECISIONS.md` defines process, scope, account, bridge and evidence semantics. `LOCAL_VALIDATION.md` is the owner's executable acceptance procedure.


<!-- operations-documentary-09b-20261211:begin -->
## Lot 09B — recovery ownership map (planned, not implemented)

The table identifies existing source anchors and candidate integration boundaries; no new module/file/API is registered here. TARGET_ARCHITECTURE.md lot 09B owns lifecycle rules, COMPLETION_DECISIONS.md owns reconciliation refinements, LOCAL_VALIDATION.md owns gate acceptance.

| Boundary | Existing owner anchors | Planned recovery obligation |
|---|---|---|
| Owner admission / persistence | `platform/database.ts` (`Database`, `Commands`, `lock`); `../bootstrap.ts`, `../main.ts`, `runtime.module.ts` | Instance-wide admission across API, direct services, sessions, transactions and non-HTTP writers; durable control authority outside restored DB; fail closed and generation fencing. Per-command locks do not suffice. |
| HTTP and sync | `adapters/inbound/http/boundary.ts`, `auth.controller.ts`, `sso.controller.ts`, `sync.controller.ts`, `ingress.controller.ts`, `interaction-kernel.controller.ts`, other controllers | Stop new admissions and false acknowledgements; recovery-only grant separate from user token; do not bypass owner RBAC. |
| Background jobs | `../worker.ts`, `platform/outbox/worker.service.ts`, `modules/orchestration/{process-manager,escalation}.service.ts` | Drain ticks, claims, heartbeats, cleanup, leases and dispatch; fence restart and stale generations. |
| External ingress and maintenance | `scripts/email-ingress.py`, `scripts/operations/{backup,restore}.sh`, Prisma seed and operator tooling, root `docker-compose.yml` (paths from repo root for scripts/config) | Inventory and fence all external writers; preserve retry/ack semantics; explicit empty restore target and safe credentials. |
| Receipt / effect authority | `modules/integrations/operations.service.ts`, `integrations/*`, `modules/communications/channels/http-delivery.ts`, `platform/outbox/worker.service.ts` | Provider-authorized reconciliation, post-checkpoint evidence outside rollback domain, durable quarantine, no blind dispatch. |
| Identity / authorization | `modules/identity/{identity,identity-admin,oidc}.service.ts`, local autologin policy, Prisma identity models | Invalidate restored credentials, reconcile authority and re-provision before admission. |
| Health / host | `adapters/inbound/http/health.controller.ts`, root `koali.integration.json`, `scripts/koali-local-stack.mjs` | Current readiness is SELECT 1; future owner activation status distinct. No change to Koali, PGlite or Da'at here. |

The inventory is a starting map, not proof that all writers are fenced. Any implementation must complete R09B-01 and prove the deployment-specific role/network/storage boundaries, not only modify the listed files. Preserve standalone operation and existing provider contracts.
<!-- operations-documentary-09b-20261211:end -->


<!-- operations-documentary-09j-20261212:begin -->
## Lot 09J — reviewed writer inventory and convergence map (static snapshot, not deployment certification)

Review scope: supplied Orgo SmartDump and adopted 09B documents, exact source hashes checked by the companion manifest. Paths below are relative to repo root; API paths abbreviated under `apps/api/src/orgo/`. This inventory identifies classes of entrypoints, including outside Commands.run; deployment inventory and runtime negative tests remain mandatory.

| Writer / path | Observed source behavior | Required control boundary |
|---|---|---|
| `apps/api/src/main.ts`, `bootstrap.ts`, `orgo/runtime.module.ts`, `orgo/platform/database.ts` | createApp initializes before listen; Database extends PrismaClient, connects on module init; Commands.run uses advisory transaction lock per organization/operation/key, idempotency record and 15s timeout/10s maxWait. Not a global admission gate. | Explicit admission before connection/serving and dispatch; retain transaction semantics; no shared unrestricted client identity outside owner boundary. |
| `adapters/inbound/http/{admin,completion,operations,process,product-operations,routing,work,sync,ingress,sso,interaction-kernel}.controller.ts` and other HTTP controllers | Command and service entrypoints include admin/RBAC updates, sync/replay, ingestion, callbacks, workflow and work mutations. Public/login paths not all command-wrapped. | Gate actual ingress + underlying direct service callers; reject without false ACK; preserve RBAC and scoped idempotence. |
| `modules/work/{work,evidence}.service.ts`, `modules/intake/intake.service.ts`, `modules/domains/{domains,domain-management}.service.ts`, `modules/communications/communications.service.ts`, `modules/orchestration/{routing,workflow}.service.ts`, `platform/database.ts` | Transaction-client writes to work/case/task, assignments, labels, evidence, signals, domain records, workflows, notification, event/audit and outbox records. | Preserve service/transaction ownership and tenant scope; block new admission, drain accepted operations. |
| `modules/identity/{identity,identity-admin,oidc}.service.ts`, `adapters/inbound/http/{auth,sso}.controller.ts` | Direct login/session, logout, rate-limit upsert, token creation/expiry, identity challenges, account/password/role mutations and OIDC attempt create/claim. Not all use Commands.run. | Include even public auth and rate limit; separately authorized recovery-only invalidation; no autologin before activation. |
| `modules/integrations/operations.service.ts`, `platform/outbox/worker.service.ts` | Operation create/receipt update; raw SQL CTE claim with SKIP LOCKED and UPDATE; lease renewal, completion/failure transaction, notification/operation updates; provider I/O before acknowledgement. | Gate claim, renew, dispatch and settle; account for in-flight effect independently; no blind redrive. |
| `modules/orchestration/{process-manager,escalation}.service.ts` | Direct tick transaction and failure update; process advance/redrive/child/revision, escalation SELECT FOR UPDATE SKIP LOCKED and WorkService mutation. | Fence scheduler, stale actors and system permissions; preserve plans, deadlines and dependency predicates. |
| `apps/api/src/worker.ts` | Worker context starts independently, heartbeat upsert, cleanup of rate limit/OIDC/heartbeat rows, process tick, escalation and outbox loop. | Gate startup and every admission path, include housekeeping; stop restart and drain before session revocation. |
| `scripts/email-ingress.py`, `adapters/inbound/http/ingress.controller.ts`, Prisma schema, `modules/work/evidence.service.ts` | Mail ingress sends API request; current inboxEmail envelope stores attachment base64 in DB; WorkAttachment content is ByteA. Schema also declares EmailAttachment.storage_location; actual external storage providers/writers must be inventoried if used. 08/09F external members are fixture data, not proof that current ingress writes external files. | No false mail ACK; inventory real attachment store/references/credentials, freeze all required bytes; distinguish inline and external. |
| `docker-compose.yml`, `apps/api/package.json`, `apps/api/prisma/seed.ts`, migrations, `apps/api/scripts/fakeplant-people.mjs` | Compose shares orgo DB identity across migrate/API/worker/seed; migrate deploy and seed can write independently. Fakeplant script creates own PrismaClient. Restart policies exist. | Separate runtime/migration/setup roles and secrets, disable setup and supervisor restart during freeze/restore; verify no ownership/privileged bypass. |
| `tools/fakeplant_ik/bootstrap.cjs`, `tools/fakeplant_ik_e2e_fix/audit-and-fix.cjs`, `tools/fakeplant_tandem/service-token.cjs`, `tools/tandem/diag-fakeplant-acl.cjs` | Direct Prisma maintenance, token create/delete/update and audit records; diagnostic uses read-only transaction. | Inventory actual invocation and credentials, prohibit operator maintenance during freeze unless isolated authorized recovery; prove read-only role, not script convention. No change to bridge contracts. |
| `tools/scenario-injector/`, `tools/tandem-education/`, `tools/tandem/`, root launch/import scripts | Operator/validation/injection tooling may call API or execute maintenance/setup; static candidates are not proof of installed paths. | Enumerate active jobs and launch wrappers on deployment; no test/import writers during pilot; deny fresh connections. |
| `scripts/operations/{backup,restore}.sh`, `scripts/koali-local-stack.mjs`, `adapters/inbound/http/health.controller.ts` | Dump/restore use explicit URLs; restore is a writer; local PGlite in-memory stack applies migrations/seeds before launch; readiness SELECT 1 is not owner admission. | Dedicated read-only dump, isolated restore role, no implicit PGlite pilot conversion; distinct admitted/ready state and owner stop receipt. |

The companion WRITER_SCAN_09J.json is a lexical scan with source-line candidates (including false positives and read operations), not a semantic completeness proof. Indirect calls, generated Prisma client, deployed environment variables/role memberships, database triggers/sequences/extensions, external stores and host jobs require deployment evidence. No unknown writer is allowed through R09B-01. Do not change historical integration routes, schemas or contracts to accommodate fixture architecture.
<!-- operations-documentary-09j-20261212:end -->


<!-- operations-documentary-10b1-20261212:begin -->
## Lot 10B-1 — startup boundary mapping (observed source / candidate changes)

| Owner source | Observed behavior | Next implementation boundary |
|---|---|---|
| apps/api/src/main.ts | createApp then listen and ready log | protected admission before startup, recheck before listening/ready |
| apps/api/src/bootstrap.ts | validate SSO, NestFactory.create, middleware, app.init | common pre-init guard and pre-auth/ingress admission middleware |
| apps/api/src/orgo/platform/database.ts; platform.module.ts | Database extends PrismaClient, onModuleInit connects; global provider | scoped identity/config and connection defense, no change to Commands transactions |
| apps/api/src/app.module.ts; orgo/runtime.module.ts | shared RuntimeModule; global AuthGuard/Envelope | prevent protected direct initialization bypass; preserve tenant/RBAC ownership |
| apps/api/src/orgo/adapters/inbound/http/boundary.ts | public routes skip AuthGuard, authentication occurs in guard | admission before auth/public paths, not only mutation controllers |
| apps/api/src/orgo/adapters/inbound/http/health.controller.ts | live is process only; ready SELECT 1 | live stays separate, readiness includes admission and DB identity |
| apps/api/src/worker.ts | context creation then heartbeat/process/cleanup/escalation/outbox loop | pre-context admission, checks before each unit, loss and drain accounting |
| apps/api/prisma/seed.ts; apps/api/package.json; root package.json | direct Prisma seed, prisma migrate deploy and source/dist commands | explicit protected maintenance path and external credential isolation; wrapper alone insufficient |
| docker-compose.yml; apps/api/Dockerfile | same PostgreSQL identity for API/worker/migrate/seed; direct dist entrypoints and restart policy | separate opt-in protected deployment and roles; no automatic grant on restart |
| scripts/koali-local-stack.mjs; koali.integration.json | historical in-memory PGlite, seed then API/worker, local autologin | retain unchanged; not a protected deployment, never use protected credentials here |

No file in this table is changed by 10B-1. The actual deployment/process/credential inventory remains incomplete; direct tools and external writers remain R09B-01 requirements. New admission service/adapter placement and concrete transport are to be reviewed in staged 10B-2; no provider or domain ownership changes.
<!-- operations-documentary-10b1-20261212:end -->


<!-- operations-documentary-10b3-20261214:begin -->
## Lot 10B-3 — exact R11 fixture hook mapping

The adoption manifest covers seven existing files: `apps/api/src/main.ts`, `bootstrap.ts`, `worker.ts`, `orgo/platform/database.ts`, `orgo/adapters/inbound/http/health.controller.ts`, `orgo/platform/outbox/worker.service.ts`, `orgo/modules/identity/local-autologin-policy.ts`; two new modules: `orgo/platform/admission.ts` (signed fresh nonce gate, latch) and `orgo/platform/runtime-admission.ts` (fixture identity probe and runtime checks). Paths after the first are relative to `apps/api/src`. No changes to Prisma schema, migration, seed, Compose, Koali launcher, endpoint names or business authority. Profile absent => legacy path; the fixture profile is not an OS boundary. No R11 Python/Node harness, fixture responder or key is installed into the owner runtime. The installed hooks still need real authority transport, supervisor/credential containment and independent SQL fencing.
<!-- operations-documentary-10b3-20261214:end -->


<!-- operations-documentary-10c1-20261214:begin -->
## Lot 10C-1 — deployment mapping (design, not installed implementation)

| Actual source reviewed | Current behavior / next bounded change |
|---|---|
| `docker-compose.yml` | postgres uses POSTGRES_USER=orgo; migrate, api, worker and setup seed share its DATABASE_URL. Existing named volume orgo_data; API/worker depend on migration completion. Leave exact file unchanged; candidate separate standalone config with explicit lifecycle and distinct secrets. |
| `apps/api/Dockerfile`, root and API package.json | Node 22 build, Prisma generate, TypeScript build, `USER node`; actual scripts db:migrate -> prisma migrate deploy and db:seed -> tsx prisma/seed.ts. Do not replace Prisma or modify build/seed scripts in this documentary lot. |
| `apps/api/prisma/migrations/*/migration.sql` | Initial public/insights schema and owner triggers, forward-only role semantic annotation. 10A applied SQL directly, not Prisma history. Test actual migrate deploy; `_prisma_migrations` separate from 78 business tables. |
| `apps/api/prisma/seed.ts` | Direct Prisma transaction, admin password and identity upserts; no recovery admission guard. Separate maintenance identity and explicit purpose required; credential boundary cannot rely on fixture hooks alone. |
| `apps/api/src/orgo/platform/admission.ts`, `runtime-admission.ts` | Adopted R11 fixture only, signed response and actual SQL identity query; NODE_ENV=test, loopback and fixture_source constraint. No production profile implemented. Do not change or bypass fixture to run production Compose. |
| `apps/api/src/orgo/platform/database.ts`, `main.ts`, `bootstrap.ts`, `worker.ts` | Adopted startup/continuous hooks, distinct API/worker purpose; preserve services and historical default. Credential provisioning, real authority, maintenance and direct CLI controls still missing. |
| `scripts/operations/backup.sh`, `restore.sh` | pg_dump custom/no-owner and pg_restore single-transaction/exit-on-error/no-owner; historical restore does not suppress ACL. Protected candidate separate no-acl entrypoint and independent fresh-target/owner/ACL verification. |
| `scripts/koali-local-stack.mjs`, `scripts/koali-pglite-profile.mjs`, `koali.integration.json` | Historical local runtime remains unchanged, no conversion or launcher migration. |

Next lot 10C-2: design SQL provisioning/ACL candidate and native fixture using existing dependencies, actual Prisma migration history and distinct roles, with strict negative tests before any installation. No blanket owner credentials in application services, no broad control login privileges. Complete writer and provider inventory remains open. Actual protected Compose deployment is a later gate, not an artifact of 10C-1.
<!-- operations-documentary-10c1-20261214:end -->


<!-- operations-documentary-10c4b1-20261215:begin -->
## Lot 10C-4B1 — protected launch mapping (2026-12-15)

| Source reviewed | Existing behavior / targeted change in later isolated candidate |
|---|---|
| apps/api/src/orgo/platform/admission.ts | profile() returns false if mode and admission configuration absent; otherwise accepts only fixture-10b2. Gate uses Ed25519 signed nonce and fixed fixture binding. Keep legacy/fixture semantics; explicit separate protected launcher must never call default legacy on missing config. Introduce separate typed launch contract and distinct test audience only after review. |
| apps/api/src/orgo/platform/runtime-admission.ts | NODE_ENV=test, loopback URL, fixture_source/fixture roles; logical decision then read-only Prisma query and recheck. No production binding. Candidate real OIDs/roles/cluster/marker, ACL policy and 2PC verify with limited metadata privilege. Do not broaden fixture checks or give control privileges to runtime. |
| apps/api/src/main.ts and bootstrap.ts | startAdmission before Nest create, middleware with liveness exception, requireAdmission before listen. Current static imports precede function execution; validate import side effects and explicit launcher before potentially effectful import. Direct createApp and normal entrypoints tested separately. |
| apps/api/src/worker.ts and platform/outbox/worker.service.ts | startAdmission before Nest context; requireWorker before heartbeat, tick/cleanup/escalation/outbox; denyFixtureProvider guards real calls. Retain no-real-provider test rule; do not interpret fixture gate as provider authority. |
| platform/database.ts; health.controller.ts; local-autologin-policy.ts | Database initialization guarded, readiness linked to admission, fixture autologin denied. Check new protected profile behavior and no regression, do not rely on HTTP auth alone. |
| apps/api/Dockerfile and docker-compose.yml | Current default is node main.js, shared DB URL, migrate dependencies and restart unless-stopped. Keep historical intact. Separate protected command/config for API/Worker; no automatic maintenance dependency or historic .env/volume. |
| apps/api/prisma/seed.ts and package scripts | Direct maintenance entrypoints can reach Prisma; broad DML can mimic seed operations. Dedicated one-shot guard/secret isolation and revocation needed; do not claim role separation alone prevents direct seed. |
| 10C-4A fixture and 10C-3 fence.sql | Database/roles/ACL/migration/closed restore confirmed, exact restricted fencing tested; no real authority or process startup. Reuse experimental proofs unchanged, separate runtime-launch qualification; never expose executor credentials. |

Future candidate changes belong in a staged runtime, not installation by this supplement. The actual proof matrix is R10C4B-01..12 in LOCAL_VALIDATION; full R10B/R10C/R09B remain open, no changes to migrations, Prisma, historical launcher or actual deployment now.
<!-- operations-documentary-10c4b1-20261215:end -->


## Lot 10C-4B3 — convergence des entrées protégées (2026-12-16)

Les dix sources du lot R2 sont reproduites sans modification: main.ts, runtime-admission.ts, seed.ts, seed-core.ts, protected-seed.ts, protected-protocol.ts, protected-runtime.ts, protected-api.ts, protected-worker.ts et protected-migrate.ts. Le profil ordinaire et les services Prisma sont préservés; l’adoption ne modifie pas les scripts de déploiement.


<!-- operations-10d2-20261216:begin -->
## Lot 10D-2 — Drainage coopératif et fencing

Qualification native du lot 10D, 16 décembre 2026 : 154/154 contrôles PASS (29 principaux, 52 drainage, 43 urgence, 30 non-régression candidate), 539 références préservées, verdict `DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED`. Le rapport exact est conservé dans le pack 10D-2. L'adoption de ces huit sources ne met pas en service un profil protégé réel; elle est conditionnée par le batch d'installation, la non-régression locale et l'approbation opérateur. Les gates R09B, R10B, R10C, R10C4B et R10D restent ouvertes dans leur périmètre propriétaire complet.

### Correspondance des huit sources 10D

| Source dans apps/api/src | Raccordement candidat |
|---|---|
| bootstrap.ts / main.ts | Fermeture de l'entrée HTTP, tickets des requêtes admises, sortie locale |
| worker.ts | Suivi des unités Worker et fermeture du contexte |
| orgo/platform/drain.ts (nouveau) | Comptabilité locale et états OPEN/DRAINING/LOCAL_DRAINED/UNCERTAIN |
| orgo/platform/protected-protocol.ts | Vérification du protocole signé DRAINING |
| orgo/platform/protected-runtime.ts | Admission monotone et orchestration locale |
| orgo/platform/runtime-admission.ts | Raccordement au runtime |
| orgo/platform/outbox/worker.service.ts | Interdiction de nouveaux claims, suivi renouvellement, résultat incertain |

Ces points ne recensent pas exhaustivement toutes tâches détachées, écrivains SQL, opérations de maintenance ou effets externes. Le fencer et les conditions de capture sont démontrés dans le harnais externe, pas intégrés comme nouveaux services propriétaires par 10D-2.
<!-- operations-10d2-20261216:end -->
