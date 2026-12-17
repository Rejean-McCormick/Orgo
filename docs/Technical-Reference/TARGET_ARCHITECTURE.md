# Orgo — Target Architecture

> **Delivery reference (2026-09-09):** `IMPLEMENTATION_STATUS.md` distinguishes implemented behavior from the remaining target; `IMPLEMENTATION_DECISIONS.md` defines the adopted implementation refinements.
**Status:** Canonical target architecture for Orgo vNext.

**Relationship to the current implementation:** this document defines architectural direction and invariants. `IMPLEMENTATION_STATUS.md` records dated implementation evidence, `ARCHITECTURE_TO_CODE.md` maps active ownership, and the executable Prisma schema/migrations remain authoritative for physical persistence.

## 1. Architectural thesis

Orgo should evolve as a **modular monolith oriented around operational work**, with a deterministic transactional core and durable asynchronous boundaries for long-running or external effects.

```text
                         ORGO
                    Modular Monolith
                           │
       ┌───────────────────┼────────────────────┐
       │                   │                    │
     INTAKE               WORK             ORCHESTRATION
     Signals           Cases + Tasks          Workflow
     normalization     assignments            Routing
     deduplication     comments               Escalation
       │               work events            Actions
       └───────────────────┼────────────────────┘
                           │
                   Domain events + Outbox
                           │
              ┌────────────┼─────────────┐
              │            │             │
       Communications   Integrations   Insights
       notifications    Kristal        projections
       channels         Konnaxion      reports
                        Architect
                        kOA
```

Cross-cutting platform capabilities:

```text
Tenancy / Identity / RBAC
ExecutionContext
Configuration
Persistence / transactions
Idempotency
Audit
Observability
```

The target is **not** a network of Task/Case/Workflow microservices. Internal module boundaries are code and ownership boundaries first.

## 2. Primary bounded contexts

### 2.1 Intake

Intake owns receiving and normalizing incoming facts/requests before they become work.

Responsibilities:

- accept input from HTTP/UI, email, webhooks, timers, offline replay and external integrations;
- normalize source-specific envelopes into an Orgo Signal contract;
- enforce idempotency/deduplication;
- persist accepted Signals;
- invoke orchestration/evaluation without directly mutating Task/Case tables.

Target flow:

```text
external input
→ inbound adapter
→ normalize
→ deduplicate / idempotency
→ persist Signal
→ evaluate / route
→ explicit work actions
```

### 2.2 Work

`Work` is the central operational bounded context.

```text
Work
├── Cases
├── Tasks
├── Assignments
├── Comments
└── Work Events
```

`Case` and `Task` remain distinct concepts:

- **Case** = durable situation/context and primary operational workspace;
- **Task** = canonical executable unit of work.

They are grouped because they share transactional rules, tenant boundaries, actors, lifecycle evidence and domain-module integration.

### 2.3 Orchestration

Orchestration owns process decisions, not the work records themselves.

```text
Orchestration
├── Workflow evaluation
├── Workflow instances/versions
├── Routing
├── Escalation/SLA
└── Action dispatch
```

The Workflow evaluator remains deterministic and side-effect free:

```text
WorkflowContext
→ matching/version-pinned rules
→ ResolvedWorkflowAction[]
```

An Action Executor/Dispatcher applies the resolved actions through the owning modules.

### 2.4 Communications

Communications owns outbound notification intent and delivery coordination. Delivery channels are adapters.

```text
Notification
→ channel adapter
   ├── email
   ├── push
   └── other future channels
```

Inbound email does **not** belong to the same responsibility: inbound email is an Intake adapter that produces Signals.

### 2.5 Domain modules

Maintenance, HR, Education and future domains refine Work. They may own extension state but must enter canonical work mutations through Work public APIs.

```text
domain request
→ domain validation/context
→ Work public API
→ Case/Task
→ domain extension/link rows
```

### 2.6 Insights

Insights is a read/projection boundary. It may use materialized views, reporting tables or a separate warehouse when justified, but it is never the write authority for operational state.

### 2.7 Integrations

Each external system receives its own explicit port/adapter and Anti-Corruption Layer (ACL).

```text
Orgo core
  ↓ owner transaction + outbox
Integration port
  ↓ post-commit boundary
Interaction Kernel
  ↓
Da’at
  ↓
Kristal artifact
```

For Kristal v6, this knowledge-publication path is implemented: Orgo freezes the selected Work snapshot into the IntegrationOperation, delivers a `kristal.build.request/2.0.0` or revision request through Interaction Kernel to Da’at, and can receive `kristal.artifact.ready/2.0.0` as a local Signal. The same ownership rule applies to Konnaxion, SemantiK Architect and kOA-facing integrations: each external system owns its own authoritative state.

Interaction Kernel is a protocol boundary, not a database or artifact store. Da’at is the translation/compilation boundary toward Kristal. Orgo stores only the operational request state and the references/receipts needed to correlate resulting artifacts.

## 3. Signal becomes a first-class persisted object

The active runtime persists `Signal` as a canonical accepted-input/evidence object; see `IMPLEMENTATION_STATUS.md` and `ARCHITECTURE_TO_CODE.md` for current implementation evidence and ownership.

A Signal represents accepted incoming evidence/input before or alongside the work it causes.

Target logical fields include:

```text
id
organization_id
source
external_reference
idempotency_key
type / classification / severity
title / description
payload or payload_ref
received_at
processed_at
status
```

Relationships should make the operational chain visible:

```text
Signal ──► Case
   └─────► resulting Tasks (directly or through Case/action evidence)
```

A Case may accumulate several Signals over time. A Signal need not always create a new Case.

## 4. Workflow source of truth and versioning

The target source of runtime truth is persisted, version-pinned workflow configuration.

```text
WorkflowDefinition
  └── WorkflowVersion 1
  └── WorkflowVersion 2
  └── WorkflowVersion 3
             │
             └── WorkflowInstance pins version 3
```

Filesystem/YAML remains useful as:

- authoring format;
- import/export format;
- seed/configuration artifact;
- test fixture.

It must not remain an unrelated second runtime source of truth.

A running WorkflowInstance must be able to identify the exact immutable ruleset/version/hash it used.

## 5. Action execution model

Resolved workflow actions are classified by effect type.

### 5.1 Internal transactional actions

Examples:

```text
CREATE_CASE
CREATE_TASK
UPDATE_TASK
ASSIGN_TASK
SET_METADATA
ADD_LABEL
```

These normally execute synchronously inside Orgo through owner services and, when required, one database transaction.

### 5.2 Durable asynchronous actions

Examples:

```text
NOTIFY
KRISTAL_*
KONNAXION_*
ARCHITECT_*
publish/distribute
other long-running external effects
```

These use the transactional outbox pattern:

```text
business mutation
+ OutboxMessage
      │ same DB transaction
      ▼
commit
      ↓
Orgo worker
      ↓
external/channel adapter
      ↓
receipt / retry / terminal failure
```

Do not perform a remote side effect between an operational database mutation and its commit. A cross-system operation never extends the local ACID transaction: the owner commits first, then delivery/reconciliation proceeds asynchronously and idempotently.

## 6. OutboxMessage and IntegrationOperation are different concepts

### OutboxMessage

Infrastructure delivery record answering:

> What must be delivered/processed reliably after this transaction commits?

Target fields include event/message type, aggregate reference, payload, status, attempt count, availability time, correlation/causation IDs and timestamps.

### IntegrationOperation

Operational record answering:

> What external operation did Orgo request and what happened to it?

Target fields include:

```text
organization_id
provider
operation
subject_type / subject_id
external_reference
status
idempotency_key
correlation_id
request metadata
receipt/error
started_at / completed_at
```

This prevents external states from leaking into `Task.status` or `Case.status`.

## 7. ExecutionContext is a platform primitive

Every protected entry path resolves one execution context before application logic:

```text
ExecutionContext
  organizationId
  actorUserId / actor type
  permissions or authorization reference
  correlationId
  causationId
  idempotencyKey
  source
```

Rules:

- caller-supplied organization IDs are never authorization by themselves;
- application services receive tenant/actor context explicitly;
- controllers/adapters do not invent different tenant resolution rules per endpoint;
- correlation/causation identity propagates into work events, audit and integration operations.

## 8. Idempotency is a first-class invariant

Idempotency is required at retry-prone boundaries:

- Signal ingestion;
- email/webhook ingestion;
- offline replay;
- workflow external actions;
- outbox consumers;
- external integration operations.

The effective uniqueness boundary should normally include organization + operation/source + idempotency key.

Retries must not create duplicate business effects.

## 9. Event taxonomy

Do not collapse every record into one generic event stream.

### Domain event

A business fact produced by an accepted state transition.

Examples:

```text
SignalReceived
TaskAssigned
CaseResolved
```

### Audit/security event

Evidence of who/what performed or attempted an operation, including compliance/security context.

### Integration message

A durable request/result crossing an asynchronous or external boundary.

Examples:

```text
KristalValidationRequested
NotificationDeliveryRequested
```

Orgo may persist all three categories, but they have different semantics and retention/processing rules.

## 10. Persistence and CQRS policy

Orgo remains state-oriented, not Event-Sourced.

Canonical operational state lives in PostgreSQL/Prisma-backed models, with immutable history where useful.

Use **light CQRS** only where read shapes differ materially from write shapes:

```text
operational Work state
      ↓ events/projection update
read projections
      ├── My Work
      ├── Supervisor workload
      ├── Operations dashboard
      └── Insights/reporting
```

A separate warehouse, ORM or broker is an implementation option, not an architectural requirement.

### 10.1 Operational state versus knowledge artifacts

The architectural direction distinguishes three planes:

```text
1. Orgo operational state      mutable, transactional, Orgo-owned
           ↓ snapshot/export
2. Kristal State artifact     immutable/content-addressed knowledge/state
           ↓ deterministic build
3. Runtime materialization     derived query/index representation
```

Only plane 1 may drive Orgo transactional mutations. Plane 2 may be referenced by `ArtifactRef`-style metadata. Plane 3 may be cached or rebuilt and must never become an independent write authority for Orgo.

<!-- operations-documentary-20261211:begin -->
### 10.2 Organisation-operations — proposed durable recovery target (2026-12-11)

This is a documentary target for owner review, not a claim of implemented persistence or an adopted wire format. Preserve the three planes in 10.1. Orgo owns its transactional state and all export/import authorization. The proposed common Arketype usage profile `organisation-operations` describes independent Orgo and Konnaxion Kristals; it does not make their data stores or authority common.

Distinguish an authorized, immutable semantic export (plane 2) from an operational recovery point. A recovery point must cover the declared owner scope, consistent operational state, schema and application versions, stable identities, relations, attachments and other required external state, integrity and provenance. The representation of a complete recovery payload within or by an exact private reference from a Kristal remains an open contract decision. No arbitrary SQL-as-assertion format, new storage authority or implicit Framework migration is adopted here.

The target provides periodic recovery points and a point before controlled shutdown, not only shutdown-time export. The latest verified recovery point survives failure of a new attempt. A forced stop cannot guarantee the last uncheckpointed writes. RPO/RTO, physical storage, encryption/key handling, retention and consistency protocol must be defined by the owner and operator before implementation. The local volatile PGlite path is not promoted to durable storage by this design; PostgreSQL/Prisma remains the operational authority.

Recovery is owner-authorized into an isolated compatible target. Preserve tenant boundaries, identities, revisions, workflow versions, timers, process state, audit history and durable outbox semantics. Workers and external dispatch remain disabled until validation, authorization and reconciliation of pending/uncertain effects. No automatic replay of already delivered actions. Provider idempotency remains required. Semantic exports and derived projections do not restore a database by themselves. Secrets, credentials and sensitive data need separate owner-approved policies; never export them into public knowledge or diagnostic ZIPs. Koali may consume a future owner lifecycle receipt but must not read or write Orgo tables.

Implementation and native recovery validation are deferred until the owner approves the contract and the corresponding validation plan. See LOCAL_VALIDATION.md for the candidate acceptance gate.
<!-- operations-documentary-20261211:end -->

## 11. Runtime/deployment shape

The expected deployment may contain multiple processes without becoming microservices:

```text
orgo-web
orgo-api
orgo-worker
postgres
```

`orgo-api` and `orgo-worker` share:

- the same domain/application code;
- the same module ownership rules;
- the same release/version;
- the same operational database contract.

The worker handles outbox processing, retries, scheduled escalation, projection updates and long-running integrations.

Start with a PostgreSQL-backed outbox worker. Introduce Redis/RabbitMQ/Kafka only when measured scale or delivery requirements justify a broker.

## 12. Resilience policy

Apply resilience at faillible boundaries, not indiscriminately inside the monolith:

```text
timeout
bounded retry
exponential backoff + jitter
circuit breaker
concurrency/bulkhead limits
idempotency
DLQ/manual intervention when async processing cannot progress
```

Graceful degradation must preserve business meaning. Example: failure of a required Kristal validation cannot be converted into implicit approval; the workflow must remain waiting/blocked/degraded according to policy.

## 13. Observability policy

Operational flows should propagate structured identifiers when available:

```text
request_id
correlation_id
causation_id
organization_id
actor_id
signal_id
case_id
task_id
workflow_instance_id
integration_operation_id
```

Use three complementary signals:

- logs explain individual behavior;
- metrics detect system behavior;
- traces connect distributed/async behavior.

Health must distinguish at least liveness and readiness. Optional hosts such as Koali Spaces must not make standalone Orgo unhealthy merely because the host is absent.

## 14. Selective hexagonal architecture

Do not create ports/repositories/facades for every CRUD table.

Use explicit ports/adapters where they protect a meaningful boundary:

- inbound HTTP/email/webhook/offline replay;
- Kristal/Konnaxion/Architect/kOA integrations;
- notification delivery channels;
- persistence interfaces where domain tests/transaction ownership benefit;
- optional infrastructure such as broker/warehouse implementations.

External SDK/domain types must stop at the ACL/adapter boundary.

## 15. Dependency rules

The dependency graph is more important than the folder names.

```text
Domains ───────► Work public API
Intake ────────► Orchestration public API
Orchestration ─► Work public API
Insights ──────► read/projection interfaces
Integrations ──► Orgo application ports
```

Forbidden examples:

```text
domain module ─X→ raw Task/Case persistence
integration    ─X→ Orgo DB mutation
Insights       ─X→ operational state mutation
Work           ─X→ HR/Maintenance/Education internals
Orgo core      ─X→ external provider model
```

Enforce these rules with architecture tests/linting, not documentation alone.

## 16. Target code organization

A possible physical layout:

```text
apps/api/src/orgo/
  platform/
    execution-context/
    persistence/
    transaction/
    observability/
    idempotency/
    outbox/
    config/

  modules/
    tenancy/
    identity/
    intake/
      signals/
    work/
      cases/
      tasks/
      assignments/
      comments/
      events/
    orchestration/
      workflow/
      routing/
      escalation/
      actions/
    communications/
      notifications/
    domains/
      maintenance/
      hr/
      education/
    sync/
    insights/

  adapters/
    inbound/
      http/
      email/
      webhook/
    outbound/
      email/

  integrations/
    kristal/
    konnaxion/
    architect/
    koa/
```

This tree is illustrative. Ownership and dependency rules are normative; exact folder names may evolve with the implementation.

## 17. Patterns selected from the Senior Architect corpus

| Pattern | Decision |
|---|---|
| Modular Monolith | **Primary architecture** |
| Hexagonal Architecture | **Selective at meaningful boundaries** |
| Anti-Corruption Layer | **Required for external systems** |
| Idempotency | **Required at retry-prone boundaries** |
| Transactional Outbox | **Required for durable post-commit effects** |
| CQRS | **Light/read-side only** |
| Circuit Breaker / timeout / backoff | **External/faillible boundaries** |
| Bulkhead | **External/AI/high-cost workloads when needed** |
| Graceful Degradation | **When semantically safe** |
| DLQ/manual redrive | **Async poison/permanent failures when needed** |
| Saga/process manager | **Only for long-running cross-system workflows** |
| Broker Pub/Sub | **Not required initially** |
| Event Sourcing | **Not selected** |
| Microservices | **Not selected at current scale/shape** |
| BFF as separate service | **Not selected currently** |
| Sharding / Cell architecture / Service mesh | **Not selected currently** |

## 18. Implementation strategy

The repository now has one active runtime, one Prisma persistence model and one public API routing convention. Evolution should preserve those single-authority boundaries rather than reintroducing parallel implementations.

### Database evolution

- `apps/api/prisma/schema.prisma` is the Prisma model authority.
- `apps/api/prisma/migrations/00000000000000_initial/migration.sql` is the fresh-deployment baseline.
- Future physical schema changes add forward migrations from that baseline.
- Database-only invariants, indexes, triggers or constraints that Prisma cannot model remain explicit migration SQL and must be covered by validation.

### Module evolution

- Work remains the owner of canonical Case/Task mutations.
- Intake remains the owner of accepted Signals and inbound normalization.
- Orchestration remains the owner of deterministic evaluation, routing and durable process decisions.
- Domain modules enter canonical Work APIs instead of creating competing lifecycles.
- External providers remain behind explicit ports/adapters and receipt semantics.

### Acceptance discipline

- Source/schema/tests determine implementation truth.
- `IMPLEMENTATION_STATUS.md` records dated evidence only.
- `LOCAL_VALIDATION.md` is rerun after structural changes before the current working tree is described as validated.
- Native external/host compatibility is claimed only against supplied and tested real contracts.

## 19. Non-negotiable architectural invariants

1. Orgo stays organization/tenant scoped.
2. Work owns canonical Case/Task mutations.
3. Signal is accepted/persisted before retry-prone orchestration causes duplicate effects.
4. Workflow evaluation stays deterministic and side-effect free.
5. Internal ACID transactions are preferred over internal sagas.
6. External/long-running effects are durable, idempotent and receipt-driven.
7. External state never becomes Orgo Task/Case status by implication.
8. Insights/read models cannot mutate operational state directly.
9. Koali hosting remains optional; Orgo stays standalone-capable.
10. Module dependency rules are enforced in code/CI.

## Completion delivery reference — 2026-09-09

The active implementation and its remaining external-contract boundaries are recorded in `IMPLEMENTATION_STATUS.md`. See `COMPLETION_DECISIONS.md` for durable processes, receipt predicates, Work scopes, identity and evidence semantics; `ARCHITECTURE_TO_CODE.md` for source ownership; `LOCAL_VALIDATION.md` for the final acceptance to run locally. Historical validation results do not validate the completion changes.

<!-- operations-documentary-04-20261211:begin -->
## Supplement to 10.2 — local recovery design decisions (lot 04)

Owner-review target: preserve PostgreSQL/Prisma as the sole mutable operational authority. Produce a consistent owner checkpoint and a protected, self-contained immutable Kristal recovery package; retain the last verified point until a new one is completely validated and durably committed. Semantic projection is independent of the opaque recovery data. A missing payload/key/dependency or unsupported version is not recoverable. No direct database restore from semantic assertions. The existing Kristal v6 build/revise path through IK/Da’at is unchanged and must not be invoked as a dependency of local conservation. A separate local owner-authorized build/archive path is to be qualified with actual Kit/Framework contracts; no new direct write to existing canonical Kristal state or version migration is authorized.

For the first implementation qualification, use isolated PostgreSQL 16 fixtures, two organizations and all required model/field/attachment dependencies. Distinguish full-instance recovery from a tenant-scoped semantic export; tenant-scoped recovery is not assumed to be lossless. Freeze or otherwise establish a documented consistent checkpoint across writers and external content. Keep the worker and dispatch disabled during restore until independent validation and reconciliation of delivered/pending/uncertain effects. Periodic and controlled-stop checkpoints are the target, not a claim of zero loss from an unexpected termination. Runtime integration, physical directory, RPO/RTO, key management, exact owner-native encoding and the recovery contract remain open until supported by evidence. Do not stop the current volatile local stack merely to test this design.
<!-- operations-documentary-04-20261211:end -->

<!-- operations-documentary-07-20261211:begin -->
## Supplement to 10.2 — owner recovery contract, design 0.1 (lot 07)

PRF-25 is descriptively admitted. Lot 06 observed native v9 artifact construction, byte reconstruction, private-workspace-style local archival and V9-Materializer on synthetic OPEN fixtures only. No real confidentiality, native owner codec or database recovery is qualified. This owner-review specification defines the first testable contract; it does not adopt a wire schema, migrate v6 or create a runtime endpoint.

**Recovery unit.** One complete Orgo instance on PostgreSQL 16, including both synthetic organizations for qualification. The database is the sole mutable operational authority. Scope is full-instance; no tenant-filtered recovery is claimed. Preserve original identities, schema/migrations, relations, versions, event ordering, timers, idempotency, process and outbox state. Use the existing `scripts/operations/backup.sh` custom-format PostgreSQL dump (`pg_dump --format=custom --no-owner`) as the initial native payload and existing empty-target restore procedure (`pg_restore --single-transaction --exit-on-error --no-owner`). These scripts do not themselves establish all recovery requirements. Preserve and verify required database ACL/role dependencies separately; never restore cluster-wide roles or credentials implicitly. No live PGlite-to-PostgreSQL migration or automatic conversion is authorized. The volatile Koali path remains a distinct development mode.

**Checkpoint.** For first qualification, quiesce owner writes, drain in-flight transactions and pause worker, schedules, ingestion, sync and all dispatch; record the consistency point only after verifying the freeze. Do not force-acknowledge or silently discard pending effects. Capture the database and all required external content under the same verified freeze; release the freeze according to the owner procedure, not on a guessed timeout. The dump alone covers `WorkAttachment.content` (ByteA); `EmailAttachment.storage_location` and configuration/external references require a dependency inventory and resolution evidence. Missing or unexplained external content blocks a complete recovery point. The initial gate is a full, same-major empty-target logical restore, not PITR, incremental backup or zero downtime. A later concurrent checkpoint must demonstrate equivalent consistency before adoption.

**Owner logical contract candidate.** Proposed ID `orgo.recovery-point`, version `0.1-draft` (not registered). Its logical payload is a JSON recovery manifest, not the raw database rows or a flattened assertion list. Required semantics: contract ID/version; unique checkpoint ID; owner `orgo`; stable instance ID; full-instance scope; source revision, UTC consistency point and capture protocol version; exact application/schema/migration and PostgreSQL/tool versions; declared coverage and explicit exclusions; member inventory and required external prerequisites. Each member has a unique safe relative path, role, media type, byte length and SHA-256 of plaintext bytes. Sort member inventory by canonical path; identity-bearing fields remain immutable; order-sensitive domain data stays inside native payload. Preserve opaque SQL custom bytes rather than interpreting them as claims. Use existing JCS logical commitment profile only after schema and independent vectors prove compatibility; no commitment profile or identifier is invented by the common Arketype profile. The manifest commits to the exact recovered payload, not to equivalent results from a different pg_dump run. A new dump is a new checkpoint; repacking/encryption may change physical digests without changing the committed member inventory.

**Materialization candidate.** A separate local v9 State Snapshot contains the recovery manifest Logical Artifact and authorized semantic artifacts with independent coverage. A `native-blob/1` manifest binds each member (including the canonical recovery manifest) to its exact source commitment, with unique segment keys and relative locators. The proposed owner decoder reconstructs the manifest from its designated segment, checks the logical commitment independently, then checks every required member against the inventory and byte size/digest. Reject missing, duplicated, extra unrecognized, wrong-owner, wrong-scope or unsafe-path members; no remote resolution, SQL execution or automatic extraction of unknown archives. Existing Kit/Manager/Diag envelopes are reused only after owner codec vectors prove their support. A native descriptor, Kit exit 0 or V9-Materializer PASS alone is insufficient. A complete private archive must carry all necessary payload bytes; versioned trusted application binaries, database runtime and separately managed decryption keys are explicit prerequisites, not automatically embedded secrets.

**Protection and publication.** Real dumps contain sensitive rows (identity, sessions, HR, email, outbox and configuration). Keep all bytes, manifests and commitments private; never export them to an AI context, public Kristal or Git. Use a restricted staging area, protected storage and an approved authenticated-encryption implementation for transport/archives; no plaintext temporary copy on unprotected storage, no custom cryptography, no key in archive or diagnostic. Key backup/rotation/recovery, ACL, storage and operating-system durability guarantees require owner/operator approval and negative tests before real data. Archive verification must include exact membership, independent reconstruction and durable publication under a per-instance single-writer boundary. Stage, validate, flush and atomically publish an immutable new checkpoint; only then update the latest-verified pointer. Preserve the previous verified checkpoint on failure. Do not delete any checkpoint automatically in the pilot. Manager archives files; it does not restore or activate Orgo.

**Restore and activation.** Verify scope, trust, versions, every byte and dependencies before creating a new isolated empty target. Disable workers, dispatch, inbound services and automatic seed; do not overwrite an existing target. Validate restored rows, relations, schema/migrations, attachments, sequence/identity state and both organizations against independent source evidence before reconciliation. Invalidate restored authentication sessions/challenges and stale leases only through owner-approved post-restore operations; retain historical evidence. Reconcile completed, pending and uncertain integration operations with durable idempotency and provider receipts; never reset all messages to PENDING or replay uncertain effects blindly. Reconcile credentials and external dependencies separately, then require explicit activation approval. Owner diagnostics prove restore; Koali receives only bounded status in a future lot. No Da’at dependency and no alteration of historical v6 integration.

**Pilot policy proposals (not production SLA).** Target checkpoint opportunity every 5 minutes and before controlled stop; target RPO <= 5 minutes measured from the latest verified point, and RTO <= 30 minutes for the bounded synthetic fixture only. Failed/slow checkpoints explicitly degrade the target; no guarantee of zero loss and no forced shutdown when the final checkpoint fails. Do not adopt a global path or retention period before local storage, quota, key recovery and backup fault-domain review. Retain all pilot points, with bounded quota and refusal before exhaustion. See LOCAL_VALIDATION.md for mandatory gates. All actual timings, sizes and policy decisions must be recorded before operational use.
<!-- operations-documentary-07-20261211:end -->


<!-- operations-documentary-09b-20261211:begin -->
## Supplement to 10.2 — owner quiescence and recovery admission (lot 09B, design 0.2)

Lot 09A R4 is dated synthetic evidence (`OWNER_SERVICE_FIXTURE_PASS_PRODUCTION_BLOCKED`, 2026-12-11 local / 2026-12-12 UTC). It exercised real owner classes, not the HTTP server, full worker loop or concurrent writer freeze. See IMPLEMENTATION_STATUS.md for the exact evidence. The lot 07 native recovery contract remains a candidate; no wire schema, migration, endpoint, runtime gate or production permission is adopted by this supplement. Preserve existing Work, Identity, Orchestration and Integration ownership. Local conservation needs no Da'at operation or change.

### Two independent lifecycle gates

Do not use one state flag for both the source and the restored target. The following state names are design vocabulary, not existing database enums or host contract fields.

| Source capture state | Required transition and evidence |
|---|---|
| ACTIVE -> DRAINING | Explicit owner checkpoint authorization; exclusive per-instance capture attempt; stop admission of new business mutations, dispatch and schedules, prevent supervisor restart. Record attempt ID and source generation. |
| DRAINING -> FROZEN | All admitted work drained to a terminal transaction outcome; outstanding external effects accounted for (not presumed delivered); all writer processes/credentials fenced; attachments and other dependencies frozen; independent evidence of no uncontrolled writers. |
| FROZEN -> CAPTURING -> VERIFIED | Native capture, complete dependency inventory, reconstruction, independent conformance and durable protected publication as in lot 07. Record actual consistency instant after freeze, not dump completion. |
| VERIFIED -> ACTIVE or STOPPED | Resume the same authorized source generation, or acknowledge controlled stop only after verified durable publication and final writer shutdown. No restore or replay is implied by a checkpoint. |
| Any uncertain or failed transition | Preserve last verified point, quarantine incomplete staging, emit bounded failure; no success receipt, no automatic stop or activation. Owner may cancel and explicitly resume the unchanged source only after proving exclusive admission and safe drain state. |

| Target recovery state | Required transition and evidence |
|---|---|
| ISOLATED -> RESTORED_UNVERIFIED | New dedicated empty compatible database; owner verifies protected checkpoint, keys, scope, native bytes and dependencies. Source is unchanged. No serving or dispatch. |
| RESTORED_UNVERIFIED -> RECONCILING | Verify exact source/restore equality BEFORE any permitted mutation; persist evidence. Only scoped recovery operator operations permitted. |
| RECONCILING -> READY_TO_ACTIVATE | Reconcile identity/authorization and effects (including after checkpoint), external prerequisites and process/timer state. Unknown effect with no reliable containment blocks admission. All mandatory gates and independent validations must pass. |
| READY_TO_ACTIVATE -> ACTIVE | Separate explicit owner approval bound to target identity, checkpoint, recovery attempt, generation and evidence revision; recheck prerequisites, fence predecessor and consume approval once. No normal server/worker start before authorization. |
| Any failed, interrupted or stale transition | Remain isolated/blocked, with durable evidence and no dispatch. Never infer approval from elapsed time, a health response, restored data, an old receipt or host restart. |

The proposed recovery admission authority must be durable and **outside the rollbackable application database and checkpoint**. Bind source/target identities, instance, generation, attempt, checkpoint, policy/evidence revision, actor, decision and reason. Use compare-and-set transitions and an exclusive instance admission boundary; absent, unavailable, stale or inconsistent authority fails closed for recovery-managed instances. An old restored ACTIVE flag cannot confer authority. Restoring twice cannot reuse approval. Startup, worker dispatch and admission must consult the same authority; old source or stale workers cannot keep writing or dispatching under an invalid generation. A generation alone does not fence an already in-flight external effect: require drain and provider-side fencing/receipt evidence where supported. A true disaster without provable predecessor fencing stays blocked. No trust in PID, port, wall-clock timeout, heartbeat, host status or ordinary business token as an activation credential. Exact control-store implementation, OS durability and authorization mechanism to be qualified before deployment; do not mandate a new service or a shared store with Koali/Kristal.

### Initial PostgreSQL 16 quiescence strategy

Choose an offline full-instance checkpoint for the first implementation; no live concurrent snapshot claim. Close write admission at the owner boundary, stop/suspend ingress (including IMAP and offline sync), scheduling, worker claims, direct maintenance/seed/import jobs and any supervisor that may restart them. Reject/defer new submissions without reporting durable acceptance; callback sender must retain/retry until accepted, or reconcile against an independent receipt. Drain already-admitted transactions, callbacks and external calls before freeze, preserve unresolved operations without inventing terminal receipts. Do not hold a transaction or application advisory lock across the entire external backup. Once all writers are stopped/drained, fence all mutation-capable principals/connections, leaving only restricted recovery/dump access. Inventory database sessions and transactions, external storage writers and registered processes; database checks alone cannot prove the absence of future connections. Validate the deployment role/connection and storage isolation design (including privileged bypasses); if any writer cannot be fenced, refuse capture. Source/target connection identity, exact schema/migration, all payload dependencies and safe staging remain mandatory. Commands.run is a per-command lock, not a global barrier; worker heartbeat/cleanup, authentication, direct services and scripts also mutate. An HTTP middleware or process-local flag alone is insufficient. No force-kill as proof of successful drain. No change to the volatile PGlite profile in this lot.

### Operational reconciliation and explicit activation

The recovery operator starts with no normal API, worker, ingress, seed, local autologin or external delivery. Compare the original restored state before reconciliation, keep historical evidence and record every authorized repair with attempt identity. Revalidate restored role assignments, principals, organization status, Work scopes, service credentials and identity enrollment against authoritative current security decisions; a checkpoint can predate revocations, password changes or account suspension. All restored sessions, API tokens, challenges and OIDC attempts are unusable before activation: use owner-authorized forced termination, token expiration, challenge/attempt consumption or a qualified equivalent; preserve audit history. Existing LoginTerminationReason `forced`, token `expires_at`, and challenge/attempt `consumed_at` are possible primitives, not a new bulk command. Re-provision credentials independently; old password hashes and SSO enrollments must not resurrect revoked access. Disable autologin in recovery. Browser offline queues are external inputs, not recovered authority. Require new authentication and review stale queued mutations (lost post-checkpoint idempotency records are possible).

For Outbox/Integration/Notification use the refinement in COMPLETION_DECISIONS.md. A checkpoint can predate both the effect and its local record; even PENDING with zero attempts may have been dispatched after the checkpoint. Compare against independent post-checkpoint receipts, attempt history or provider authoritative queries, not only restored rows. A durable dispatch/receipt journal outside the rollback domain, or an equivalent verified external history, is a prerequisite for a bounded proof; do not assume it exists. For providers without sufficient proof, contain uncertain operations and keep related process steps blocked; if containment is not proven, no activation. SMTP Message-ID, gateway keys, lock tokens and transport acceptance do not prove exactly-once. Preserve original IDs, keys, revisions, completed results and absolute deadlines; do not recreate processes or reset all outbox messages. Reconcile pending callbacks via owner receipt admission; final receipt predicates and human approval remain required. Record outcomes and reasons separately from the immutable recovery point. No blind retry, forced success, inferred compensation or replay of unseen post-checkpoint commands.

Activation is a separate permission from restoring/inspecting. At first pilot require all uncertain effects resolved or durably quarantined with no dispatch path and no dependency able to advance incorrectly; unresolved lost post-checkpoint authority or failed fencing blocks whole-instance activation. Preserve owner tenant checks on any eventual re-admitted work. Health liveness and DB SELECT 1 are not activation evidence; existing host readiness cannot imply write/dispatch admission. Later Koali integration consumes bounded owner lifecycle receipts only, without direct DB access or forced activation. Real-data use remains blocked on the protection, keys, durable storage/publication, complete writer inventory, provider and authorization proofs and negative tests in LOCAL_VALIDATION.md. The proposed five-minute RPO opportunity and 30-minute fixture RTO remain targets, not guarantees.
<!-- operations-documentary-09b-20261211:end -->


<!-- operations-documentary-09j-20261212:begin -->
## Supplement to 10.2 — experimental convergence and owner implementation boundary (lot 09J, design 0.3)

This supplement refines, and does not waive, lots 07 and 09B. The dated evidence in IMPLEMENTATION_STATUS.md is from isolated fixtures, not a release or a production admission. The owner PostgreSQL 16 pilot remains offline for capture; Prisma 5.14 and existing domain services/transactions remain the implementation baseline. PRF-25 is descriptive; the native v9 recovery contract remains a candidate. Existing v6 integration, PGlite local development, Konnaxion owner boundaries and historical contracts are unchanged. No new external bridge dependency.

### Adopted design constraints for the next implementation lot (not runtime claims)

| ID | Constraint |
|---|---|
| D09J-01 | Preserve owner service semantics, RBAC, tenant scope, idempotency, receipts and Prisma transaction boundaries. No replacement by a generic SQL proxy or rewrite into the fixture rename command. |
| D09J-02 | Require an exhaustive deployment inventory of writers and dependencies, not merely interception of Commands.run. Separate non-owner runtime identities (API, worker), migration/setup, recovery operator, read-only dump, and trusted infrastructure administration. Current shared Compose credential is not an acceptable pilot fencing boundary. Exact roles/grants and identity transport require qualification. |
| D09J-03 | Close admissions at actual process entrypoints and direct service paths; account for accepted work and dispatch, disable restart/seed/autologin, drain transactions, then fence all runtime credentials and existing sessions and freeze dependencies. Emergency revocation is containment, not proof of a clean drain. Unknown writer or unresolved prepared transaction blocks capture. |
| D09J-04 | Control authority lives outside the restored database/archive. Bind generation, checkpoint, attempt, target, evidence revision and one-use approval to an independent freshness witness. Pending intent, unavailable/corrupt/stale authority or uncertain cross-store transition is BLOCKED. Never bootstrap from restored ACTIVE. Two SQLite files under one rollback domain are not an independent witness. |
| D09J-05 | Ordered activation: verified protected bytes and equality before reconciliation; identity and effect reconciliation; predecessor fence and fresh approval; commit anchored decision before granting target SQL/process admission; recheck both domains. A committed decision without SQL admission is not a running service. SQL admission without trustworthy authority requires containment and independent verification. No automatic regrant after containment or ambiguous commit. |
| D09J-06 | Require effective generation fencing and monitored loss-of-authority containment. Lease/heartbeat, trigger checks and role timeouts are defenses, not guarantees of atomic commit or drainage. Do not generalize 09H deferred triggers across schema. For the pilot, disable 2PC if owner dependency review confirms no need; verify setting and zero prepared transactions. Otherwise block until explicit resolution protocol is qualified. |
| D09J-07 | Keep SQL and provider dispatch boundaries distinct. Loss of response can leave a committed transaction or delivered effect; classify UNKNOWN, resolve with owner evidence, never infer rollback or retry blindly. Preserve original stable keys and authority checks. |
| D09J-08 | Restore/publication durability, key custody, ACL, quota, witness independent protection, operator recovery and OS/multi-host failure policy remain blocking design/qualification decisions. No assumption of protection from same-domain snapshots or a compromised administrator. |

### Implementation sequence (candidate, not installed)

1. Complete R09B-01 on the actual deployment, including all credentials, network/socket paths, host/supervisor and external file/effect writers. Establish role separation, explicit startup admission and independently testable refusal before any live capture. Keep existing Prisma services inside trusted owner execution boundary; no new SQL from untrusted callers. A separate typed RPC/executor is an optional candidate only if existing service deployment cannot enforce that boundary. Qualify Prisma pooling, transactions, raw queries, migrations and connection lifecycle on PostgreSQL 16 before deciding.
2. Implement and qualify owner-wide drain + source fencing and separate recovery-only scope with real API and worker, two tenants and concurrent/in-flight work. Admission at HTTP alone is insufficient. Keep runtime roles without ownership, role escalation, DDL, trigger modification or unrestricted maintenance privileges. Verify fresh and existing sessions, restart and direct invocation. No forced termination counted as drain.
3. Establish physically/administratively independent freshness anchor and explicit operator resolution of pending intent; model partial SQL grant/acknowledgement as uncertainty, contain first, inspect independent evidence before recovery. No auto-reinitialize or auto-replay. Define trust domain, failure model, privilege/clock assumptions and measurable detection bounds before selecting implementation.
4. Qualify credential invalidation and provider reconciliation, protected publication/retention/key recovery and only then production activation. Existing owner R09B gates remain individually mandatory. Neither a native Kristal PASS nor an anchored state alone grants admission.

No new API, enum, table, host contract, role name, service infrastructure or production permission is introduced by this design. The peer identity and timeouts of 09I and 09G lease durations are fixture-specific, not a deployed contract. A successful command may have committed before a loss of authority or response; no absolute deadline or cross-store atomicity is asserted.
<!-- operations-documentary-09j-20261212:end -->


<!-- operations-documentary-10b1-20261212:begin -->
## Lot 10B-1 — protected PostgreSQL startup contract (design 0.4, adoption before implementation)

D09B and D09J remain normative. Lot 10A proves distinct API and worker identities with actual Prisma 5.14 services on a disposable PostgreSQL 16 fixture; it does not qualify startup or runtime deployment. No production profile is enabled by this document.

- D10B-01 — Explicit deployment boundary. Introduce a separately selected protected native PostgreSQL profile; do not repurpose the historical local/PGlite development profile or infer protected operation from NODE_ENV, URL, health, env flag, or a restored database. The deployment supervisor and credential boundary select and enforce the profile. A protected identity must not be usable by an unprotected entrypoint. Missing/unknown configuration in protected deployment is refusal, never legacy fallback. No change to the existing local launcher or route contracts in this lot.
- D10B-02 — Admission precedes initialization. API entry `main.ts` and common `createApp()` must be covered before NestFactory.create/app.init and Prisma connection; worker entry `worker.ts` before createApplicationContext and first heartbeat/tick; direct runtime construction in protected deployment must not bypass these checks. An authority response alone is not a SQL grant. No bind/ready event, heartbeat, claim, cleanup, provider call or autologin before admission. Verify admitted instance, generation, epoch, role, purpose, exact database identity, current anchored decision and predecessor fence. Check actual session_user/current_user, database and cluster identity against the independently provisioned binding before normal runtime startup, with only a bounded read-only probe after logical admission. No credential or token in logs.
- D10B-03 — Authority interface, not a new trust root. Protected runtime queries owner control over a bounded authenticated channel with OS/credential isolation, using current purpose and process identity; it receives a scoped, fresh decision, not a reusable approval or a local JSON Boolean. Bind decision to instance/generation/epoch/role/DB identity and request nonce; reject absent, unknown, stale, forged, wrong-purpose and replayed response. Positive admission requires anchored ACTIVE plus independent SQL fence/grant evidence and successful identity probe; ACTIVE alone insufficient. Do not consume restore approval in the API or worker startup. Restart may request new admission for same still-valid generation, never reactivate, regrant, initialize authority, or repair pending intent. Concrete witness/channel/credential deployment remains open; test fixture transport is explicitly non-production.
- D10B-04 — Distinct roles and maintenance. API and worker use only their respective non-owner identities; migration/seed, capture and restore use dedicated maintenance grants and identities, not application credentials. 10A broad DML grants are a compatibility baseline, not least privilege. No automatic migrate/seed in protected runtime or restored target; maintenance requires explicit purpose, scope, mutually exclusive operator decision and compatible state. Migration/seed must finish and close before normal admission. Restore creates isolated target without inherited ACL; authority reconstructs permissions only after reconciliation. Keep original migrations and Prisma contracts; test actual prisma migrate deploy separately from raw SQL fixture. A protected deployment must prevent bypass through direct CLI, scripts, supervisor or exposed credentials; wrapper-only checks insufficient.
- D10B-05 — Runtime admission and health. Gate all operational HTTP paths before auth/body processing/ingress (including nominal read and public routes that can write); only explicit liveness endpoint may remain independent of admission. Readiness requires live admission plus DB identity/connectivity, not SELECT 1 alone. Reject unavailable admission with 503 and no durable acceptance/false ACK; preserve existing normal route/envelope contracts. Worker checks before each unit of work, including heartbeat, process tick, cleanup, escalation, claim and dispatch; close new admission on loss. Distinguish startup from continuous authority checks and account for in-flight work. Check immediately before provider I/O is not atomic with remote effect. Gate loss alone does not fence existing SQL sessions; independent containment remains mandatory.
- D10B-06 — Shutdown and restart. On loss or DRAINING, close admission first, stop new units, track terminal/UNKNOWN outcomes and request independent fencing; no successful freeze solely from exit, timeout or kill. Guard against start/revoke races by rechecking before readiness and work; ensure emergency revoke of LOGIN and existing sessions with independent proof. Do not regrant on automatic restart. Source fenced before target grant; pending intent, unknown SQL grant or failed reconciliation blocks. No claim of instantaneous cutoff or all-commit protection.

Implementation sequencing: 10B-1 adopts the contract only; 10B-2 adds protected startup checks in isolated owner source staging and runs true API/worker entrypoints with disposable PostgreSQL and fake/no providers, then proposes owner code only after results. Subsequent deployment work must implement protected role/credential provisioning, real witness and fencing, complete drain and reconciliation. No infrastructure vendor, transport or new schema is selected here. All nine R09B gates remain NOT_RUN at complete owner/deployment scope.
<!-- operations-documentary-10b1-20261212:end -->


<!-- operations-documentary-10b3-20261214:begin -->
## Lot 10B-3 — fixture startup hooks adoption boundary

D10B-01..06 and D09B/D09J remain normative. The exact nine 10B-2 R11 candidate files may be adopted after pinned baseline/candidate legacy regression and explicit approval. This is an implementation of an experimental `fixture-10b2` path, NOT the protected PostgreSQL deployment. The historical path has no `ORGO_ADMISSION_*` variables; partial or unknown profile configuration is rejected. Never set these variables in the existing launcher or production Compose. A signature from the loopback fixture responder proves neither a real witness nor independent fencing. No authority auto-initialization, grant or provider access is authorized. Preserve Prisma 5.14, migrations, existing routes and deployment profiles. No general COMMIT barrier, no credential confinement or graceful drain claim. Production remains BLOCKED.
<!-- operations-documentary-10b3-20261214:end -->


<!-- operations-documentary-10c1-20261214:begin -->
## Lot 10C-1 — PostgreSQL deployment identity contract (design 0.5)

This supplement follows D09J, D10B and the adopted 10B-3 R3 fixture hooks. It defines a separate, opt-in protected PostgreSQL deployment candidate; it does not enable a protected profile, change the existing Compose or migrate any real database. Keep Prisma 5.14, owner service boundaries, migrations, HTTP contracts and the historical PGlite/local and Compose paths unchanged. `fixture-10b2` is test-only (NODE_ENV=test, loopback, fixture database/role/identity and signed simulator); it is not a production profile and cannot be reused as a Compose production admission mechanism. Until the real authority and transport are qualified, protected application startup is blocked; never unset the profile or use legacy fallback to make the new configuration run.

### Identity and privilege boundaries (D10C-01..08)

| Principal (logical name, not a fixed cluster role) | Allowed scope | Forbidden or separately controlled |
|---|---|---|
| Cluster provisioner / recovery administrator | Initialize new isolated cluster, provision role/DB identities and trusted policy | Not supplied to API, worker, backup, seed or migration. Offline/break-glass, separately audited. Superuser is outside ordinary fencing guarantee. |
| Migration | Dedicated maintenance window; owns or creates owner schema objects, runs actual `prisma migrate deploy` and ACL reconciliation | No normal API/worker/seed; no cluster-wide superuser/CREATEROLE/CREATEDB/replication. Not admitted while source frozen. Owner powers explicitly accounted for. |
| API / Worker (distinct per instance and generation) | Explicit CONNECT, schema USAGE, reviewed business DML and sequence USAGE required for Prisma. Initial broad DML on reviewed business tables as 10A compatibility baseline, not least privilege | No schema/table/DB ownership, DDL, TRUNCATE, grant options, elevated role membership, SET ROLE escape, schema CREATE, 2PC, migration-history mutation, privileged file/program access. Credentials not interchangeable; API and worker separation is not tenant-level DB authorization. |
| Seed / maintenance data operator | Separate short-lived identity and explicit approved fresh initialization or narrowly defined maintenance task | No automatic seed during normal startup or recovery; no reuse of API/worker/migration secret; revoke and terminate afterward. |
| Conservation | Explicit CONNECT, schema USAGE, SELECT of required tables and sequences; exact native backup | No DML, nextval/setval, DDL, owner inheritance, activation or restore. Reads sensitive data; restrict and audit accordingly. |
| Restoration | Fresh isolated target only; object reconstruction and validation | No source access; no normal applications or seed; no source ACL/owner import; revoke temporary credentials before activation. Reassign/verify target object ownership under explicit owner policy before enablement. |
| Control requester / trusted fencing executor | Request restricted status and close-only fencing for an exact authorized instance, generation, role and DB | Requester receives no direct CREATEROLE, ADMIN OPTION, pg_signal_backend, ownership or business DML. Executor is a distinct trusted boundary; its privileged capabilities, authentication, allowlist, replay/race protection and audit must be qualified. No arbitrary SQL or automatic LOGIN/regrant. |

D10C-01: protected deployment must use an explicit distinct project/configuration and newly provisioned volume/cluster; no implicit Compose merge/override inheriting shared secrets, no reuse of `orgo_data` or in-place retrofit. New profile selects fail-closed admission at entrypoint. Distinguish initial provisioning, explicit maintenance, isolated restore, normal operation and stopped/frozen. Existing Compose remains unchanged until a separate owner-reviewed migration plan exists. Never run compose down -v, global prune, auto seed or automatic conversion on existing data.

D10C-02: distinct credentials by purpose, instance and generation; no shared bootstrap admin URL. Use approved secret injection per service (do not assume Compose secrets are encrypted or host administrators cannot read them); no secrets in repo, logs, diagnostic archives, image layers, labels, command echo or exported Compose config. URL construction and percent-encoding, TLS/socket/network binding and rotation tested; verify actual session_user/current_user, database and cluster identity before admitting. API/worker receive only their own credential. Restore and migration credentials absent from normal processes. New generation cannot reconnect to predecessor. Credential/OS isolation remains a deployment gate, not an env-var convention.

D10C-03: catalog-based ACL manifest is owner policy, distinct from schema and native dump. Review `public`, `insights`, tables, views, sequences, routines, types, ownership and memberships, including PUBLIC CONNECT/TEMP, schema CREATE, routine EXECUTE, current and default ACL for actual object creator. Explicitly exclude `_prisma_migrations` from runtime/seed DML. Compare effective privileges (including indirect grants and role attributes), not just declared grants. Reconcile after migration and before opening admission; new objects default closed until reviewed, not blanket future DML. Preserve required functions/triggers/enum usage and sequence behavior. No claim that broad role separation enforces per-tenant authorization. Disable prepared transactions at server configuration and verify actual setting and zero outstanding prepared transactions. No blanket predefined privileged roles for apps, backup or control.

D10C-04: migration is an explicitly authorized one-shot maintenance operation, not an unconditional normal-start dependency; fence normal writers first, validate migration history (`prisma migrate deploy` twice, exact checksums and idempotence), verify catalog ACL and owner policy before admission. Seed is a distinct one-shot with explicit purpose, disabled after use. No schema edits or migration-history fabrication. Existing SQL migrations remain unchanged. A failed or interrupted migration/ACL reconciliation leaves admission closed. No rollback via destructive reset.

D10C-05: normal API/worker role lifecycle: provision non-login, assign explicit grants while closed, then enable only after durable authorized admission and cross-check. For capture/stop: close application admission and account for in-flight work, prevent supervisor restart, revoke future connections (NOLOGIN and appropriate CONNECT policy), terminate remaining sessions only as emergency containment or after verified drain, then verify effective role/ACL, prepared transactions and absence of uncontrolled writers. NOLOGIN is cluster-wide, not per database; use unique role identities and restrict scope. No claim of atomicity with witness or of clean drain from termination; unknown work blocks clean freeze. Role rotation/activation never reuses old credentials or reopens from a cached ACTIVE flag.

D10C-06: a control login must not directly receive general role management or session termination powers. Candidate for next qualification: dedicated narrowly scoped privileged executor, either audited administrative broker or carefully reviewed SECURITY DEFINER interface with fixed catalog-qualified operations, protected owner/schema, no PUBLIC EXECUTE, no user-controlled SQL/search_path, explicit scope and fail-closed semantics. Select implementation only after adversarial tests; do not claim CREATEROLE+ADMIN OPTION is minimal or pg_signal_backend is DB-scoped. Privileged executor compromise remains outside ordinary role-fence guarantee. Separate closure from opening/approval consumption; independent durable authority remains required. Record uncertain SQL results and verify postconditions; no blind replay or broad kill. No new external service mandated here.

D10C-07: conservation uses the owner native backup contract, with source read-only principal and freeze evidence. Protected restore candidate requires `--no-owner --no-acl --single-transaction --exit-on-error`, independent verification of fresh empty compatible target and checkpoint/dependencies, no overwrite and no source grants restored. `--no-acl` alone is not isolation: defaults, role ownership, memberships, target ACL and migration history must be reviewed before reconciliation and activation. Control metadata/authority is outside dump. Equality before reconciliation remains mandatory. Historical `backup.sh`/`restore.sh` unchanged; separate protected entrypoint and policy to qualify. Protect plaintext staging, keys and durable publication under lot 07/09B; no live backup or restore authorized by this supplement.

D10C-08: define standalone candidate configuration with explicit secret/role inventory, separate bootstrap/migrate/seed/backup/restore/control invocations, no auto-start of protected applications until real admission contract is implemented, no published DB port by default; test only fresh randomly named disposable project/volumes, no host data mounts or real provider activity. Native fixture may use random loopback port for host Prisma, not production network design. Reconcile all R09B/R10B gates, keep historical deployment/local PGlite unchanged, no production permission from configuration tests. No change to other integration boundaries.

PostgreSQL 16 reference: role attributes and ALTER ROLE (role management scope), privileges/default privileges and schemas (effective/default ACL), predefined roles (signaling scope), pg_restore (owner/ACL options). See companion DECISIONS_10C1.md for links. All implementation choices beyond these requirements are candidates; real witness, transport, secret backend, network policy, exact minimal ACLs and restricted executor implementation remain open.
<!-- operations-documentary-10c1-20261214:end -->


<!-- operations-documentary-10c4b1-20261215:begin -->
## Lot 10C-4B1 — protected launch contract (design 0.6, 2026-12-15)

The 10C-4A R3 Compose fixture is qualified for a disposable database/role/Prisma service/fence/conservation/closed restoration sequence. Actual API/Worker process entrypoints in that protected configuration remain unqualified. Retain D10J, D10B and D10C; this supplement refines their launch boundary without activating a production profile.

| Decision | Adopted design constraint |
|---|---|
| D10C4B-01 | Explicit dedicated protected API/worker launch paths with fixed purpose. Missing, wrong or legacy selector, missing config or authority must refuse before imports/initialization capable of effects; no implicit fallback. The historical default and adopted fixture-10b2 remain separate. Reserve protected-postgres as production-blocked; protected-postgres-fixture is a separate prospective test-only mode with dedicated launch and authority, NODE_ENV=test and isolated fixture. Production never accepts the fixture key/endpoint. |
| D10C4B-02 | Bind each launch to exact instance, positive generation, policy epoch, distinct purpose, unique launch ID (not PID), SQL role name/OID, database name/OID, cluster identifier, generation marker and approved ACL policy digest. Distinct roles/secrets per instance/generation, no reuse for successor. |
| D10C4B-03 | Candidate orgo.protected-admission/v1 challenge/response: explicit version/audience, same launch and full binding, nonce, key identity, issue/expiry, decision ID, state and signed proof assertions; maintenance adds unique operation ID. Authenticated transport and requester, strict encoding/type/size, key/nonce/time/replay/refusal checks, no cached ACTIVE. Key/trust and durable witness outside restoration domain. Signed booleans cannot substitute for actual anchored predecessor fence, consumed approval, no pending INTENT, SQL/ACL and no quarantine. No grant by application. |
| D10C4B-04 | Standalone protected deployment, no historic Compose inheritance/volume/DB port by default, credentials injected only into the intended launch, no common bootstrap secret, no inherited alternate database URL. Candidate file secrets read in process, generated percent-encoded Prisma DSN, no secrets in arguments, image, labels, logs, exported config or unrelated child. No automatic migration/seed via depends_on; Compose profiles are not authorization. Secret storage/OS/process isolation/TLS or protected channel remain gates. |
| D10C4B-05 | First logical admission, read-only SQL identity/privilege/2PC check, fresh admission, initialization, fresh admission before HTTP listen or first worker unit; continuous checks. Verify actual session_user and current_user, OIDs, DB/cluster/marker, role attributes/ownership/memberships, approved effective ACL and 2PC off. No broad catalog/role/control privileges; select and test minimal cluster-ID metadata capability. If SECURITY DEFINER is needed, fixed trusted search_path, no caller SQL, protected NOLOGIN owner, no PUBLIC execute, scoped return and real session identity. |
| D10C4B-06 | Maintenance has unique purpose/operation ID and durable one-shot approval in dedicated maintenance state; normal writers closed/fenced. Run actual Prisma migrate deploy and validate history/catalog/ACL; seed only explicitly approved initialization/maintenance, not normal boot/restore. Revoke temporary identity afterward; unknown outcome blocks admission until reconciled. |
| D10C4B-07 | Local CLOSED -> VALIDATING -> ADMITTED -> CLOSED_LATCHED. Failure/loss/quarantine stops new work and readiness; no reopen in that process. Fresh launch challenge and real durable state at restart, no cached grant. Independent fencing and verified postconditions; in-flight/UNKNOWN handled separately. Emergency termination is not a successful drain or checkpoint. |
| D10C4B-08 | Qualify in isolated copies first, then separate reviewed adoption/non-regression; real protected production remains disabled until independent witness, secret isolation, authenticated transport, full writer/maintenance/provider inventory, actual drain, reconciliation, protected keys/publication and all full gates. Preserve Prisma, migrations, Work ownership and historical deployment/local PGlite. |

A protected launcher must enforce its mode independently of an environment flag; the existing legacy callable cannot itself prove that an adversary with a valid direct credential lacks SQL access. Isolation of that credential and independent fencing are required. Proofs of fixture process closure are not all-COMMIT or full-deployment guarantees. The naming/wire details above are a candidate contract, not installed configuration. Exact transport, secret backend and enabling mechanism must be reviewed and qualified before production.
<!-- operations-documentary-10c4b1-20261215:end -->


## Lot 10C-4B3 — convergence des entrées protégées (2026-12-16)

Le profil historique reste le défaut. Les points d’entrée protégés API, Worker, migration et seed sont des candidats de fixture; leur présence dans le code ne constitue pas une mise en service. Aucun Compose, secret, schéma ou migration n’est déployé.


<!-- operations-10d2-20261216:begin -->
## Lot 10D-2 — Drainage coopératif et fencing

Qualification native du lot 10D, 16 décembre 2026 : 154/154 contrôles PASS (29 principaux, 52 drainage, 43 urgence, 30 non-régression candidate), 539 références préservées, verdict `DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED`. Le rapport exact est conservé dans le pack 10D-2. L'adoption de ces huit sources ne met pas en service un profil protégé réel; elle est conditionnée par le batch d'installation, la non-régression locale et l'approbation opérateur. Les gates R09B, R10B, R10C, R10C4B et R10D restent ouvertes dans leur périmètre propriétaire complet.

### Contrat de drainage candidat D10D

Adopter seulement les huit sources exactes qualifiées en 10D. Dans le profil protégé de fixture, un lancement déjà admis peut accepter DRAINING signé, frais et lié au lancement/génération. Fermer l'entrée HTTP et les nouvelles unités Worker; attendre les travaux déjà admis, puis fermer Nest/Prisma et produire une attestation locale uniquement sans incertitude. Un nouveau lancement, migration ou seed n'accepte pas DRAINING. Une autorité perdue ou incohérente produit UNCERTAIN, pas LOCAL_DRAINED. Aucun retour automatique vers OPEN; le budget monotone expérimental de 25 s n'est pas une garantie absolue de clôture SQL. Le fencer indépendant 10C3 conserve son rôle close/finish. La capture de fixture exige les deux attestations locales, sorties propres, audit du fencing, zéro session, zéro transaction préparée, zéro Outbox PROCESSING, zéro intégration RUNNING et historique Prisma inchangé; un PENDING non claimé peut rester. Aucun changement de Compose, schéma, migrations, permissions ou secrets; profil historique par défaut préservé. Le témoin durable, le fencing autonome, l'exhaustivité des écrivains, la réconciliation des effets et la publication Kristal restent bloquants.
<!-- operations-10d2-20261216:end -->
