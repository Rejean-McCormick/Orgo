# Orgo — completion implementation decisions (2026-09-09)

This document records concrete refinements to the target architecture. It accompanies executable source; it is not a replacement target or a claim of completed local acceptance.

## Durable orchestration

`WorkflowService` still evaluates a frozen workflow version and commits its internal actions and external intents in a transaction. `ACTIONS_COMMITTED` does not mean external validation succeeded. The new `START_PROCESS` action creates a `DurableProcess` in that same transaction. The process also has its own authenticated HTTP creation endpoint.

A process freezes a plan and its hash, subject and tenant. Its worker executes ordered integration, human-approval and timer steps. The durable states are `RUNNING`, `WAITING_EXTERNAL`, `WAITING_HUMAN`, `WAITING_TIMER`, `BLOCKED`, `COMPLETED`, `CANCELLED`. Steps record results; transitions increment an optimistic revision. Polling rotation touches `updated_at` without continually invalidating a human's revision. Process locks serialize decisions and advancement.

Each integration step can declare `expect`, a map of paths within the final receipt's `data` to primitive expected values. A validation requirement must explicitly state its predicate, for example `{"expect":{"validated":true}}`. A transport success alone is not an approval. Predicate mismatch blocks the process. The supplied validate/publish example requires both a positive validation receipt and human approval.

The integration bridge can return `accepted` or `succeeded`. `accepted` leaves the operation running until an authenticated final callback. Callbacks require both `integrations:callback` and the provider permission, such as `kristal:callback`. Use a dedicated tenant token with these permissions, not an administrator session. Conflicting terminal receipts are rejected. `REQUEST_INTEGRATION` remains available independently of processes.

External timeouts block. Retrying an outbox failure preserves the original operation identity. A callback that explicitly reports a final failure requires a deliberate new process if the operator wishes to make a new external request. Pending operations are never automatically duplicated. Cancelling a process stops its orchestration; it cannot undo or retract an already-dispatched external request. A compensation is a separate reversed plan assembled only from successful steps that explicitly declare compensation requests. A still-pending external request must settle before compensation. Compensation requests must be supported by the configured provider adapter; none are fabricated.

The initiating user's or API token's current permissions are reloaded when the worker advances. A revoked principal blocks the process. An authorized operator with `workflows:manage` may adopt a blocked process, with a reason and revision; adoption does not implicitly approve or retry a step.

## Work scope and evidence

Global roles keep their existing meaning. Existing scoped `UserRoleAssignment` rows now contribute explicit `workGrants` for team, location, unit or custom references. Only explicit `work:*` permissions are activated from scoped roles; a scoped wildcard never grants administration rights. Scope assignment APIs require the role to contain `work:read`. Role grants and scopes are included in idempotency fingerprints.

Tasks and Cases have dedicated `access_scope_type` and `access_scope_reference` columns. They are not authorization fields hidden inside arbitrary metadata. Both must be present or both absent. Read filters, restricted visibility and parent visibility are enforced together. Each mutation checks its permission against the actual subject scope. Task and parent Case scopes must match. Scope references are administrator-defined identifiers, not a claim that a separate organizational hierarchy engine has been implemented.

Evidence uses a Work-owned table with bounded database content (1 MiB per file), a SHA-256 digest, filename, media type and audit event. Downloads require current subject access and are forced to file download by the UI. Deletion is a tombstone. Explicit retention can purge tombstoned bytes while retaining the digest and immutable audit trail. Large-file object storage and antivirus services are extension points, not bundled services.

Typed Work relations are references. `blocks` is visible relationship data; it does not silently introduce a new Task lifecycle rule. Task reparenting preserves restricted visibility when leaving a restricted Case. Archived Cases and terminal Tasks reject applicable edits. Title/description edits, case edits, paged timelines and attachment UI are connected.

## Identity and account lifecycle

Local login uses scrypt and hashed opaque sessions. Password creation/reset never caches plaintext secrets in command responses. Account-creation idempotency fingerprints the identity fields, not the password; replaying account creation does not change its original credentials. Password changes have a separate authenticated endpoint and terminate existing sessions.

API-token secrets are returned only in the initial successful response and are not stored in the idempotency response. If that response is lost, the caller can see the token metadata, revoke it, and issue another token. Invitations and recovery links are single-use, hashed at rest in the challenge table and expire after one hour. The delivery queue necessarily holds the link while it is being delivered; retention and access to notification storage must reflect that. The browser receives the challenge in a URL fragment, removes it from browser history, and submits it over the API.

OIDC is optional: one configured HTTPS issuer, authorization code flow, S256 PKCE, browser-bound HttpOnly state cookie, nonce, RS256 signatures using discovered JWKS, issuer/audience/authorized-party/time checks, and explicit tenant + issuer + subject enrollment. No email-based auto-linking occurs. Unknown subjects are rejected. Supported deployments use the web's same-origin API proxy and HTTPS. Provider logout, SAML, SCIM and automatic enrollment are not implied.

References for the implemented protocol subset:
- https://openid.net/specs/openid-connect-core-1_0.html#IDTokenValidation
- https://www.rfc-editor.org/rfc/rfc7636.html

Login, recovery and SSO limits use PostgreSQL buckets shared across API instances. Expired buckets and OIDC attempts are cleaned by the worker.

## Domains, communication and read side

Maintenance exposes assets, task creation and non-overlapping asset reservations with explicit calendar transitions. HR exposes restricted Case/Task creation, participants, review transitions and wellbeing records. HR review status remains separate from the operational Case lifecycle. Education exposes groups, scoped person validation, membership lifecycle and linked support tasks. No new domain code writes raw Task/Case tables.

Notification templates use plain-text interpolation with required named values and no expression evaluation. In-app and SMTP remain native channels. SMS and webhook delivery use optional, fixed operator-configured gateway endpoints with stable idempotency keys; these are gateway contracts, not compatibility claims for a chosen vendor. The gateway must report delivery explicitly. Browser push is not represented as implemented.

The Python MIME adapter supports individual EML files, mbox imports and IMAP polling using TLS. Messages are bounded before parsing/fetching; attachments are bounded and are never executed or rendered as trusted HTML. A message is marked Seen only after durable Orgo acceptance. Failures remain available for retry. Tenant authority comes only from the API token, never mail headers. Intake stores a compact Signal plus a separate immutable normalized email envelope/attachments, rather than passing attachment bytes into the workflow evaluator.

Insights retains one PostgreSQL/Prisma read side with visibility-aware queries. CSV export, indexed pagination, operational gauges and structured request spans are implemented. A materialized warehouse is unnecessary for correctness and is not presented as completed merely because a target diagram mentions projections.

## UI and ecosystem

Additional routes use shared forms and product-owned components. Workflow plans, permission arrays and free-form integration payloads retain structured JSON editors where their values are inherently structured. Ordinary domain/account fields have labeled controls. An explicit per-account local command queue supports preview, export, delivery and conflict correction; it never stores authentication tokens and does not silently replace a failed online mutation with apparent success.

The hosted entry exports `OrgoApp`, `orgoSurface` and a permission-filtered command inventory. `orgo-surface/v1` is an Orgo-owned contract, not an invented Koali standard. A host imports the entry and Orgo styles and supplies routing. Actual Koali/Capsule contract packages and native provider protocols were not supplied in this workspace. Their final adapters/manifests must be based on those real contracts, not guessed names or shapes.


<!-- operations-documentary-09b-20261211:begin -->
## Lot 09B — recovery reconciliation refinement (design only)

Authority remains TARGET_ARCHITECTURE.md lot 09B and the executable owner services. The 09A fixture observed a valid restored LoginSession and reclaim of an expired uncertain lease; its mock gate was not an implemented owner gate. Reconciliation happens only after exact restored equality, under a recovery-specific operator grant, with normal dispatch disabled.

| Restored evidence / external evidence | Proposed recovery decision |
|---|---|
| Terminal operation with matching authenticated final provider receipt | Preserve terminal state and original operation identity; settle any inconsistent outbox state through owner service and audit. Do not resend. Process uses its original receipt predicate, not transport status. |
| Accepted but nonterminal receipt | Await authenticated final receipt or verified provider query; do not create a new operation or repeat the original request. |
| PENDING, PROCESSING, DEAD or FAILED with unknown delivery (including post-checkpoint activity) | Treat as uncertain until independent evidence resolves it. An expired lease, retry counter, failure/timeout or no local receipt is not proof of non-delivery. Quarantine without rewriting history or resetting attempts. |
| Verified never delivered and no post-checkpoint conflicting activity, or provider explicitly guarantees safe retry for the exact stable key and request | Owner-authorized selective release after activation under a valid generation; original IDs and keys retained. Never infer this solely from zero attempts. |
| Receipt conflicts, wrong tenant/provider/key, unverifiable missing post-checkpoint record or unavailable provider | Reject untrusted evidence, block affected effects and dependent processes; if incomplete inventory/containment prevents a safe boundary, block activation. |
| Human or timer step | Preserve frozen plan hash, revision, results and absolute wake_at/deadline. Re-evaluate current actor/scope and deadline under owner policy; no automatic approval or invented completion, no resetting timers. |

The current OutboxWorker.claim selects eligible PENDING or expired PROCESSING rows, increments attempts and establishes a 60-second token lease. `owned` protects completion and failure writes, not the remote call. `adapter.execute`, SMTP and HTTP channel effects precede completion; lease renewal failure or process loss can leave an external effect without durable acknowledgement. New design must fence claim AND dispatch for the admitted recovery generation and keep quarantined effects unreachable through all delivery/redrive paths. Prove stale claim and stale worker rejection; a check immediately before I/O alone cannot close the external atomicity gap. Use existing provider keys (integration organization:operation ID, notification identity) only under verified provider semantics, independent receipts/attempt evidence and explicit containment. Do not invent a generic exactly-once guarantee. Preserve existing OperationsService authenticated callback/terminal conflict checks and ProcessManager permission/revision/receipt-predicate checks. No direct bypass of Work or provider authority.

IdentityService.authenticate accepts unexpired nonterminated sessions and falls back to API tokens; forApiToken also gates queued actor contexts. Global restore invalidation must reach every credential type and both authentication paths. Candidate owner operations use `LoginSession.terminated_at/terminated_reason=forced`, `ApiToken.expires_at`, `IdentityChallenge.consumed_at`, `OidcAttempt.consumed_at`; audit and verify rejection even after restart. Keep identity rows and historical evidence, do not restore secrets from outside the authorized protected checkpoint, and do not equate session invalidation with current account/role/SSO validity. Reconcile changed/revoked credentials since checkpoint; if authoritative evidence is unavailable, block the affected authority. Re-provision provider tokens separately. Test both tenants and stale user/queued token contexts. A new forward migration may be needed for the persistent gate; do not regenerate the baseline or imply these primitives are a bulk restore implementation.
<!-- operations-documentary-09b-20261211:end -->


<!-- operations-documentary-09j-20261212:begin -->
## Lot 09J — reconciliation and uncertainty at the execution boundary

D09B-05 through D09B-09 remain normative design constraints. An admitted fixture state, successful SQL return, CONNECT marker, health check or recent lease does not resolve the owner reconciliation obligations. No restore authority may rely solely on a copyable SQL marker or restored token.

| Observed transition | Required treatment |
|---|---|
| Witness intent without confirmed local commit | BLOCKED; preserve both histories and predecessor fence; no automatic intent cleanup or reinitialization. |
| Local commit without witness confirmation | BLOCKED; preserve evidence; independent operator decision required. |
| Anchored activation without SQL grant | Not serving; do not infer process admission. Investigate grant state and approval consumption; no blind regrant. |
| SQL grant without valid authority or uncertain grant acknowledgement | Emergency containment; independently verify connections, prepared transactions and source/target isolation; not a clean drain. |
| SQL commit/response lost | UNKNOWN until stable owner command identity and durable state prove outcome; preserve idempotency record and request hash; do not blindly retry. |
| External dispatch/receipt uncertain | Preserve original operation/key/receipt/attempts, quarantine and reconcile with independent provider evidence; SQL fencing does not undo delivery. |
| Authority lost after an admitted mutation | No promise of immediate revocation or rollback; measure exposure, account for terminal or uncertain outcomes before any new checkpoint. |

Owner recovery-only reconciliation must be separately authorized and auditable, before normal API/worker admission. It must not reset attempts, manufacture successful receipt or timer completion, bypass RBAC, or infer current authority from historical database equality. Resolve pending intent through a separately qualified operator protocol; no implementation of that protocol is claimed in 09J.
<!-- operations-documentary-09j-20261212:end -->


<!-- operations-documentary-10b1-20261212:begin -->
## Lot 10B-1 — startup uncertainty rules

A start request is not a restore activation, and must not consume a restoration approval. An existing ACTIVE generation may request a fresh process admission only when the anchor and actual SQL fence/grant remain valid. If authority or SQL identity cannot be verified, do not start. A failed/uncertain probe must not change SQL grants, reset the witness or retry an owner command. Never allow an automatic migrate/seed/autologin to repair a restored target. An admission lost after startup closes new HTTP and worker work; independent emergency containment and in-flight outcome accounting remain required before a clean freeze. If the SQL grant outcome is UNKNOWN, preserve evidence and require independent operator reconciliation. Readiness, a process exit, and a recent lease are not proofs of freeze, credential invalidation or remote effect settlement. D09B-05..09 and D09J-07 remain unchanged.
<!-- operations-documentary-10b1-20261212:end -->


<!-- operations-documentary-10b3-20261214:begin -->
## Lot 10B-3 — adoption does not confer admission

The exact qualified fixture hooks can be installed as inactive-by-default code only after local regression. No change to production enablement, credentials, grants, seed/migrate policy, observer authority or external side effects. Retain explicit uncertainty: an application refusal is not SQL fencing; loss with in-flight work is not clean drain. R11 proves manual independent fencing only. Partial installation is not acceptance: retain backups, block further use, verify or rollback under exclusive maintenance. No automatic fallback from a configured fixture profile. No automatic repair or activation.
<!-- operations-documentary-10b3-20261214:end -->


<!-- operations-documentary-10c1-20261214:begin -->
## Lot 10C-1 — identity lifecycle and failure decisions

D10C-01..08 are specified in TARGET_ARCHITECTURE.md. Adoption approves the design requirements only, not SQL grants, Compose deployment, real identity changes or recovery. Implementation order: (1) disposable cluster provisioning and effective ACL manifest including actual Prisma migration history; (2) scoped close-only control executor and adversarial tests; (3) standalone configuration/secret isolation and true admission transport; (4) protected conservation/restore and complete deployment qualification. Steps may be subdivided; only verified owner changes may be adopted.

Missing/incorrect identity, credential, owner policy or catalog evidence: stop before opening admission. Partial provisioning: preserve evidence, quarantine and require explicit reviewed continuation; never adopt arbitrary preexisting roles or DB. Interrupted migration or ACL reconciliation: no app startup, record actual history/ACL and inspect; no reset or guessed success. Ambiguous SQL closure/opening: block and inspect actual cluster/role/session/authority; no automatic grant/retry; preserve independent witness. A close-only executor may quarantine a bound role but cannot confer activation; approval consumption and predecessor fence are separate checks. Maintenance, administrator and restore credentials are writers and must be absent/fenced for a successful clean checkpoint. Emergency termination cancels uncommitted work but does not establish clean drain or external effect outcome. Source ACL never acts as recovery authority; target stays isolated until independently re-established ACL, equality, reconciliation and approval. No live volume or historical launch changes in 10C-1.
<!-- operations-documentary-10c1-20261214:end -->


<!-- operations-documentary-10c4b1-20261215:begin -->
## Lot 10C-4B1 — protected startup/maintenance outcomes (2026-12-15)

| Event | Required disposition |
|---|---|
| Protected launcher missing config/selector, untrusted decision, stale binding | Refuse before normal init; no legacy or fixture-10b2 fallback |
| Valid logical decision but SQL mismatch | Close/latch; no role changes or automatic regrant |
| Decision changes during SQL probe/Nest init | Closure and cleanup, no listen/heartbeat; in-flight/uncertain state recorded |
| Successful validation | Runtime-specific admission only, before each relevant boundary; never infer entire transaction guarantee |
| Loss of authority, DRAINING, FROZEN, quarantine | New admissions closed; readiness false, liveness may remain; Worker stops new units, independent scoped fencing; account for existing work and external receipts |
| Maintenance approval absent, stale, wrong purpose or reused | Refuse CLI wrapper before invoking migration or seed; role/secret isolation must prevent bypass; profiles alone do not enforce this |
| Approved migration/seed | Distinct exact operation/identity while writers fenced, consume authorization durably before start; verify actual migration/history/catalog and close temporary role |
| Maintenance process crashes or response is uncertain | Do not replay/seed automatically. Preserve closed state; reconcile physical outcome, history and effects; new explicit authorization only after verified state |
| Process restarted | Fresh unique launch ID and authority check; no cached ACTIVE or old-generation grant; no automatic reopen after fenced state |
| Restored target ready but unreconciled | Remains closed; 10C-4A proves equality only; no activation or import of control state |

Local CLOSED -> VALIDATING -> ADMITTED -> CLOSED_LATCHED is not a substitute for durable authority. Any emergency termination is containment, not drain. Administrative/OS compromise, independent witness rollback, real secrets and effects must remain blocking requirements. Do not introduce production authorization through a test simulator.
<!-- operations-documentary-10c4b1-20261215:end -->


## Lot 10C-4B3 — convergence des entrées protégées (2026-12-16)

Ne pas activer automatiquement les entrées protégées. La décision signée de fixture et ses identités ne remplacent pas le témoin durable. Les résultats incertains de maintenance ne doivent pas déclencher de relance aveugle. Le fencing indépendant reste obligatoire.


<!-- operations-10d2-20261216:begin -->
## Lot 10D-2 — Drainage coopératif et fencing

Qualification native du lot 10D, 16 décembre 2026 : 154/154 contrôles PASS (29 principaux, 52 drainage, 43 urgence, 30 non-régression candidate), 539 références préservées, verdict `DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED`. Le rapport exact est conservé dans le pack 10D-2. L'adoption de ces huit sources ne met pas en service un profil protégé réel; elle est conditionnée par le batch d'installation, la non-régression locale et l'approbation opérateur. Les gates R09B, R10B, R10C, R10C4B et R10D restent ouvertes dans leur périmètre propriétaire complet.

### D10D — Résultats incertains et capture

Ne jamais convertir une terminaison forcée, l'absence de sessions ou la perte d'autorité en drainage propre. En cas d'UNCERTAIN, interdire la capture éligible et ne pas réessayer ni remettre automatiquement PENDING un claim PROCESSING; conserver la preuve pour réconciliation. La décision DRAINING s'applique au lancement courant, jamais à un redémarrage ou un nouveau processus. Distinguer fermeture d'admission, attestation locale et fencing SQL indépendant. L'ordre de la capture reste gel vérifié, dump, restauration fermée, vérification, réconciliation et autorisation durable ultérieure. Le 10D n'a pas construit de Kristal; aucune activation réelle ni garantie absolue de COMMIT. La durée locale de 25 s et les délais observés sont expérimentaux.
<!-- operations-10d2-20261216:end -->
