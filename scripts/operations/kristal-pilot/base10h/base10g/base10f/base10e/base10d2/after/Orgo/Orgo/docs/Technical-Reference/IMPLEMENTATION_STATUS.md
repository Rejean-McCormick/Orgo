> **Kristal v6 migration validation note (2026-10-01):** the migration snapshot reported architecture and TypeScript syntax/transpile checks; full npm/Prisma/database/browser acceptance was not rerun in that report. The formerly cited `../../VALIDATION_KRISTAL_V6.md` is missing from the supplied code and documentation archives; the claimed checks cannot be independently verified from that report here. Refer to [`../status/2026-10-01-kristal-v6-integration.md`](../status/2026-10-01-kristal-v6-integration.md) for implemented scope, not a substitute test result.

# Orgo — implementation status (2026-09-15)

This document describes the current development implementation and distinguishes **implemented source**, **automated validation evidence**, **browser evidence** and **remaining external/manual acceptance boundaries**.

The immutable tagged release-candidate baseline remains `v0.1.0-rc.1` at commit `60e3a250f98252735839816c8e0143bbdd7546bf`. The current development evidence below was collected against application commit `167f672998075b83ff72ac73f10d550f3ea73e9b` before subsequent documentation and repository-cleanup changes. The results below remain dated evidence and should not be treated as proof for the current working tree until validation is rerun.

## Active capabilities


| Area | Implemented source and connected behavior |
| --- | --- |
| Architecture | One Nest API/worker release, one PostgreSQL database, modular Intake / Work / Orchestration; active imports enforced by architecture checks |
| Work | Canonical Cases/Tasks, lifecycle and optimistic revisions, assignment, comments, edits, Case attachment/detachment, additive labels, scoped reads and mutations, immutable events |
| Evidence | Work-owned file storage, content hashes, authorized download, tombstones, optional byte purge, typed relations, paged timelines and connected inspector controls |
| Intake | Durable Signals, deduplication/fingerprint conflicts, pinned workflow version, email/webhook/offline adapters |
| Email | EML and mbox import, TLS IMAP poller, bounded MIME parsing and attachments, durable normalized envelope, authorized attachment retrieval and UI; mark Seen after acceptance |
| Workflow | Immutable JSON/YAML versions, pure evaluation/simulation, synchronous actions, outbox integration/notifications and `START_PROCESS` |
| Long processes | Frozen plans, ordered external/human/timer steps, explicit receipt predicates, deadlines, blocking, revision-protected decisions, current-principal reauthorization, adoption, declared compensation processes |
| External operations | Per-provider bridge ports, accepted versus succeeded receipts, authenticated final callbacks, terminal-receipt conflict detection and preserved operation identity on retry |
| Worker | PostgreSQL claims/leases/heartbeats/fenced commit, bounded retries/dead messages/redrive, process advancement, SLA escalation, fleet heartbeat and housekeeping |
| Authentication | Local scrypt, opaque sessions, logout, password change/recovery/invitation, single-use links, token issuance/revocation and account disablement |
| SSO | Optional OIDC HTTPS authorization-code/PKCE flow, browser binding, nonce/issuer/audience/signature/time validation and explicit tenant/issuer/subject enrollment |
| Permissions | Global roles plus existing scoped assignments activated as explicit Work grants for team/location/unit/custom; dedicated Task/Case scope fields and parent constraints |
| Communications | In-app/SMTP, plain-text versioned templates, read state, optional fixed SMS/webhook gateways with explicit delivery receipt and idempotency key |
| Maintenance | Assets, linked Work tasks, calendar reservations, overlap rejection and status transitions; product forms and calendar view |
| HR | Restricted Work creation, participant lifecycle additions, review transitions, wellbeing records, product forms and detail view |
| Education | Groups, member add/remove with tenant checks, linked support tasks, product forms and member view |
| Read side | Scoped overview/workload queries, timeline/list pagination, bounded CSV export with formula neutralization and supporting database indexes |
| Operations | Authenticated fleet/backlog/process overview, Prometheus gauges, structured HTTP spans, explicit retention, backup/empty-database restore scripts |
| Web | Shared product routes, profiles, operational forms, inspectors, identity/domains/process/communications/system/report views, account recovery and SSO entry |
| Offline | Explicit browser-local per-account/API queue, preview/export/replay, stable command IDs, visible conflicts and correction using new command IDs; tokens never stored in the queue |
| Public surface | Product-owned hosted entry, Orgo surface/route/profile export and permission-filtered command inventory; standalone has no Spaces dependency |
| Delivery | Single initial migration baseline, endpoint inventory, architecture-to-code map, runnable local validation command and examples |

## Current database baseline

The repository now carries a single Prisma baseline migration at `apps/api/prisma/migrations/00000000000000_initial/migration.sql`. This describes fresh Orgo deployment state together with `schema.prisma`; future schema changes should add forward migrations from this baseline.

## Current validation evidence

### Automated `deep` campaign — 2026-09-15

LevelUpDiag run `20260915T131608Z-acda063b` executed the `deep` selection against a clean `master` working tree at application commit `167f672998075b83ff72ac73f10d550f3ea73e9b`.

All **12/12 required levels passed**:

| Evidence area | Result |
| --- | --- |
| Diagnostic/context/inventory/hygiene | PASS |
| Security hygiene scan | PASS — 209 files scanned; no configured secret-pattern hits or high-risk sensitive filenames |
| Prisma generation | PASS |
| Architecture checks | PASS |
| API + web TypeScript checks | PASS |
| LevelUpDiag npm-launcher safeguards | PASS — 3/3 |
| Orgo unit tests | PASS — 16/16 |
| PostgreSQL migration | PASS |
| Native PostgreSQL integration | PASS — 33/33, 0 skipped |
| API + web production builds | PASS |
| npm dependency audit | PASS — 0 info/low/moderate/high/critical vulnerabilities reported |

The campaign summary verdict was **`ERROR` only at target-protection level** because the successful Next.js production build rewrote tracked `apps/web/next-env.d.ts`. No required validation level failed, warned, skipped or blocked. This is a build/repository-cleanliness issue, not evidence of a failed application test.

### Browser campaign — 2026-09-15

LevelUpDiag run `20260915T144942Z-2f927d7b` passed **24/24 required Chromium journeys** using one worker against the real local Orgo API, with:

- 0 skipped;
- 0 unexpected;
- 0 flaky;
- successful coverage of local login/common-login UI behavior, Work creation and lifecycle, stale revisions, comments, assignments, attachments, workflow publication/simulation, offline replay, CSV safety, permissions/team scope, Maintenance, Education and confidential HR work.

E17 mocks only the public SSO configuration response to validate the UI option. It does **not** prove real OIDC discovery/JWKS/authorization-code interoperability.

## Acceptance interpretation

The current source has strong automated evidence for the local application/runtime scope above. It is **not** a claim that every deployment or external integration is accepted. In particular, provider-specific interoperability, real OIDC-provider exchange, backup/restore execution, deployment/load characteristics and native Koali/Capsule admission remain separate evidence boundaries.

RC1 remains the official immutable tagged release baseline until a new release candidate is intentionally cut. See `docs/status/2026-09-15-current-status.md` for the dated status report.

## Concrete boundaries


- The Kristal v6 ecosystem path is implemented at the Orgo boundary using Interaction Kernel profiles `kristal.build.request/2.0.0`, `kristal.revision.request/2.0.0`, and inbound `kristal.artifact.ready/2.0.0`. Native provider-side Da’at/Kristal deployment remains an external interoperability boundary. Architect/kOA generic bridges and canonical Koali/Capsule packages remain separate explicit contracts. Konnaxion continues through its implemented Interaction Kernel profile boundary.
- A gateway must implement delivery/idempotency semantics for the chosen SMS or webhook provider. Browser push, a vendor-specific gateway and a built-in SMTP server are not claimed. The supplied email adapter consumes an existing IMAP server or mail archives.
- Core workflows, domain operations and UI are implemented to the documented generic contracts. Organization-specific HR/education processes, provider receipt predicates, routing rules and compensation operations must be configured with actual policy/content. Example plans are examples, not automatic deployment policy.
- Work scope identifiers are explicit authorization perimeters. A separate team/location hierarchy catalog or arbitrary policy language is not implied.
- Evidence is bounded to 1 MiB per Work file and 1 MiB total attachments per incoming message. Mail source parsing is bounded to 2 MiB. Large-file object storage is not bundled.
- The read side uses scoped operational queries and indexes. A separate analytical warehouse/materialized projection fleet is not required for this delivery and is not presented as implemented.
- Fresh Orgo deployments initialize from the current single migration baseline. Importing or reconciling an unrelated predecessor database is outside the supported repository-local deployment path.

These are the actual integration/configuration and acceptance boundaries. No endpoint fabricates external success or depends on Spaces to keep Orgo functional.

### Interaction Kernel (Konnaxion)

Implemented in the main Orgo product: authenticated `POST /api/v3/ik/interactions`, `governance.decision.execute/1.0.0` admission, semantic idempotency, active workflow resolution and handoff to the existing `Signal`/outbox/workflow path. Konnaxion accountability output uses `accountability.impact.publish/1.0.0`. **Qualification state:** implementation present; cross-product E2E pending.

### Kristal v6 / Da’at

Implemented in the main Orgo product: a `kristal` integration operation with `build` freezes the selected Case/Task into a content-digested ArtifactRef, persists it inside the IntegrationOperation, and delivers `kristal.build.request/2.0.0` to Da’at through the IK bridge after commit. `revise` uses `kristal.revision.request/2.0.0`. `kristal.artifact.ready/2.0.0` is admitted inbound and persisted as an Orgo Signal.

The implementation preserves returned `actionability` metadata but does not execute it directly. Orgo workflow/RBAC remains the execution authority.

## 2026-12-07 — ESCO role/task annotation (prepared, qualification pending)

The additive implementation and forward migration are described in [ESCO work references](ESCO_WORK_REFERENCES.md). Architecture and syntax checks passed in the preparation environment. Dependency-backed TypeScript checks, Prisma generation, migrations, unit/integration runtime and real World qualification remain pending; dependencies were absent and npm registry DNS unavailable. No new external provider or certification is claimed.


<!-- operations-documentary-09b-20261211:begin -->
## 2026-12-11 — Kristal PRF-25 native recovery fixture (lot 09A R4; production blocked)

Dated local Windows evidence, `Kristal_Operations_Lot09_Result_c499c2f63a6a.zip` (report UTC 2026-12-12T00:00:54Z to 00:02:24Z; 2026-12-11 evening America/Toronto). Verdict `OWNER_SERVICE_FIXTURE_PASS_PRODUCTION_BLOCKED`. The report has 32/32 main checks, 7 capture-service and 14 restore-service assertions true, 70 pinned runtime/config files checked before/after (revision b657a971453929ddf871a9c3c02cc7f98bc599c9423b7fa5b7257d1a591aa186), 389 foundation/source pins, 140 embedded Diag resources, 14 negative codec cases and 15 V9-Materializer levels PASS. Prisma 5.14.0 reviewed generated/source pair; no schema/migration edit. Two owner migrations applied on disposable PostgreSQL 16.13. Source and restored inventories identical before reconciliation: 78 tables, 52 rows across 18 populated tables, 239930-byte native dump, 122728-byte archive. Source unchanged after reconciliation; fixture container removed. Evidence is limited to the report's pinned scope, not a full local acceptance or release.

Actual owner classes exercised: tenant boundary, concurrent idempotent commands, rollback, native SKIP LOCKED, restored idempotency, process plan/revision/deadline, mock receipt settlement and no duplicate mock effect, explicit human approval, future timer preservation, targeted logout, selective mock release. The test observed a valid restored old session, an external effect without ack and reclaim of an expired uncertain lease. A fixture-only gate held missing receipts. All provider adapters were replaced, fetch denied, host not an OS egress sandbox; no actual HTTP server or worker loop, no live writer freeze, bulk credential policy, production provider reconciliation, durable activation, real-data protection/publication or RPO guarantee. No Da'at operation. New lot 09B design in TARGET_ARCHITECTURE.md, COMPLETION_DECISIONS.md, ARCHITECTURE_TO_CODE.md and LOCAL_VALIDATION.md remains unimplemented. Do not promote these results to production readiness or replace earlier release qualification.
<!-- operations-documentary-09b-20261211:end -->


<!-- operations-documentary-09j-20261212:begin -->
## 2026-12-12 — experimental control, fencing and recovery convergence (09C–09I)

All results below are dated Windows fixture reports; exact report/archive digests and reported check inventories are in the companion EVIDENCE_09J.json. 09A remains the preceding owner-service fixture baseline. These are **not full R09B gate passes**, a release or runtime implementation. Later suites inherit tests: do not add their totals as independent coverage.

| Lot / result archive suffix | Recorded result | Boundary / negative observation |
|---|---|---|
| 09C R2 `fa40ea94b329` | 35 functional + 1 observed limit, 119 pins | SQLite synthetic authority; coherent whole-store rollback undetected. |
| 09D R2 `0b237a3c30c6` | 31 native PASS + 1 observation; 14 unit; 119 pins | PostgreSQL 16.13 controlled roles, 78 tables; NOLOGIN alone leaves sessions; trusted admin and no cross-store atomicity. |
| 09E `79b76cba15e3` | 27 functional + 2 observations, 119 pins | Emulated separate witness; joint rollback and SQL non-revocation remain. Pending intent blocks. |
| 09F `8dd38dad2f4d` | 56 native PASS + 1 observation; 67 unit; 495 pins | Coordinated actual v9 reconstructed dump, 78 tables/6 fixture rows/2 external members, 15 Diag levels; source unchanged. Witness loss needs explicit SQL fencing; CONNECT marker copyable with cluster rollback. |
| 09G `5fb3977b1f01` | 51 native PASS + 2 observations; 81 unit; 495 pins | Guard/watchdog lease on UPDATE organizations only; fencing observed after ~23s, not deadline. Watchdog loss allows fresh login and prior mutation commit. |
| 09H `4fc5ea8fcbab` | 20 native PASS + 2 observations; 95 unit; 495 pins | Deferred trigger rejects ordinary late commits on fixture paths; SET CONSTRAINTS IMMEDIATE and PREPARE/COMMIT PREPARED bypass; no generic commit barrier. |
| 09I `faca3b43cc3c` | 20 native PASS + 1 observation; 115 unit; 495 pins | One typed rename, Linux peer identity inside Docker, 2PC disabled, blocked UPDATE controller-loss test; direct writer identity overrides timeout; no actual Prisma boundary. |

All fixtures production-blocked. No actual HTTP/worker integration of these mechanisms, exhaustive deployment writer inventory, bulk credential invalidation, real provider reconciliation, independent physical witness, protected publication/key policy or absolute commit/fencing guarantee. See TARGET_ARCHITECTURE lot 09J for design convergence and LOCAL_VALIDATION for outstanding gates. No code, migration, version or existing contract changed by 09J.
<!-- operations-documentary-09j-20261212:end -->


<!-- operations-documentary-10b1-20261212:begin -->
## Lot 10B-1 — dated evidence and non-claims

10A Windows report `Kristal_Operations_Lot10A_Result_dd1858974a94.zip`: ROLE_SEPARATION_PRISMA_FIXTURE_PASS_PRODUCTION_BLOCKED, 19 main checks, PostgreSQL 16.13, 517 owner pins before/after; actual Prisma 5.14 service calls, selective API fencing with worker continuing, isolated restore of 78 tables without source ACL. 70.24 seconds. Broad application DML and privileged fixture admin, raw migration SQL, no HTTP startup/worker loop, no full writer inventory or actual deployment isolation. No new runtime changes in 10B-1. D10B-01..06 and R10B-01..10 are design and required tests, not implementation evidence. All R10B checks and full R09B gates remain NOT_RUN; production BLOCKED. Existing profiles unchanged.
<!-- operations-documentary-10b1-20261212:end -->


<!-- operations-documentary-10b3-20261214:begin -->
## 2026-12-14 — 10B-2 R11 fixture evidence and 10B-3 adoption scope

`Kristal_Operations_Lot10B2_Result_58c2da92d794.zip`, SHA-256 `0752dddef1f4afdefb70eb95f02ecf3a15a8c542056ecf45350b5bbf210e1fa7`: `STARTUP_ADMISSION_FIXTURE_PASS_PRODUCTION_BLOCKED`. 41 PASS, 1 OBSERVED_LIMITATION, 109 harness tests (76 Python, 33 Node), 517 owner pins before/after, 64 pack pins, Node 22.11.0, PostgreSQL 16.13, Prisma 5.14.0. True compiled API/worker, 15 causal refusals, two positive identity probes, two-tenant HTTP mutation, heartbeat/local Outbox, authority-loss closure observed 0.740 s, no automatic regrant, independent manual SQL fence and clean restart refusal; all fixture cleanup PASS. SQL remains connectable before independent fencing. Direct Node executable and Windows Job Object resolved harness ownership; Python cleanup contribution not isolated. Exact qualified files are eligible for 10B-3 inactive-by-default adoption only after the local regression and successful installation report. No PGlite PASS asserted by R11. No production qualification or protected deployment activation; all full owner gates remain NOT_RUN.
<!-- operations-documentary-10b3-20261214:end -->


<!-- operations-documentary-10c1-20261214:begin -->
## 2026-12-14 — 10B-3 adoption evidence and 10C-1 design

Dated report `Kristal_Operations_Lot10B3_Result_02493ba6ac94.zip` records `FIXTURE_CODE_ADOPTION_PASS_PRODUCTION_BLOCKED`, R3, ADOPTED. 530 initial and 532 final owner references; 15 adopted paths (6 docs, 7 modified code, 2 new code), 13 backed-up originals. Baseline and candidate each 35 unit PASS, 37 integration PASS + one expected native SKIP LOCKED skip, compilation/typecheck/architecture, actual isolated memory PGlite API live/ready 200 and worker heartbeat, cleanup PASS. Candidate 33 admission tests. See EVIDENCE_10C1.json for exact report hashes. The full Koali launcher, actual protected deployment, true witness and all full R09B/R10B gates remain unqualified. Existing deployment not changed.

10A is prior partial evidence: five fixture roles, 19 checks, selective API/worker fencing, 21 permission denials, 78 tables restored without owner/source ACL, broad DML and fixture admin, raw SQL migrations only. 10C-1 is documentary alignment on the actual post-10B3 tree; no new native SQL, Compose or production deployment evidence. All R10C gates NOT_RUN. No new secrets, roles, grants, maintenance commands, migration or runtime activation installed.
<!-- operations-documentary-10c1-20261214:end -->


<!-- operations-documentary-10c4b1-20261215:begin -->
## 2026-12-15 — 10C-2, 10C-3 and 10C-4A retained native fixture evidence

| Report | Verdict and bounded evidence |
|---|---|
| Kristal_Operations_Lot10C2_Result_966553297886.zip (SHA-256 6f717b6215e450ccc4fda4799139699ee0c49ae1c4ff8572812988cdb237044c) | PROVISIONING_PRISMA_ACL_FIXTURE_PASS_PRODUCTION_BLOCKED; 43 PASS, 532 pins; real migrate deploy/history, explicit ACL, role/credential separation and restore fixture. |
| Kristal_Operations_Lot10C3_Result_a656bbec69ad.zip (SHA-256 f651df89bf86246137532541941d8d2016588a59ca02caf69f8ab1e24a6bf1be) | SCOPED_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED; 29 PASS, 532 pins; bounded two-phase close/finish, selective termination and four audit events, fixture administrator authority. |
| Kristal_Operations_Lot10C4A_Result_5e09e021dff6.zip (SHA-256 d452cdecf95e53867aacb71a58b3c21eb35ab372f6b585fdd9a80b132e3ac140) | COMPOSE_CONVERGENCE_FIXTURE_PASS_PRODUCTION_BLOCKED; R3, 67 PASS, 83 harness tests, 532 pins before/after, 93 pack pins, Compose 5.5.1/PostgreSQL 16.13/Prisma 5.14.0, duration 120.470 s. Standalone disposable DB, 10 closed roles initially, 11 distinct generated SCRAM secrets including bootstrap, actual migrations and class-level API/worker probes, selective scoped fence and rollback, 78 business tables + history (52 rows), 3 sequences, 246919-byte archive, controlled empty-public schema preparation, single transaction restore without ACL/owner/control-state import, source equal and target closed, resource cleanup PASS. |

These reports provide fixture-scoped evidence, not runtime protection, host secret isolation, independent durable authority or production activation. 10C-4A did not start the actual API or Worker processes in its Compose project and uses administrator-issued test approvals. External effects, real drain and witness/keys/storage remain blocked. 10C-4B1 is documentary design only. No code or runtime qualification, configuration, migration, deployment or secret changes in this lot. All R10C4B and full R09B/R10B/R10C gates remain NOT_RUN at full owner scope.
<!-- operations-documentary-10c4b1-20261215:end -->


## Lot 10C-4B3 — convergence des entrées protégées (2026-12-16)

Le rapport 10C-4B2 R2 (PROTECTED_STARTUP_BATCH_FIXTURE_PASS_PRODUCTION_BLOCKED) confirme les véritables entrées protégées, migration et seed à usage unique, refus causaux, fencing, conservation et cible fermée. L’adoption 10C-4B3 est conditionnée par les preuves locales de non-régression et les 539 empreintes finales; aucune qualification de production n’est inférée.


<!-- operations-10d2-20261216:begin -->
## Lot 10D-2 — Drainage coopératif et fencing

Qualification native du lot 10D, 16 décembre 2026 : 154/154 contrôles PASS (29 principaux, 52 drainage, 43 urgence, 30 non-régression candidate), 539 références préservées, verdict `DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED`. Le rapport exact est conservé dans le pack 10D-2. L'adoption de ces huit sources ne met pas en service un profil protégé réel; elle est conditionnée par le batch d'installation, la non-régression locale et l'approbation opérateur. Les gates R09B, R10B, R10C, R10C4B et R10D restent ouvertes dans leur périmètre propriétaire complet.

### Preuves et limites 10D

Drainage : fermeture observée à 0,207 s, deux compteurs actifs 1→0, COMMIT HTTP et Outbox SUCCEEDED vérifiés; successeur PENDING, zéro session après fencing. Capture native 246 397 octets, 79 entrées de données (78 tables métier + historique Prisma), restauration fermée égale, source inchangée, ACL source non réimportées. Urgence : fermeture observée à 0,406 s, arrêt incomplet, 3 sessions terminées, mutation annulée, Outbox PROCESSING conservé; capture interdite et archive absente. Ces mesures sont des résultats de fixture, non SLA. Les états durables, secrets, horloges, identité réelle du témoin, effets réels, exhaustivité et Kristal restent ouverts. L'état ADOPTED n'est attesté que par le rapport 10D-2: 540 références finales et 13 originaux sauvegardés, pas par ce texte.
<!-- operations-10d2-20261216:end -->
