# Orgo — ESCO references for roles and tasks

**Contract:** `orgo.esco-work-references/1` (proposed owner implementation, 2026-12-07). This is a small annotation convention, not a new taxonomy, a Kristal format, a qualification of ESCO concepts or a certification service.

## Ownership

Orgo owns the role and canonical Task; ESCO owns occupation/skill/knowledge identifiers; Konnaxion EkoH owns catalogue resolution and admissibility to expertise; Kristal owns experience assertions, source references and valuations. Future CertifiKation (KonnectED) owns assessment methods and results. A Role is an organizational/RBAC object, not an ESCO occupation. Occupational references are optional and only appropriate for roles actually representing professional functions. System roles cannot be annotated through the new update route. BPMN/CMMN/DMN and ICS/NIMS alignment, canonical labels, status, assignments and routing remain unchanged. No direct effect on permissions, escalation or expertise.

## Annotation

```json
{
  "esco_release": "1.2.1",
  "occupation_refs": ["http://data.europa.eu/esco/occupation/4910419f-b4af-4f59-b544-9dbebc8a74f0"],
  "skill_refs": ["http://data.europa.eu/esco/skill/8efb6150-2c43-4109-b3cd-41c3451698ea"],
  "knowledge_refs": ["http://data.europa.eu/esco/skill/97902800-f9e0-4a73-8826-6cc42f874a18"],
  "resolution_status": "unverified"
}
```

The real identifiers above respectively refer to electrician, maintain mechanical equipment, and green logistics (knowledge); checked in official ESCO 1.2.1 TTL. Their combination is illustrative, **not** an official mapping of an electrician to those skills or an asserted person's ability. The same reference block can classify a task regardless of its title or a role's current annotation. Only 1.2.1 is supported in this first contract. All three arrays required; max 64 unique UUID-style official URI strings each; no duplicate skill/knowledge URI across the two arrays. Exact source HTTP URI, not HTTPS rewrite, label or external URL. Skill and knowledge have the same URI family: the annotation alone cannot verify actual type, presence, status or relation. `resolution_status` may be omitted in input and defaults to `unverified`; no other value accepted. Konnaxion can independently resolve source release, kind and `esco:skillType`; no synchronous network call or automatic trust of incoming claims. Empty arrays mean no classification asserted; null clears the annotation. Future release or resolved status requires explicit owner contract evolution.

## Task path

`POST /api/v3/tasks` accepts the block in `metadata.semantic_refs`. `PATCH /api/v3/tasks/:id` accepts `{ "revision": n, "metadata": { "semantic_refs": ... } }`, or null in `semantic_refs` to clear it. Work validates the field on create and patch (including internal workflow actions); patch merges unrelated metadata and increments the normal Task revision. Existing tasks need no migration; absent annotation remains absent. Invalid historical metadata is not requalified by unrelated edits and must not be interpreted as this contract without validation. New annotated creations and updates emit normalized annotation and resulting revision in existing TaskEvent/WorkEvent payloads; actor, tenant, event time and correlation use existing event machinery. Terminal Task edit rules and scoped `work:read`/`work:write` apply unchanged. Idempotency uses the native Commands layer; replays return original response, not current state. A matching Idempotency-Key with different input conflicts.

## Role path

Forward migration `20261207000000_role_esco_annotations` adds `roles.semantic_refs` (nullable JSONB) and `roles.semantic_revision` (integer default 0). No baseline rewrite; existing roles are unclassified, permissions unchanged. `POST /api/v3/roles` optionally accepts `semantic_refs` with occupation references only; skill and knowledge arrays must be empty. `GET /api/v3/roles` exposes the annotations with existing `identity:manage` authorization. `PATCH /api/v3/roles/:id/semantic-refs` accepts `{ "semantic_revision": n, "semantic_refs": ... }` or null to clear. Uses `identity:manage`, tenant from authenticated context, non-system role, expected semantic revision, native command idempotency, and transactional `RoleSemanticRefsChanged` event with previous/new block and resulting revision. Role creation event includes the initial block if provided. Semantic revision is for annotations only, not a general revision of every role field. No global role changes or new permission model.

## Source handoff to Kristal EkoH

Reuse existing protected reads, not a new export engine. `GET /api/v3/tasks/:id` returns `organization_id`, `task_id`, `revision`, title, description, label, status, owner references, metadata, comments and bounded timeline. The source reference is the tuple (owner Orgo, authenticated organization, task_id, exact revision), optionally an event ID from the authorized timeline and attachment ID via `GET /api/v3/work/task/:id/attachments`. `GET /api/v3/roles` exposes role identity and semantic revision to authorized admins. Department/unit is only included when known through existing scope/organization context; do not fabricate it. An optional host World routing key is not tenant identity or proof of access. The current reads are **not** an immutable historical snapshot service: preserve cited revision/event references and resolve exact revisions only if available. No bulk export, automatic sync, claim of current Kristal native admission, or implicit cross-World authorization. Consumers must reapply disclosure policy before exporting selected source references, not copy the whole task detail/timeline into a shared Kristal. Task assignment, completion, actor of an event and participation are different facts; no individual contribution or mastery inferred. Evidence access is not evidence validation. Orgo does not emit scores or certificates.

## Qualification status

Implementation prepared against `SmartDump_20261206_195125.zip` Orgo snapshot generated 2026-12-06 19:51:31. Git HEAD on operator machine not yet checked. Added three focused unit tests and two integration scenarios, plus scoped role negative checks in the existing integration test. Architecture checker and TS syntax transpilation executed in preparation; full typecheck, Prisma generation, migration, unit/integration runtime, build and real World tests are pending. npm registry DNS unavailable and dependencies absent in preparation. Follow owner-local validation; PGlite is disposable but not native PostgreSQL/World proof. No production migration or commit/push. See implementation status ledger.
