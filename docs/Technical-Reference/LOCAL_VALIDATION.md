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

<!-- operations-documentary-07-20261211:begin -->
## Lot 07 — Native recovery contract acceptance (design 0.1)

See the lot 07 supplement to TARGET_ARCHITECTURE.md. Run only on dedicated disposable PostgreSQL 16 instances; two organizations, full schema and migration baseline, no external delivery or production credentials. Current 78 Prisma models are an inventory starting point, not a proof of physical completeness. Include database-only constraints, sequences, migration metadata and owner-approved dependencies. Compare logical tables/columns/rows, IDs, relation integrity, timestamps, binary attachments and native lock behavior; distinguish source-versus-restore equality from subsequent approved reconciliation. Test `EmailAttachment.storage_location` explicitly; missing external content is a blocking condition.

Required independent evidence gates (no aggregate PASS if any required gate is blocked): version/contract admission; fixture native custom dump; consistent checkpoint during owner write freeze; complete coverage; native artifact/manifest construction; every local byte available and losslessly reconstructed; archive and fresh import; independent KristalDiag conformance; PostgreSQL restore into isolated empty target; logical equality and tenant isolation; restored credentials/session invalidation and pending/delivered/uncertain outbox reconciliation; activation withheld; security/storage durability. Include wrong owner/scope/instance, missing/extra/duplicate member, bad digest or version, unsafe archive paths, unavailable key, corrupted ciphertext, interruption, concurrent checkpoints, quota failure, external-content absence and restore into nonempty target refusal. Measure checkpoint age and durations against the proposed pilot RPO/RTO; report exceptions rather than fake success. Demonstrate last verified point remains unchanged on every failed publication. Verify the authorization/activation gate separately; a successful restore does not imply approval to serve requests.

Lot 06 synthetic native-blob PASS is dated prerequisite evidence only, not a PostgreSQL restore result. No test of this new contract is claimed by this document. Native codec schema, vectors, protection implementation, operator policy and owner adoption are required before real-data operations.
<!-- operations-documentary-07-20261211:end -->


<!-- operations-documentary-09b-20261211:begin -->
## Lot 09B — acceptance gates for owner quiescence and recovery admission (design 0.2)

Retain all lot 07 gates. Lot 09A R4 evidence is a fixture service-level baseline, not acceptance of the following new mechanisms. Run only with isolated disposable PostgreSQL 16 and controlled fake providers initially. Test actual owner API/worker entrypoints as well as internal calls; run native PostgreSQL integration tests, `npm run check:architecture`, `npm run typecheck`, unit and integration tests. Do not treat PGlite, a stopped fixture or healthcheck as native writer-fencing evidence.

| Gate | Mandatory evidence / negative case |
|---|---|
| R09B-01 Writer inventory | Enumerate mutation entrypoints, processes, direct Prisma/raw SQL, auth and rate limiting, ingestion/import/seed, callbacks, schedules, workers/heartbeats, external attachment writers, operator jobs and credentials. Test HTTP and non-HTTP bypass, supervisor restart, fresh connection while frozen. Unknown writer => blocked. |
| R09B-02 Drain | Two tenants, concurrent accepted writes and outbox work; new admission rejected without false acknowledgement; in-flight work commits or rolls back and is accounted for; callback retry behavior verified; freeze only after all writers fenced. A hanging effect/transaction cannot become a fake successful freeze by timeout. |
| R09B-03 Consistency | Independent source evidence before/after native capture of all required bytes, same consistency instant; restore exact logical state in new empty isolated target; source remains unchanged; wrong instance, dependency, release/version, schema and nonempty target refused. |
| R09B-04 Control authority | Absent/stale/corrupt control record, wrong attempt/checkpoint/target, concurrent capture/restore, stale generation, interrupted transition and restart all fail closed. Restoring an old ACTIVE database or copying a prior approval must not grant admission. Demonstrate source fencing before activating a target; split-brain or unverifiable predecessor blocks. |
| R09B-05 Credentials | Verify historical equality first, then forced termination of every restored login session, expiry of all restored API tokens, rejection of challenges/OIDC attempts, current authorization reconciliation and reprovisioning. Include password/role/account changes after checkpoint, stale queued actor and both tenants, autologin/seed disabled; evidence retained. No success based on logout of one session. |
| R09B-06 Effects | Inject remote success before ack, lost lease/renewal, stale claimant, provider accepted-only, failed/timeout, SMTP without final evidence, conflicting/forged receipt, absent post-checkpoint record and PENDING zero attempts that was sent after capture. Reconcile via authenticated provider evidence; refuse blind replay/redrive and prove quarantine survives restart. Verify no external calls before authorized dispatch. |
| R09B-07 Processes | Verify frozen plan/IDs/revisions, receipt predicates, deadlines, human decisions and current subject/actor permissions; blocked dependency cannot advance; stale approval refused; no timer reset or automatic compensation. |
| R09B-08 Activation | No API mutations, worker claim/dispatch, ingestion, callback acceptance or seed/autologin while isolated. Recovery-only operator path is separately authorized and audited. Test forged/stale/reused approval, crash between approval and launch, source restart, unavailable authority, incomplete reconciliation, and direct worker invocation. Only an explicitly admitted target generation may serve. |
| R09B-09 Publication and shutdown | On interruption, insufficient quota, invalid bytes, unavailable key, bad ACL, failed flush/rename or pointer update, preserve last verified point; no stop-success receipt for failed final checkpoint. Durability and protected storage separately tested across real OS/process failure. Measure RPO/RTO, do not infer from fixture timing. |

Record per-gate PASS/FAIL/BLOCKED/NOT_RUN with evidence, scope, exact source versions and attempt IDs (no secrets). Required unexecuted gates block the corresponding production verdict. Keep native Kristal conformance, byte reconstruction, database equality, operational reconciliation, protected publication and activation as distinct verdicts. A successful experimental reactivation with doubles is not provider-native qualification. No real data or production activation until all required gates for that deployment pass. No new script or endpoint is claimed by this document.
<!-- operations-documentary-09b-20261211:end -->


<!-- operations-documentary-09j-20261212:begin -->
## Lot 09J — gate convergence after 09C–09I

Retain all R09B gates and the lot 07 protected publication gates. All nine gates below are **NOT_RUN at full owner/deployment scope**; partial fixture evidence is listed separately, not recorded as a gate PASS. Overall production remains BLOCKED. The document update itself is not runtime qualification.

| Gate | Dated partial evidence | Required next owner proof |
|---|---|---|
| R09B-01 | 09D/G/I controlled roles, sessions and one typed command; 09J static source inventory | Complete runtime/credential/dependency inventory, role separation, real API/worker and direct callers, maintenance, restart, fresh connection, external writers. |
| R09B-02 | 09D/F controlled clients drain; G/I emergency containment | Concurrent real API/worker with two tenants, terminal outcomes and no false ACK, no uncontrolled dispatch, hung effect blocks clean freeze. |
| R09B-03 | 08, 09A/F native reconstruction and equality on fixtures | All real required bytes/dependencies under owner freeze; incompatible and nonempty target rejection, protected publication, actual owner scope. |
| R09B-04 | 09C/E state/anchor tests, 09D/F grant order, G/H/I failure/containment | Real independent witness, rollback and lost-intent resolution, SQL grant/ack uncertainty, predecessor and all writer fencing, direct restart, real host failure. |
| R09B-05 | 09A targeted session termination and observation of surviving restored credential | Bulk four credential classes, current role/account/password/SSO changes, stale queued actors, both tenants, no seed/autologin. |
| R09B-06 | 09A mock receipt and missing ack/lease observation | Independent provider evidence including post-checkpoint absent/PENDING0, durable quarantine and no pre-admission dispatch, stale claim, authenticated receipts. |
| R09B-07 | 09A selected real process class assertions | Full real plan/revision/deadline/receipt predicates and current human authority, blocked dependencies, no timer reset. |
| R09B-08 | 09C–I fixture-only admission/fencing and interruption checks | Actual startup and restart gates on API/worker/ingress/seed, isolated recovery scope, forged/reused approvals, unknown outcomes and no provider I/O. |
| R09B-09 | 09C/E/F last verified/partial-transition logic; no protected publication proof | Keys/ACL/quota, durable atomic publication and pointer, real OS interruption, no failed-stop success, measured RPO/RTO. |

Additional negative requirements for implementation: test runtime roles cannot gain owner/admin/DDL privileges or bypass via raw SQL credentials; check 2PC setting and prepared transactions; demonstrate Prisma interactive and array transactions, pool reconnect, rollback/idempotence and SKIP LOCKED with actual owner service calls. Test loss of witness, guardian and watchdog, stale session and expired lease, direct process invocation and scheduler restart; measure exposure without interpreting timeout as successful drain. Include late commit and early constraint execution from 09H and role-identity override from 09I as explicit threat-model regressions, not promises that a trigger prevents all commits. Test response loss after successful commit with owner idempotency evidence and UNKNOWN without replay. Test whole local+witness rollback and cluster marker rollback against the chosen independent trust domain. Do not erase or soften R09B requirements to make a fixture pass. Report separate outcomes and exact deployment scope; no production pass from historical tests.
<!-- operations-documentary-09j-20261212:end -->


<!-- operations-documentary-10b1-20261212:begin -->
## Lot 10B-1 — startup acceptance matrix (design only)

Prerequisite: 10A dated role separation PASS, 09J adopted, exact pinned sources and installed Prisma R4 pair. Run the next lot with true API and worker entrypoints in an isolated staged source tree, disposable PostgreSQL 16, random loopback ports, explicit fixture-only credentials, no real provider/ingress/SMTP/SSO activity. Use bounded process waits and capture redacted evidence; verify no leftover processes/containers. No install/generate against owner tree, no shared database, no changes to existing local launcher. Actual API/worker entrypoints must be tested; mock gate unit tests alone are insufficient.

| ID | Required observable result |
|---|---|
| R10B-01 | Missing/malformed/unavailable authority, wrong instance/generation/epoch/purpose, stale/replayed/forged response and timeout: no Nest/Prisma normal init, bind, heartbeat, provider I/O; nonzero startup exit. |
| R10B-02 | ACTIVE alone, pending intent, predecessor not fenced, approval unconsumed or isolated target: no startup; no automatic grant or approval consumption. |
| R10B-03 | API/worker allowed with correct distinct SQL roles and exact DB binding; wrong DB, swapped credentials, owner/admin role or wrong cluster refused before normal init; check actual session identity not URL string. |
| R10B-04 | True API startup, live/ready semantics and authorized owner operation through HTTP, including two tenants. Closed gate rejects operational/public/auth/ingress before effects with 503, no false ACK. |
| R10B-05 | True worker startup, heartbeat/process/outbox paths, loss of authority before first work and between units, no provider calls while blocked; mock provider only when explicitly enabled in fixture. |
| R10B-06 | Direct createApp, direct worker invocation, raw Prisma/direct CLI and supervisor restart cannot use protected credentials without policy; identify any bypass as BLOCKED, not PASS. |
| R10B-07 | Explicit maintenance role/purpose and isolated target; migrate/seed/autologin refused in protected normal/restore state; actual prisma migrate deploy history tested separately; no legacy fallback on missing protected config. |
| R10B-08 | Authority loss or DRAINING after startup: close new admissions, readiness false, independent SQL fencing; account for in-flight/UNKNOWN and race between admission and initialization. Never declare clean drain from process termination. |
| R10B-09 | Source fence then authorized target; direct restart while frozen, stale previous-generation grant, no regrant after uncertainty; real independent witness/credential isolation not assumed from fixture. |
| R10B-10 | Existing legacy/PGlite path unchanged; architecture/typecheck/unit tests and native PostgreSQL integration where applicable, separate verdict for each; no production admission until complete R09B qualification. |

10B-1 only verifies documents and references. All R10B checks above are NOT_RUN; no startup or runtime proof claimed. Later fixture results must distinguish application checks from actual OS/SQL credential confinement and provider containment. Record actual child process exit, DB session and mutation observations, readiness, provider attempts and cleanup, not just log strings.
<!-- operations-documentary-10b1-20261212:end -->


<!-- operations-documentary-10b3-20261214:begin -->
## Lot 10B-3 — adoption and legacy regression

Before owner code changes: verify exact R11 proof and nine payload hashes; check all 530 baseline references and absent new paths; run independent original/candidate isolated stages using installed dependencies, two owner migrations, in-memory PGlite on random loopback ports, no inherited credentials or admission configuration. Require owner architecture and TypeScript checks, 35 unit tests, 38 integration cases (37 PASS; only the existing PGlite native SKIP LOCKED skip), actual compiled API live/ready and actual worker heartbeat, teardown and unchanged owner pins. The R11 fixture pass supplies partial R10B-01..09 evidence; R10B-06/07/08/09 retain explicit bypass, maintenance, uncertainty and physical authority blockers. R10B-10 gains bounded legacy regression only if the dated local 10B-3 report confirms both variants; no full deployment or Koali launcher test is claimed. All full R10B and R09B gates remain NOT_RUN. Failures block adoption. On rollback preserve exact originals and refuse divergent edits.
<!-- operations-documentary-10b3-20261214:end -->


<!-- operations-documentary-10c1-20261214:begin -->
## Lot 10C-1 — deployment identity acceptance gates

All R10C gates are NOT_RUN. Use an isolated fresh PostgreSQL 16 cluster/project, random identifiers, fixture-only secrets, exact post-10B3 sources and installed Prisma 5.14 reviewed pair. No production URLs/volumes or inherited real provider configuration. Use direct Node executable and R11/R3 process ownership safeguards where applicable. Verify pins and cleanup before declaring a fixture result. Full R09B/R10B remain independently required.

| Gate | Required native proof |
|---|---|
| R10C-01 Configuration | Validate resolved standalone config (redacted), unique project/volumes, no historical secret or URL inheritance, no published DB port unless explicit loopback fixture; missing/swapped secret blocks. Protected startup cannot fall back to legacy or fixture-10b2. No change to historical Compose/local path. |
| R10C-02 Provisioning | Fresh cluster, bootstrap admin isolated, dedicated DB/schema owners, purpose+generation roles initially closed, exact DB/cluster/session identity. Repeated provision refuses conflicting existing scope, never resets existing cluster or recreates lost authority. |
| R10C-03 ACLs | Inventory effective attributes, memberships, schema/table/routine/type/sequence/DB/default ACL, PUBLIC grants and ownership. Negative direct SQL tests for DDL, TRUNCATE, grant/role switching, privileged functions/files, migration history mutation and cross-DB access. Verify 2PC disabled and no prepared xacts. Newly created object closed pending review. |
| R10C-04 Migration | Actual installed `prisma migrate deploy` applies both owner migrations and records real `_prisma_migrations` checksums; rerun no changes, failure closes admission. Validate schema and ACL after migration; distinguish 78 business tables from migration metadata. No manual fabricated history. |
| R10C-05 Runtime | Actual Prisma owner API/worker service transactions with role split, concurrent idempotence, rollback, tenant boundary, heartbeat/outbox SKIP LOCKED, sequence and trigger semantics; verify denied DDL and distinct identity. Actual entrypoint protection only with real admission; otherwise keep scope fixture and block full gate. |
| R10C-06 Maintenance | Direct migration/seed attempts with operational credentials refused, explicit approved maintenance identity allowed only in maintenance scope, seed absent during normal/restore boot and closed afterward. Restart cannot bypass policy. |
| R10C-07 Scoped fencing | Control requester cannot change any role, signal arbitrary backend or mutate business data. Trusted executor refuses wrong DB/role/generation, privileged/admin/other instance target, unapproved opening, repeated/stale request, injected names and missing evidence; prove role/session postconditions under concurrency. Selective API fence leaves authorized worker unaffected. |
| R10C-08 Generation and loss | Deny reconnect after NOLOGIN and revoke/terminate, source and target identities distinct, stale secret/approval cannot reopen source or target, supervisor restart blocked. Unknown grant/fence result remains closed pending evidence; distinguish emergency containment from successful drain. |
| R10C-09 Backup | Native dump with read-only conservation identity; no mutation/sequence advancement, owner/source unchanged, all required bytes and dependencies covered. Capture only after freeze proof; fixture equality alone not R09B-03 PASS. |
| R10C-10 Restore | Reject nonempty/wrong/source target, actual restore from verified bytes with no owner/ACL import; compare data/schema/sequence/history before reconciliation; confirm target grants are rebuilt explicitly, old credentials fail, restoration role revoked. No automatic activation. |
| R10C-11 Secrets and containment | No secrets in source/build/log/report/other service env; test missing, swapped, stale credentials, direct CLI and process isolation; distinguish local admin bypass, egress and privileged executor limits. Cleanup only own processes/containers/volumes; owner pins unchanged. |
| R10C-12 Non-regression | Historical local PGlite and Compose source/config unchanged; verify actual typecheck, unit/integration and legacy startup behavior for any later code changes. Native candidate must not claim entire Koali launcher or production protection. |

Each gate separately PASS/FAIL/BLOCKED/NOT_RUN with exact observed evidence and limits. A subfixture may be qualified without full R10C gate PASS; do not treat absence of tests or forced cleanup as positive evidence. No real deployment until required owner decisions and gates are satisfied.
<!-- operations-documentary-10c1-20261214:end -->


<!-- operations-documentary-10c4b1-20261215:begin -->
## Lot 10C-4B1 — protected launch qualification matrix (2026-12-15)

All rows below are NOT_RUN; they refine existing R10B/R10C/R09B, not replace them. Retained 10C-4A R3 fixture evidence is a prerequisite, not startup or production proof. Require positive identity/runtime evidence and causal negative results before any code adoption; generic process failure does not prove admission refusal. Separate simulated authority and real independent authority results.
 
| Gate | Area | Required evidence | Related full gates | Status |
|---|---|---|---|---|
| R10C4B-01 | Mode and launch | Dedicated protected entrypoints refuse absent, unsupported, legacy, fixture-10b2 or wrong-purpose selector before effects; production mode remains explicitly blocked in the candidate. Direct historical startup without protected credentials remains legacy; test credential bypass. | R10B-01/06; R10C-01/11 | NOT_RUN |
| R10C4B-02 | Configuration and secrets | Resolved independent project, no historical volumes, DB port off by default, no inherited URLs, distinct purpose/generation secrets, no extras or auto-maintenance. Missing/swapped/stale secret refused; check process/image/config/diagnostic exposure and direct paths. | R10C-01/02/11 | NOT_RUN |
| R10C4B-03 | Authority protocol | Positive test decision bound to nonce, launch, audience, purpose, generation, epoch, cluster/DB/login identity and policy digest. Refuse wrong key, malformed or oversized response, timeout, replay, expiry/clock anomaly, wrong transport identity. Real witness/transport remains separate blocking gate. | R10B-01/02/09; R09B-01/07 | NOT_RUN |
| R10C4B-04 | SQL identity | First logical decision before probe, read-only catalog identity; correct role/DB/cluster, OID/marker, role attributes/membership/ownership, policy and 2PC. Refuse wrong scope, stale marker, superuser/owner, auxiliary URL, or unauthorized probe; no general privilege added. | R10B-03; R10C-02/03 | NOT_RUN |
| R10C4B-05 | Startup race | Authority invalidated before probe, between probe and NestJS initialization, or before listen/heartbeat: no normal admission or effect, explicit causal refusal and cleanup. Positive path verified first. | R10B-01/02/04/05/08 | NOT_RUN |
| R10C4B-06 | API | Actual API HTTP startup, live/ready, auth/tenant boundary, mutation with expected role; wrong/lost admission refuses public routes, ingress, login and operational routes before effects; no false ACK. Separate process-local liveness. | R10B-04/08; R10C-05 | NOT_RUN |
| R10C4B-07 | Worker | Actual worker heartbeat, process/escalation/outbox work with separate role, controlled local/mock effects only. Refuse before first heartbeat and between work units; no real provider call, prove stabilization and closure. | R10B-05/08; R10C-05 | NOT_RUN |
| R10C4B-08 | Maintenance | Ordinary/provision/restore/frozen mode and direct script launch cannot obtain migration/seed credential or approval. Exact one-shot operation allowed only under maintenance with writers fenced; actual migrate deploy/checksums and owner seed, revoke after; uncertain result not blindly retried. | R10B-07; R10C-04/06 | NOT_RUN |
| R10C4B-09 | Loss, restart and fencing | Simulate loss, replay, quarantine and controller failure; gate latches closed, independent scoped fence and postconditions; valid Worker may continue after API-only fence where policy permits. Restart under old grant or frozen state refused, no automatic opening. Account for in-flight work separately. | R10B-08/09; R10C-07/08 | NOT_RUN |
| R10C4B-10 | Restoration isolation | Target role/generation remains closed after 10C-4A equality, wrong instance/generation/cluster or target-before-approval refused; source remains fenced, no control state/old ACL copied. No reconciliation or activation from fixture success. | R09B-04/07; R10C-09/10 | NOT_RUN |
| R10C4B-11 | Non-regression and cleanup | Historical sources/config/PGlite preserved; original and candidate actual typecheck/architecture/unit/integration and isolated PGlite startup as 10B3; fixture-10b2 remains distinct. Owner pins and own child/container resource cleanup. | R10B-10; R10C-12 | NOT_RUN |
| R10C4B-12 | Production blockers | Require independent durable witness, approved secret/credential isolation, authenticated real transport, physical topology, full writer/maintenance/provider inventory, real drain/reconciliation and security/publication gates. A fixture PASS never admits production or asserts full owner gates. | R09B-01..09; R10B-01..10; R10C-01..12 | NOT_RUN |

Run only with fresh random disposable project, unshared database, no real provider, no inherited production URLs/credentials. Verify owner pins before/after. Actual protected production profile must fail closed throughout the candidate campaign. Preserve exact old documents and code; code adoption is a later explicit gate. No Docker or runtime test is performed by this documentary installer.
<!-- operations-documentary-10c4b1-20261215:end -->


## Lot 10C-4B3 — convergence des entrées protégées (2026-12-16)

Qualification 10C-4B2 R2: 122 contrôles PASS, 147 tests, 532 références intactes. La non-régression historique PGlite originale et candidate et la vérification des empreintes post-installation constituent les conditions de 10C-4B3. Les gates propriétaires R09B, R10B et R10C restent ouvertes dans leur périmètre complet.


<!-- operations-10d2-20261216:begin -->
## Lot 10D-2 — Drainage coopératif et fencing

Qualification native du lot 10D, 16 décembre 2026 : 154/154 contrôles PASS (29 principaux, 52 drainage, 43 urgence, 30 non-régression candidate), 539 références préservées, verdict `DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED`. Le rapport exact est conservé dans le pack 10D-2. L'adoption de ces huit sources ne met pas en service un profil protégé réel; elle est conditionnée par le batch d'installation, la non-régression locale et l'approbation opérateur. Les gates R09B, R10B, R10C, R10C4B et R10D restent ouvertes dans leur périmètre propriétaire complet.

### Matrice 10D (preuve fixture, non gate propriétaire)

| Gate | Observation 10D | Périmètre complet |
|---|---|---|
| R10D-01 | Décision DRAINING authentique, fraîche et liée au lancement; tests source/transport | NOT_RUN |
| R10D-02 | Nouvelles admissions HTTP et redémarrages refusés pendant DRAINING | NOT_RUN |
| R10D-03 | Travail HTTP déjà admis terminé, attestations locales | NOT_RUN |
| R10D-04 | Unité Outbox terminale, successeur PENDING non claimé | NOT_RUN |
| R10D-05 | Pas de réouverture, pas d'attestation propre en urgence | NOT_RUN |
| R10D-06 | Deux sorties propres et fencing indépendant, zéro session | NOT_RUN |
| R10D-07 | Arrêt d'urgence : rollback, PROCESSING non réécrit, capture refusée | NOT_RUN |
| R10D-08 | Capture native après 10 prédicats vrais; restauration isolée, source inchangée | NOT_RUN |
| R10D-09 | Candidate PGlite 35/35 unitaires, 37/38 intégration (skip historique), health et heartbeat | NOT_RUN |
| R10D-10 | Témoin réel, enforcement autonome, effets externes et publication Kristal non qualifiés | NOT_RUN |

10D-2 réutilise le rapport PostgreSQL natif épinglé pour les mêmes huit sources; ne relance pas Docker. Il exige compilation/typecheck et les mêmes tests historiques PGlite dans une copie isolée candidate avant toute installation. La non-régression d'une base utilisateur existante et le lancement Koali complet ne font pas partie de cette preuve.
<!-- operations-10d2-20261216:end -->
