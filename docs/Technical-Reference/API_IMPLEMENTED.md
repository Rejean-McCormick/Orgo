# Orgo — Implemented HTTP routes

Generated from active controllers for the completion delivery, 2026-09-09; reconciled against the 2026-11-23 source snapshot. Route implementation is distinct from final runtime acceptance; see `LOCAL_VALIDATION.md`.

Health, login/recovery/reset and OIDC initiation/completion are explicitly public. `POST /api/v3/auth/local-auto-login` is also marked `@Public()` but is **disabled by default**: the handler rejects non-local/unauthorized contexts with 404 and applies tenant tandem-SSO restrictions. It is not a generally available login endpoint. Other routes require authentication. Product mutations generally require `Idempotency-Key`; password/login/SSO have their own security lifecycle. Tenant identity always comes from authentication. CSV and metrics routes return their declared content type; other routes use the Orgo JSON envelope.

| Method | Route | Owner file |
| --- | --- | --- |
| GET | `/api/v3/organizations` | `admin.controller.ts` |
| GET | `/api/v3/people` | `admin.controller.ts` |
| POST | `/api/v3/people` | `admin.controller.ts` |
| GET | `/api/v3/users` | `admin.controller.ts` |
| POST | `/api/v3/users` | `admin.controller.ts` |
| GET | `/api/v3/roles` | `admin.controller.ts` |
| POST | `/api/v3/roles` | `admin.controller.ts` |
| PATCH | `/api/v3/roles/:id/semantic-refs` | `admin.controller.ts` (new, runtime qualification pending) |
| PUT | `/api/v3/users/:id/roles` | `admin.controller.ts` |
| GET | `/api/v3/config/profile` | `admin.controller.ts` |
| PUT | `/api/v3/config/profile` | `admin.controller.ts` |
| GET | `/api/v3/maintenance/assets` | `admin.controller.ts` |
| POST | `/api/v3/maintenance/assets` | `admin.controller.ts` |
| POST | `/api/v3/maintenance/tasks` | `admin.controller.ts` |
| POST | `/api/v3/hr/cases` | `admin.controller.ts` |
| GET | `/api/v3/education/groups` | `admin.controller.ts` |
| POST | `/api/v3/education/groups` | `admin.controller.ts` |
| POST | `/api/v3/education/tasks` | `admin.controller.ts` |
| POST | `/api/v3/auth/login` | `auth.controller.ts` |
| POST | `/api/v3/auth/local-auto-login` | `auth.controller.ts` |
| GET | `/api/v3/auth/me` | `auth.controller.ts` |
| POST | `/api/v3/auth/logout` | `auth.controller.ts` |
| GET | `/api/v3/work/:type/:id/attachments` | `completion.controller.ts` |
| POST | `/api/v3/work/:type/:id/attachments` | `completion.controller.ts` |
| GET | `/api/v3/attachments/:id` | `completion.controller.ts` |
| DELETE | `/api/v3/attachments/:id` | `completion.controller.ts` |
| GET | `/api/v3/work/:type/:id/timeline` | `completion.controller.ts` |
| GET | `/api/v3/work/:type/:id/relations` | `completion.controller.ts` |
| POST | `/api/v3/work/:type/:id/relations` | `completion.controller.ts` |
| POST | `/api/v3/processes` | `completion.controller.ts` |
| GET | `/api/v3/processes` | `completion.controller.ts` |
| GET | `/api/v3/processes/:id` | `completion.controller.ts` |
| POST | `/api/v3/processes/:id/decision` | `completion.controller.ts` |
| POST | `/api/v3/processes/:id/adopt` | `completion.controller.ts` |
| POST | `/api/v3/processes/:id/compensate` | `completion.controller.ts` |
| POST | `/api/v3/integration-operations/:id/receipt` | `completion.controller.ts` |
| GET | `/api/v3/identity/tokens` | `completion.controller.ts` |
| POST | `/api/v3/identity/tokens` | `completion.controller.ts` |
| DELETE | `/api/v3/identity/tokens/:id` | `completion.controller.ts` |
| POST | `/api/v3/identity/users/:id/invite` | `completion.controller.ts` |
| PUT | `/api/v3/identity/users/:id/status` | `completion.controller.ts` |
| POST | `/api/v3/auth/password` | `completion.controller.ts` |
| POST | `/api/v3/auth/recover` | `completion.controller.ts` |
| POST | `/api/v3/auth/reset` | `completion.controller.ts` |
| GET | `/api/v3/maintenance/calendar` | `completion.controller.ts` |
| POST | `/api/v3/maintenance/calendar` | `completion.controller.ts` |
| PUT | `/api/v3/maintenance/calendar/:id/status` | `completion.controller.ts` |
| GET | `/api/v3/hr/cases` | `completion.controller.ts` |
| GET | `/api/v3/hr/cases/:id` | `completion.controller.ts` |
| POST | `/api/v3/hr/cases/:id/participants` | `completion.controller.ts` |
| PUT | `/api/v3/hr/cases/:id/review` | `completion.controller.ts` |
| POST | `/api/v3/hr/wellbeing` | `completion.controller.ts` |
| GET | `/api/v3/education/groups/:id/members` | `completion.controller.ts` |
| POST | `/api/v3/education/groups/:id/members` | `completion.controller.ts` |
| DELETE | `/api/v3/education/members/:id` | `completion.controller.ts` |
| GET | `/api/v3/identity/users/:id/scopes` | `completion.controller.ts` |
| POST | `/api/v3/identity/users/:id/scopes` | `completion.controller.ts` |
| DELETE | `/api/v3/identity/scopes/:id` | `completion.controller.ts` |
| POST | `/api/v3/identity/invitations` | `completion.controller.ts` |
| GET | `/health/live` | `health.controller.ts` |
| GET | `/health/ready` | `health.controller.ts` |
| GET | `/health/dependencies` | `health.controller.ts` |
| POST | `/api/v3/ik/interactions` | `interaction-kernel.controller.ts` |
| POST | `/api/v3/ingress/email` | `ingress.controller.ts` |
| GET | `/api/v3/ingress/email/:signalId` | `ingress.controller.ts` |
| GET | `/api/v3/ingress/email/:signalId/attachments/:index` | `ingress.controller.ts` |
| POST | `/api/v3/ingress/webhook` | `ingress.controller.ts` |
| POST | `/api/v3/integration-operations` | `operations.controller.ts` |
| GET | `/api/v3/integration-operations/:id` | `operations.controller.ts` |
| GET | `/api/v3/integration-operations` | `operations.controller.ts` |
| GET | `/api/v3/notifications` | `operations.controller.ts` |
| POST | `/api/v3/notifications` | `operations.controller.ts` |
| GET | `/api/v3/outbox` | `operations.controller.ts` |
| POST | `/api/v3/outbox/:id/redrive` | `operations.controller.ts` |
| GET | `/api/v3/insights/overview` | `operations.controller.ts` |
| GET | `/api/v3/audit` | `operations.controller.ts` |
| GET | `/api/v3/signals` | `process.controller.ts` |
| GET | `/api/v3/signals/:id` | `process.controller.ts` |
| POST | `/api/v3/signals` | `process.controller.ts` |
| POST | `/api/v3/signals/:id/process` | `process.controller.ts` |
| GET | `/api/v3/workflows` | `process.controller.ts` |
| POST | `/api/v3/workflows/:code/versions` | `process.controller.ts` |
| POST | `/api/v3/workflows/:code/import` | `process.controller.ts` |
| GET | `/api/v3/workflow-versions/:id/export` | `process.controller.ts` |
| POST | `/api/v3/workflow-versions/:id/simulate` | `process.controller.ts` |
| POST | `/api/v3/workflow-versions/:id/execute` | `process.controller.ts` |
| GET | `/api/v3/communications/templates` | `product-operations.controller.ts` |
| PUT | `/api/v3/communications/templates/:code` | `product-operations.controller.ts` |
| POST | `/api/v3/communications/templates/:code/send` | `product-operations.controller.ts` |
| PUT | `/api/v3/notifications/:id/read` | `product-operations.controller.ts` |
| GET | `/api/v3/reports/tasks.csv` | `product-operations.controller.ts` |
| GET | `/api/v3/system/overview` | `product-operations.controller.ts` |
| GET | `/api/v3/system/metrics` | `product-operations.controller.ts` |
| POST | `/api/v3/system/retention` | `product-operations.controller.ts` |
| GET | `/api/v3/routing/rules` | `routing.controller.ts` |
| POST | `/api/v3/routing/rules` | `routing.controller.ts` |
| POST | `/api/v3/routing/tasks/:id` | `routing.controller.ts` |
| GET | `/api/v3/auth/sso/config` | `sso.controller.ts` |
| POST | `/api/v3/auth/sso/start` | `sso.controller.ts` |
| POST | `/api/v3/auth/sso/complete` | `sso.controller.ts` |
| GET | `/api/v3/identity/sso` | `sso.controller.ts` |
| POST | `/api/v3/identity/sso` | `sso.controller.ts` |
| DELETE | `/api/v3/identity/sso/:id` | `sso.controller.ts` |
| POST | `/api/v3/sync/replay` | `sync.controller.ts` |
| GET | `/api/v3/tasks` | `work.controller.ts` |
| GET | `/api/v3/tasks/:id` | `work.controller.ts` |
| POST | `/api/v3/tasks` | `work.controller.ts` |
| PATCH | `/api/v3/tasks/:id/status` | `work.controller.ts` |
| PATCH | `/api/v3/tasks/:id/assignment` | `work.controller.ts` |
| PATCH | `/api/v3/tasks/:id` | `work.controller.ts` |
| POST | `/api/v3/tasks/:id/comments` | `work.controller.ts` |
| GET | `/api/v3/cases` | `work.controller.ts` |
| GET | `/api/v3/cases/:id` | `work.controller.ts` |
| POST | `/api/v3/cases` | `work.controller.ts` |
| PATCH | `/api/v3/cases/:id/status` | `work.controller.ts` |
| PATCH | `/api/v3/cases/:id` | `work.controller.ts` |
| PATCH | `/api/v3/tasks/:id/case` | `work.controller.ts` |

Total: **116 routes** (controller decorators observed in the 2026-11-23 snapshot).


## Interaction Kernel

- `POST /api/v3/ik/interactions` — authenticated machine boundary for `governance.decision.execute/1.0.0` and `kristal.artifact.ready/2.0.0`. Konnaxion decisions resolve the configured active workflow; Da’at artifact-ready events persist a Kristal artifact Signal and optionally queue the configured Kristal artifact workflow.
- `POST /api/v3/integration-operations` with `provider: "konnaxion"` and `operation: "recommend_reconsideration"` queues an `operational.reconsideration.recommended/1.0.0` event. Supply the case UUID as `subject_id`, set `subject_type` to `case` and send `request.reason_codes` with 1–100 nonempty codes and an optional `request.summary`. The caller needs case access, `signals:read`, `integrations:write` and an idempotency key.

Orgo resolves the decision and participant scope from the single processed decision Signal and its original acceptance record. The worker sends the recommendation through the configured Konnaxion IK endpoint. A matching acceptance receipt completes delivery and preserves the receipt identifier. Replays retain the same event identity. The event carries `authority_effect: "none"`, forbids a final receipt and leaves the case and decision unchanged.

This endpoint is implemented in the main Orgo product, not `Orgo_Worlds`. End-to-end Konnaxion↔Orgo qualification remains pending.

ESCO annotations for roles and tasks: see [ESCO work references](ESCO_WORK_REFERENCES.md) for payload, revision and authorization semantics.
