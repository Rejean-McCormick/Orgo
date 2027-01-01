<!-- koa-multilingual-v6-20261129:begin -->
> **Référence de développement multilingue :** [Architecture multilingue du dépôt](docs/MULTILINGUE_ARCHITECTURE.md). Elle décrit le fonctionnement cible achevé et prévaut sur les anciennes orientations linguistiques. Les [adaptations et vérifications du code](docs/CODE_A_METTRE_A_JOUR_MULTILINGUE.md) sont suivies séparément. Les états de version, preuves historiques, verrous et contrats d’exécution propriétaires restent inchangés.
<!-- koa-multilingual-v6-20261129:end -->

# Orgo

Use **Explore page** to find and focus a control in Orgo. See [keyboard navigation in standalone and hosted views](docs/Technical-Reference/UI_AND_KOALI_INTEGRATION.md#keyboard-navigation).

[![Orgo CI](https://github.com/Rejean-McCormick/Orgo/actions/workflows/ci.yml/badge.svg)](https://github.com/Rejean-McCormick/Orgo/actions/workflows/ci.yml)
[![LevelUpDiag qualification](https://github.com/Rejean-McCormick/Orgo/actions/workflows/levelupdiag.yml/badge.svg)](https://github.com/Rejean-McCormick/Orgo/actions/workflows/levelupdiag.yml)
[![LevelUpDiag-Orgo self-test](https://github.com/Rejean-McCormick/LevelUpDiag-Orgo/actions/workflows/self-test.yml/badge.svg)](https://github.com/Rejean-McCormick/LevelUpDiag-Orgo/actions/workflows/self-test.yml)
[![Orgo Worlds boundary](https://github.com/Rejean-McCormick/Orgo-Worlds/actions/workflows/ci.yml/badge.svg)](https://github.com/Rejean-McCormick/Orgo-Worlds/actions/workflows/ci.yml)

Orgo is an Orgo-owned, multi-tenant workflow and coordination application in the kOA Digital Ecosystem. It turns accepted Signals into governed operational Work through Organizations, Cases, Tasks, workflows, routing, audit and insights.

Orgo owns its workflow state, business authorization and business UI. It can run standalone. Hosted composition does not transfer authority over Orgo Tasks, Cases, Signals, Workflows, tenant rules or RBAC to the host.

The repository is licensed under AGPL-3.0-or-later.

## Public verification

Orgo is continuously validated on clean GitHub-hosted runners. The badges above are the live source of truth for the current hosted validation state.

The native Orgo workflow performs a locked dependency install, Prisma client generation and disposable PostgreSQL migration, architecture validation, TypeScript checks, unit tests, PostgreSQL integration tests and production builds.

A separate `LevelUpDiag-Orgo` repository acts as an independent diagnostic authority. Its own self-test workflow validates the diagnostic suite before Orgo uses it. The Orgo qualification workflow then checks out the exact Orgo revision and executes LevelUpDiag against that external target rather than injecting tests into the product repository.

The qualification workflow records exact component revisions and retains GitHub Actions evidence artifacts, so a hosted result can be tied back to the Orgo and diagnostic commits that produced it.

`Orgo-Worlds` is validated separately through its standalone boundary workflow. Deeper qualification campaigns remain available as explicit/manual gates where they require disposable infrastructure or broader ecosystem dependencies.

## Documentation

The canonical documentation entry point is [`docs/README.md`](docs/README.md).

Recommended reading:

1. [`docs/Technical-Reference/IMPLEMENTATION_STATUS.md`](docs/Technical-Reference/IMPLEMENTATION_STATUS.md) — implemented surface and dated validation evidence.
2. [`docs/status/2026-10-01-kristal-v6-integration.md`](docs/status/2026-10-01-kristal-v6-integration.md) — Kristal v6 / IK v2 integration update.
3. [`docs/status/2026-09-17-acceptance-status.md`](docs/status/2026-09-17-acceptance-status.md) — latest full production-acceptance campaign retained in the repository.
4. [`docs/Technical-Reference/TARGET_ARCHITECTURE.md`](docs/Technical-Reference/TARGET_ARCHITECTURE.md) — architectural target and invariants.
5. [`docs/Technical-Reference/ARCHITECTURE_TO_CODE.md`](docs/Technical-Reference/ARCHITECTURE_TO_CODE.md) — architecture-to-source ownership map.
6. [`docs/Technical-Reference/API_IMPLEMENTED.md`](docs/Technical-Reference/API_IMPLEMENTED.md) — implemented HTTP route inventory.
7. [`docs/Technical-Reference/LOCAL_VALIDATION.md`](docs/Technical-Reference/LOCAL_VALIDATION.md) — reproducible local validation procedure.
8. [`docs/Technical-Reference/BOUNDARIES_AND_OWNERSHIP.md`](docs/Technical-Reference/BOUNDARIES_AND_OWNERSHIP.md) — Orgo and ecosystem ownership boundaries.
9. [`docs/Technical-Reference/GLOSSARY.md`](docs/Technical-Reference/GLOSSARY.md) — shared terminology.

Dated release/development evidence is kept under [`docs/status/`](docs/status/). The current development-tree acceptance record is [`docs/status/2026-09-17-acceptance-status.md`](docs/status/2026-09-17-acceptance-status.md); the immutable tagged RC baseline remains documented separately in the historical status records.

## Current validation status

The native GitHub-hosted Orgo CI is active on the repository and exercises the application from a clean checkout with locked dependencies, PostgreSQL, Prisma generation/migrations, architecture checks, typechecking, unit/integration tests and production builds.

`LevelUpDiag-Orgo` is published as a separate repository with its own hosted self-test. Orgo also carries a cross-repository LevelUpDiag qualification workflow; its live badge above reflects the latest hosted run.

The [guarded Konnaxion ↔ Orgo owner kit](validation/konnaxion-orgo-ik/README.md#dated-fakeplant-evidence) passed the isolated Fakeplant run on 30 December 2026. Use the [AI navigation index](docs/ai/INDEX.md) to find the owner contract and test for the workflow you are changing.

The Kristal v6 migration is described in [`docs/status/2026-10-01-kristal-v6-integration.md`](docs/status/2026-10-01-kristal-v6-integration.md). A previously cited `VALIDATION_KRISTAL_V6.md` report is **not present** in the distributed source/documentation snapshots, so its reported architecture, syntax, scenario-injector (11/11), and link-check outcomes are **historical/unverified here**, not independently inspectable retained evidence. Do not treat these numbers as current CI or full deployment qualification; see the dated 2026-09-17 acceptance record for its own scope and rerun the appropriate tests for the working tree.

The latest retained full production-acceptance campaign remains the dated 2026-09-17 record under [`docs/status/`](docs/status/). Hosted CI and LevelUpDiag provide current continuous verification; the dated acceptance record remains the historical full acceptance evidence.

## Core invariants

- `Organization` is the tenant boundary.
- `Work` owns canonical Case/Task mutations.
- `Task` is the canonical executable unit of work.
- `Case` is the durable situation/context and primary operational workspace.
- `Signal` is a first-class persisted accepted-input/evidence object.
- Workflow evaluation is deterministic and side-effect free; owner services apply resolved actions.
- Durable external or long-running effects use idempotency, outbox/worker boundaries and explicit receipts.
- Insights are read/analysis projections and do not own operational state.
- External systems are reached through explicit ports/adapters; Orgo does not write their internal stores.
- Koali hosting is optional and never replaces Orgo authorization.

## Implementation authority

Executable source, `apps/api/prisma/schema.prisma`, the current Prisma migration baseline, active tests and generated route inventory are the implementation authority. Architecture documents describe intended ownership and constraints; they are not proof that a feature exists unless the implementation/status documents and source support it.

## Kristal v6 integration

Orgo's `kristal` provider now uses the ecosystem-native path **Orgo → Interaction Kernel → Da’at → Kristal Standard 6.0.0**. A knowledge build freezes the selected Case/Task into an immutable ArtifactRef inside the IntegrationOperation, then delivers it post-commit through `kristal.build.request/2.0.0`. Returned `kristal.artifact.ready/2.0.0` events enter Orgo as Signals.

Kristal v6 `actionability` is preserved as input to Orgo routing; it never bypasses Orgo authorization or mutates Case/Task state directly.

### kOA Tandem — OIDC

Configuration progressive, jamais activée implicitement : [docs/Technical-Reference/TANDEM_KONNAXION_ORGO_OIDC_V1.md](docs/Technical-Reference/TANDEM_KONNAXION_ORGO_OIDC_V1.md). Diagnostic lecture seule : `DIAG_TANDEM_SSO.cmd`.

## Vérification des intégrations satellites (27 octobre 2026)

Voir [le contrôle de compatibilité et les limites de qualification](docs/Integration-Verification-2026-10-27.md). Les versions et statuts externes doivent être vérifiés avant tout déploiement.

<!-- koa-facet-consumer:begin -->
## Shared visual identity

[Facet integration profile](docs/facet-integration.md) · [Central Facet Design Definition](https://github.com/Rejean-McCormick/kOA-UI_Design-Definition). Documentation Pages is pending approval and deployment; the existing application is unchanged.
<!-- koa-facet-consumer:end -->


<!-- kristal-operations-local-closure-20261217:begin -->
## Kristal Operations — clôture locale du 17 décembre 2026

- [Orgo : preuve native locale, pilote R3](docs/Technical-Reference/KRISTAL_OPERATIONS_LOCAL_CLOSURE_20261217.md).
- Lot 14 R3 : qualification locale réussie et adoptée; production bloquée. Lire la preuve datée et ses limites avant toute opération. Pas de transfert automatique du PASS à une autre révision.
<!-- kristal-operations-local-closure-20261217:end -->
