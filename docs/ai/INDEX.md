<!-- koa-multilingual-v6-20261129:begin -->
> **Référence de développement multilingue :** [Architecture multilingue du dépôt](../MULTILINGUE_ARCHITECTURE.md). Elle décrit le fonctionnement cible achevé et prévaut sur les anciennes orientations linguistiques. Les [adaptations et vérifications du code](../CODE_A_METTRE_A_JOUR_MULTILINGUE.md) sont suivies séparément. Les états de version, preuves historiques, verrous et contrats d’exécution propriétaires restent inchangés.
<!-- koa-multilingual-v6-20261129:end -->

# Orgo — AI Navigation Index

This index routes by intent. It does not replace the referenced authority source, and documentation is not proof that runtime behavior exists.

## Authority model

Use the source that owns the question:

- **Implemented runtime behavior:** `apps/api/`, `apps/web/`, active tests and runtime configuration.
- **Physical persistence:** `apps/api/prisma/schema.prisma` and `apps/api/prisma/migrations/`.
- **Dated implementation/validation ledger:** `docs/Technical-Reference/IMPLEMENTATION_STATUS.md`.
- **Target architecture:** `docs/Technical-Reference/TARGET_ARCHITECTURE.md`.
- **Ownership/dependency boundaries:** `docs/Technical-Reference/ARCHITECTURE_TO_CODE.md` and `docs/Technical-Reference/BOUNDARIES_AND_OWNERSHIP.md`.
- **Implemented HTTP inventory:** `docs/Technical-Reference/API_IMPLEMENTED.md`, verified against controllers.
- **Semantic contracts:** `docs/Technical-Reference/CONTRACTS.md` and the relevant v3 reference.
- **Validation procedure:** `docs/Technical-Reference/LOCAL_VALIDATION.md` and `validation/README.md`.

If sources disagree, do not silently reconcile them. Follow the source with authority for the specific question and record the conflict.

## Route by task

| Question / task | Start here | Implementation / evidence | Verification | Authority / status caveat |
|---|---|---|---|---|
| What is implemented now? | `docs/Technical-Reference/IMPLEMENTATION_STATUS.md` | `apps/api/`, `apps/web/` | relevant tests, `npm run typecheck`, `npm run build` | Status evidence is dated; source and current test results determine the present tree. |
| What architecture must a change preserve? | `docs/Technical-Reference/TARGET_ARCHITECTURE.md` | `docs/Technical-Reference/ARCHITECTURE_TO_CODE.md`, `apps/api/src/orgo/` | `npm run check:architecture` plus relevant tests | Target architecture is normative intent, not proof of implementation. |
| Who owns Cases, Tasks, Signals and domain mutations? | `docs/Technical-Reference/BOUNDARIES_AND_OWNERSHIP.md` | `apps/api/src/orgo/modules/work/`, `apps/api/src/orgo/modules/intake/`, `apps/api/src/orgo/modules/domains/` | `npm run check:architecture`, integration tests | Work owns canonical Case/Task mutations; Intake owns accepted Signals. |
| What are Signal / Work / Workflow semantics? | `docs/Technical-Reference/v3/3-Orgo v3 - Task Case and Workflow Contract.md` | `apps/api/src/orgo/modules/intake/`, `work/`, `orchestration/` | `apps/api/test/integration/runtime.test.ts` | Semantic contracts and runtime evidence have different authority. |
| What is actually persisted? | `apps/api/prisma/schema.prisma` | `apps/api/prisma/migrations/00000000000000_initial/migration.sql` | `npm run db:generate`; migration/integration validation | Prisma schema plus migration SQL are physical authority. The v3 schema reference contains stale implementation-status text. |
| How should the database evolve? | `docs/Technical-Reference/TARGET_ARCHITECTURE.md` § Database evolution | Prisma schema and migrations | `npm run db:generate`, migration validation | Add forward migrations. Do not rebuild the initial baseline from Prisma alone because DB-only invariants may live in SQL. |
| What HTTP/API surface exists? | `docs/Technical-Reference/API_IMPLEMENTED.md` | `apps/api/src/orgo/adapters/inbound/http/` | `apps/api/test/unit/contracts.test.ts`, integration tests | A documented endpoint is not proof of a mounted/current route; verify controller wiring. |
| How do authentication, SSO and permissions work? | `docs/Technical-Reference/IMPLEMENTATION_STATUS.md` | `apps/api/src/orgo/modules/identity/`, `auth.controller.ts`, `sso.controller.ts`, `boundary.ts` | `oidc-url.test.ts`, integration tests | UI/browser evidence with mocked public SSO config does not prove real OIDC-provider interoperability. |
| How do workflows, long processes and external operations behave? | `docs/Technical-Reference/COMPLETION_DECISIONS.md` | `apps/api/src/orgo/modules/orchestration/`, `modules/integrations/`, `platform/outbox/` | integration tests | Remote effects are durable/receipt-driven; bridge presence does not prove provider-native compatibility. |
| How should Maintenance, HR or Education change Work? | `docs/Technical-Reference/v3/4-Orgo v3 - Domain Modules.md` | `apps/api/src/orgo/modules/domains/`, Work APIs | `npm run check:architecture`, integration tests | Domain extensions must not create a competing canonical Case/Task lifecycle. |
| How should Insights/reporting be treated? | `docs/Technical-Reference/v3/6-Orgo v3 - Insights and Analytics.md` | `apps/api/src/orgo/modules/insights/` and read-side code | relevant integration tests | Read/projection surfaces are not write authority for operational state. |
| What are the UI and Koali boundaries? | `docs/Technical-Reference/UI_AND_KOALI_INTEGRATION.md` | `apps/web/` | `npm run typecheck`, `npm run build` | Orgo remains standalone-capable; host capability projection is not Orgo authorization. |
| How are ecosystem integrations bounded? | `docs/Technical-Reference/BOUNDARIES_AND_OWNERSHIP.md` | `apps/api/src/orgo/integrations/`, `modules/integrations/operations.service.ts` | integration tests | External systems own their own state; generic bridges do not prove native interoperability. |
| What validation should I run? | `docs/Technical-Reference/LOCAL_VALIDATION.md` | `scripts/validate-local.mjs`, `scripts/check-architecture.mjs`, `scripts/test-pglite.mjs` | `npm run validate:local` or the narrowest relevant command | Presence of a script/configuration is not PASS evidence. Record what actually ran. |
| What does the latest retained validation evidence prove? | `docs/status/2026-09-15-current-status.md` and `docs/Technical-Reference/IMPLEMENTATION_STATUS.md` | compare against the current tree | rerun relevant commands | The retained 2026-09-15 results predate later repository cleanup. |
| How is local deployment wired? | `docker-compose.yml` | `apps/api/Dockerfile`, `apps/web/Dockerfile`, root `.env.example` | Docker health/readiness plus relevant application checks | Compose configuration proves wiring, not successful deployment. |
| How does the scenario injector work? | `tools/scenario-injector/README.md` | `tools/scenario-injector/cli.mjs`, `lib.mjs` | `tools/scenario-injector/tests/lib.test.mjs` | Treat generated scenarios/examples as tooling artifacts, not runtime authority. |
| I need terminology | `docs/Technical-Reference/GLOSSARY.md` | verify runtime enums/fields in code/schema | relevant tests when behavior depends on it | Vocabulary documentation does not prove physical representation. |

## Fast verification choices

Use the narrowest evidence that can falsify the change, then broaden when needed:

- For a Konnaxion ↔ Orgo transaction, use the [guarded owner kit](../../validation/konnaxion-orgo-ik/README.md#dedicated-fakeplant-profile-beside-an-existing-orgo-instance). Confirm an isolated test World, volumes and owner permissions before execution. The dated PASS applies to that local scenario.
- Dependency or ownership change: `npm run check:architecture`.
- Type-level API/web change: `npm run typecheck`.
- API business-rule change: `npm run test`, then `npm run test:integration`.
- Prisma/schema change: `npm run db:generate`, then migration/integration validation.
- Migration-baseline behavior: `npm run test:pglite` and the repository validation procedure.
- Build/runtime packaging change: `npm run build`.
- Broad local acceptance: `npm run validate:local`.

Never convert a previous PASS, configured tool, route scan, static test count or documentation claim into a statement that the current tree passes.

For ESCO occupation and task annotations, start with [ESCO work references](../Technical-Reference/ESCO_WORK_REFERENCES.md). Verify Work/role mutation authority, source identity, and the qualification status before treating annotations as available.

<!-- operations-documentary-20261211:begin -->
## Organisation-operations — documentary recovery design (2026-12-11)

Start with [TARGET_ARCHITECTURE.md section 10.2](../Technical-Reference/TARGET_ARCHITECTURE.md#102-organisation-operations--proposed-durable-recovery-target-2026-12-11) and [LOCAL_VALIDATION.md](../Technical-Reference/LOCAL_VALIDATION.md). Preserve the existing operational/Kristal/materialization split, physical schema authority and tenant boundaries. The common Arketype profile and private recovery contract remain candidates; no implemented backup/restore API or Koali integration is inferred. Read current contracts and owner evidence before coding.
<!-- operations-documentary-20261211:end -->


<!-- operations-documentary-09b-20261211:begin -->
## Local Kristal recovery (PRF-25)

For owner checkpoint, quiescence, isolated restore, credential/receipt reconciliation and explicit activation, start with [TARGET_ARCHITECTURE.md](../Technical-Reference/TARGET_ARCHITECTURE.md) supplements to 10.2 (lots 07 and 09B), [COMPLETION_DECISIONS.md](../Technical-Reference/COMPLETION_DECISIONS.md) lot 09B and [ARCHITECTURE_TO_CODE.md](../Technical-Reference/ARCHITECTURE_TO_CODE.md). Follow [LOCAL_VALIDATION.md](../Technical-Reference/LOCAL_VALIDATION.md) for gates R09B-01 through R09B-09. [IMPLEMENTATION_STATUS.md](../Technical-Reference/IMPLEMENTATION_STATUS.md) records dated lot 09A synthetic service evidence; production remains blocked. Do not assume a runtime gate, bulk credential operation or recovery endpoint exists. PRF-25 is descriptive, local conservation uses separate candidate native v9 artifacts, no migration of existing v6 integration and no Da'at dependency. Koali/Manager/Diag do not replace owner activation authority.
<!-- operations-documentary-09b-20261211:end -->


<!-- operations-documentary-09j-20261212:begin -->
## Lot 09J — convergence after experimental recovery lots 09C–09I

Read [TARGET_ARCHITECTURE.md](../Technical-Reference/TARGET_ARCHITECTURE.md) supplement 10.2 design 0.3 first: preserve Prisma and owner service authority, establish instance-wide admission and role separation, coordinate durable independent witness with actual fencing, keep protection of keys/publication and reconciliation blocking. [ARCHITECTURE_TO_CODE.md](../Technical-Reference/ARCHITECTURE_TO_CODE.md) lot 09J maps static writer paths; [COMPLETION_DECISIONS.md](../Technical-Reference/COMPLETION_DECISIONS.md) records uncertainty handling; [IMPLEMENTATION_STATUS.md](../Technical-Reference/IMPLEMENTATION_STATUS.md) records the fixture evidence; [LOCAL_VALIDATION.md](../Technical-Reference/LOCAL_VALIDATION.md) maintains R09B-01..09 (all NOT_RUN at full deployment scope). Do not mistake the 09I typed rename or 09H triggers for an adopted runtime, or a fixture PASS for activation authority. No new runtime module or endpoint is installed by these documents.
<!-- operations-documentary-09j-20261212:end -->


<!-- operations-documentary-10b1-20261212:begin -->
## Lot 10B-1 — protected native PostgreSQL startup (design)

Read TARGET_ARCHITECTURE (D10B-01..06), ARCHITECTURE_TO_CODE (actual entrypoint mapping), LOCAL_VALIDATION (R10B-01..10), COMPLETION_DECISIONS (startup uncertainty) and IMPLEMENTATION_STATUS (dated 10A evidence). Contract adoption precedes staged implementation. Preserve Prisma, legacy PGlite and existing routes; no claim of production admission or deployment change.
<!-- operations-documentary-10b1-20261212:end -->


<!-- operations-documentary-10b3-20261214:begin -->
## Lot 10B-3 — fixture-only startup code adoption

See [TARGET_ARCHITECTURE.md](../Technical-Reference/TARGET_ARCHITECTURE.md), [LOCAL_VALIDATION.md](../Technical-Reference/LOCAL_VALIDATION.md), [ARCHITECTURE_TO_CODE.md](../Technical-Reference/ARCHITECTURE_TO_CODE.md) and [IMPLEMENTATION_STATUS.md](../Technical-Reference/IMPLEMENTATION_STATUS.md) for exact R11 evidence and local adoption prerequisites. The two admission modules and seven hook files are fixture-only and inactive with historical environment; no production authorization. Read the 10B-3 installation report before claiming adoption or legacy regression. No provider, deployment or maintenance authority is added.
<!-- operations-documentary-10b3-20261214:end -->


<!-- operations-documentary-10c1-20261214:begin -->
## Operations identity deployment — lot 10C-1

- `../Technical-Reference/TARGET_ARCHITECTURE.md`: D10C-01..08, separate protected PostgreSQL deployment and credential/ACL lifecycle.
- `../Technical-Reference/LOCAL_VALIDATION.md`: R10C-01..12, all NOT_RUN at full scope.
- `../Technical-Reference/COMPLETION_DECISIONS.md`: maintenance and uncertainty rules.
- `../Technical-Reference/ARCHITECTURE_TO_CODE.md`: exact Compose/Prisma/script mapping, next isolated 10C-2 candidate.
- `../Technical-Reference/IMPLEMENTATION_STATUS.md`: dated 10B-3 R3 adoption and bounded PGlite proof. No production activation, historical profile preserved.
<!-- operations-documentary-10c1-20261214:end -->


<!-- operations-documentary-10c4b1-20261215:begin -->
## Lot 10C-4B1 — protected launch contract

Read [TARGET_ARCHITECTURE.md](../Technical-Reference/TARGET_ARCHITECTURE.md) D10C4B-01..08, [LOCAL_VALIDATION.md](../Technical-Reference/LOCAL_VALIDATION.md) R10C4B-01..12, [COMPLETION_DECISIONS.md](../Technical-Reference/COMPLETION_DECISIONS.md) for loss/restart/maintenance, [ARCHITECTURE_TO_CODE.md](../Technical-Reference/ARCHITECTURE_TO_CODE.md) for actual launcher and maintenance paths and [IMPLEMENTATION_STATUS.md](../Technical-Reference/IMPLEMENTATION_STATUS.md) for dated 10C2 R2B/10C3 R2/10C4A R3 evidence. A new protected fixture must be distinct from fixture-10b2 and the legacy default; production remains blocked. 10C-4B1 changes documentation only; future staged code qualification and separately approved adoption.
<!-- operations-documentary-10c4b1-20261215:end -->


## Lot 10C-4B3 — convergence des entrées protégées (2026-12-16)

Consulter TARGET_ARCHITECTURE, LOCAL_VALIDATION, COMPLETION_DECISIONS, ARCHITECTURE_TO_CODE et IMPLEMENTATION_STATUS pour le statut du lot 10C-4B3. Le mode historique demeure la référence de fonctionnement; les entrées protégées sont expérimentales.


<!-- operations-10d2-20261216:begin -->
## Lot 10D-2 — Drainage coopératif et fencing

Qualification native du lot 10D, 16 décembre 2026 : 154/154 contrôles PASS (29 principaux, 52 drainage, 43 urgence, 30 non-régression candidate), 539 références préservées, verdict `DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED`. Le rapport exact est conservé dans le pack 10D-2. L'adoption de ces huit sources ne met pas en service un profil protégé réel; elle est conditionnée par le batch d'installation, la non-régression locale et l'approbation opérateur. Les gates R09B, R10B, R10C, R10C4B et R10D restent ouvertes dans leur périmètre propriétaire complet.

### Operations — suite 10D / 10D-2

Pour le drainage coopératif et l'urgence, consulter TARGET_ARCHITECTURE (contrat), COMPLETION_DECISIONS (incertitude), LOCAL_VALIDATION (matrice R10D), ARCHITECTURE_TO_CODE (huit sources) et IMPLEMENTATION_STATUS (preuves et limites). Le profil de fixture ne vaut pas autorisation de production. Le batch 10D-2 propose l'adoption des huit sources après non-régression PGlite et approbation; vérifier son rapport final avant de considérer le code adopté.
<!-- operations-10d2-20261216:end -->
