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
