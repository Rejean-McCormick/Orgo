import 'reflect-metadata';
import { decisionRouteKeys } from '../../src/orgo/integrations/interaction-kernel/decision-delivery';
import { WorkService } from '../../src/orgo/modules/work/public';
import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import type { INestApplication } from '@nestjs/common';
import { createApp } from '../../src/bootstrap';
import { Database } from '../../src/orgo/platform/database';
import { OutboxWorker } from '../../src/orgo/platform/outbox/worker.service';
import { WorkflowService } from '../../src/orgo/modules/orchestration/workflow.service';
import { tokenHash } from '../../src/orgo/modules/identity/identity.service';
import type { ExecutionContext } from '../../src/orgo/platform/contracts';

let app: INestApplication;
let db: Database;
let worker: OutboxWorker;
let workflow: WorkflowService;
let base = '';
let tenant = '';
let bearer = '';
const workflowCode = `ik-qualification-${randomUUID()}`;
const previousEnv = {
  workflow: process.env.KONNAXION_DECISION_WORKFLOW_CODE,
  label: process.env.KONNAXION_DECISION_LABEL,
  type: process.env.KONNAXION_DECISION_TYPE,
  category: process.env.KONNAXION_DECISION_CATEGORY,
  severity: process.env.KONNAXION_DECISION_SEVERITY,
  kristalLabel: process.env.KRISTAL_ARTIFACT_LABEL,
};

function restore(name: string, value: string | undefined) {
  if (value === undefined) delete process.env[name];
  else process.env[name] = value;
}

async function postIk(body: unknown, key: string) {
  const response = await fetch(`${base}/api/v3/ik/interactions`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${bearer}`,
      'Idempotency-Key': key,
      'X-Correlation-ID': 'decision:5201',
    },
    body: JSON.stringify(body),
  });
  return { status: response.status, ...(await response.json()) } as any;
}

function envelope(key: string, revision = '1') {
  return {
    specversion: 'ik/1.1',
    id: randomUUID(),
    class: 'command',
    time: new Date().toISOString(),
    profile: { id: 'governance.decision.execute', version: '1.0.0' },
    source: { system: 'konnaxion' },
    target: { system: 'orgo', organization: tenant },
    subject: { type: 'decision', id: '5201' },
    correlation_id: 'decision:5201',
    idempotency_key: key,
    authority: {
      kind: 'governance-mandate',
      claims: ['authority://konnaxion/decision/5201'],
    },
    data: { decision_revision: revision },
    artifact_refs: [
      {
        owner: { system: 'konnaxion' },
        artifact_type: 'konnaxion.decision_record',
        artifact_id: 'konnaxion:decision_record:5201',
        version: revision,
        integrity: { algorithm: 'sha256', digest: 'a'.repeat(64) },
      },
    ],
    response: { acceptance_receipt: true, final_receipt: true },
  };
}

function korWorkStatusEnvelope(key: string, taskId: string, report = 'Checkpoint submitted from Kor.') {
  return {
    specversion: 'ik/1.1',
    id: randomUUID(),
    class: 'command',
    time: new Date().toISOString(),
    profile: { id: 'orgo.work.status.submit', version: '1.1.0' },
    source: { system: 'kor', instance: 'integration-test' },
    target: { system: 'orgo', organization: tenant },
    subject: { type: 'task', id: taskId },
    correlation_id: `kor:task:${taskId}`,
    idempotency_key: key,
    authority: { kind: 'kor-user-action', context: { subject_ref: 'test-human' } },
    data: {
      schema_version: '1.1.0',
      work_ref: taskId,
      checkpoint_ref: 'konvergence-e2e',
      reported_at: new Date().toISOString(),
      report,
    },
    artifact_refs: [],
    response: { acceptance_receipt: true, final_receipt: true },
  };
}

function artifactReadyEnvelope(key: string) {
  return {
    specversion: 'ik/1.1',
    id: randomUUID(),
    class: 'event',
    time: new Date().toISOString(),
    profile: { id: 'kristal.artifact.ready', version: '2.0.0' },
    source: { system: 'daat' },
    target: { system: 'orgo', organization: tenant },
    subject: { type: 'kristal-build', id: 'build-42' },
    correlation_id: 'kristal:build-42',
    idempotency_key: key,
    data: { build_ref: 'build-42', stage: 'kristal-state' },
    artifact_refs: [
      {
        owner: { system: 'kristal' },
        artifact_type: 'kristal_state',
        artifact_id: 'sha256:' + 'c'.repeat(64),
        version: '6.0.0',
        integrity: { algorithm: 'sha256', digest: 'd'.repeat(64) },
        content: {
          artifact_status: 'working',
          assertions: [
            {
              record_role: 'decision',
              actionability: { mode: 'human_review', requires_human_validation: true },
            },
          ],
        },
      },
    ],
  };
}

before(async () => {
  assert.ok(process.env.DATABASE_URL, 'Use a dedicated test database');
  process.env.KONNAXION_DECISION_WORKFLOW_CODE = workflowCode;
  process.env.KONNAXION_DECISION_LABEL = '1.11';
  process.env.KONNAXION_DECISION_TYPE = 'governance_decision';
  process.env.KONNAXION_DECISION_CATEGORY = 'request';
  process.env.KONNAXION_DECISION_SEVERITY = 'MODERATE';
  process.env.KRISTAL_ARTIFACT_LABEL = '1.11';

  app = await createApp();
  await app.listen(0, '127.0.0.1');
  base = await app.getUrl();
  db = app.get(Database);
  worker = app.get(OutboxWorker);
  workflow = app.get(WorkflowService);

  const org = await db.organization.create({
    data: {
      slug: `ik-${randomUUID()}`,
      display_name: 'IK qualification',
      status: 'active',
      timezone: 'UTC',
      default_locale: 'en-CA',
    },
  });
  tenant = org.id;

  const adminCtx: ExecutionContext = {
    organizationId: tenant,
    actorUserId: null,
    actorType: 'system',
    permissions: ['*'],
    roleIds: [],
    correlationId: randomUUID(),
    source: 'api',
  };
  await db.$transaction((tx) =>
    workflow.publish(
      adminCtx,
      workflowCode,
      {
        rules: [
          {
            id: 'konnaxion-decision',
            enabled: true,
            match: {
              source: 'API',
              type: 'governance_decision',
              category: 'request',
            },
            actions: [
              {
                type: 'CREATE_CASE',
                input: {
                  title: '$signal.title',
                  description: '$signal.description',
                  label: '$signal.label',
                  severity: '$signal.severity',
                },
              },
              {
                type: 'CREATE_TASK',
                input: {
                  title: '$signal.title',
                  description: 'Execute governed Konnaxion decision',
                  type: 'governance_execution',
                  category: 'request',
                  label: '$signal.label',
                  severity: '$signal.severity',
                  case_id: '$case',
                },
              },
            ],
          },
        ],
      },
      tx,
    ),
  );

  bearer = randomUUID();
  await db.apiToken.create({
    data: {
      organization_id: tenant,
      token_hash: tokenHash(bearer),
      name: 'konnaxion-ik-qualification',
      scopes: [
        'signals:write',
        'signals:read',
        'workflows:execute',
        'work:write',
        'work:read',
        'work:comment',
      ],
    },
  });
});

after(async () => {
  try {
    if (db && tenant) {
      // Intake-only fixtures must not leak work into the next integration suite.
      await db.outboxMessage.deleteMany({
        where: { organization_id: tenant, status: { in: ['PENDING', 'PROCESSING'] } },
      });
    }
  } finally {
    restore('KONNAXION_DECISION_WORKFLOW_CODE', previousEnv.workflow);
    restore('KONNAXION_DECISION_LABEL', previousEnv.label);
    restore('KONNAXION_DECISION_TYPE', previousEnv.type);
    restore('KONNAXION_DECISION_CATEGORY', previousEnv.category);
    restore('KONNAXION_DECISION_SEVERITY', previousEnv.severity);
    restore('KRISTAL_ARTIFACT_LABEL', previousEnv.kristalLabel);
    if (app) await app.close();
  }
});

test('Konnaxion decision admission creates one Signal and worker creates one Case/Task with replay safety', async () => {
  const key = `decision:5201:r1:orgo:${tenant}:default:execute:v1`;
  const firstEnvelope = envelope(key);
  const first = await postIk(firstEnvelope, key);
  assert.equal(first.status, 201, JSON.stringify(first));
  assert.equal(first.data.status, 'accepted');
  const signalId = first.data.data.signal_id as string;
  assert.ok(signalId);

  const replayEnvelope = { ...firstEnvelope, id: randomUUID(), time: new Date().toISOString() };
  const replay = await postIk(replayEnvelope, key);
  assert.equal(replay.status, 201, JSON.stringify(replay));
  assert.deepEqual(replay.data, first.data);
  assert.equal(await db.signal.count({ where: { organization_id: tenant } }), 1);

  const conflict = await postIk(envelope(key, '2'), key);
  assert.equal(conflict.status, 409, JSON.stringify(conflict));
  assert.equal(conflict.error.code, 'IK_IDEMPOTENCY_CONFLICT');
  assert.equal(await db.signal.count({ where: { organization_id: tenant } }), 1);

  assert.equal(await worker.tick(), true);
  const signal = await db.signal.findUniqueOrThrow({ where: { id: signalId } });
  assert.equal(signal.status, 'PROCESSED');
  assert.ok(signal.case_id);
  assert.equal(
    await db.case.count({ where: { organization_id: tenant, id: signal.case_id! } }),
    1,
  );
  assert.equal(
    await db.task.count({ where: { organization_id: tenant, case_id: signal.case_id! } }),
    1,
  );
  assert.equal(
    await db.workflowInstance.count({ where: { organization_id: tenant, signal_id: signalId } }),
    1,
  );
});


test('Kristal artifact.ready/2.0.0 becomes one local Signal without transferring execution authority', async () => {
  const key = `kristal:build-42:${tenant}`;
  const firstEnvelope = artifactReadyEnvelope(key);
  const first = await postIk(firstEnvelope, key);
  assert.equal(first.status, 201, JSON.stringify(first));
  assert.equal(first.data.status, 'accepted');
  const signalId = first.data.data.signal_id as string;
  const signal = await db.signal.findUniqueOrThrow({ where: { id: signalId } });
  assert.equal(signal.type, 'kristal_artifact_ready');
  assert.equal((signal.payload as any).kristal_standard, '6.0.0');
  assert.equal((signal.payload as any).stage, 'kristal-state');
  assert.equal((signal.payload as any).artifact_refs[0].content.assertions[0].actionability.mode, 'human_review');
  assert.deepEqual((signal.payload as any).record_roles, ['decision']);
  assert.deepEqual((signal.payload as any).actionability_modes, ['human_review']);
  assert.equal((signal.payload as any).human_validation_required, true);
  assert.equal(signal.case_id, null);

  const replay = await postIk({ ...firstEnvelope, id: randomUUID(), time: new Date().toISOString() }, key);
  assert.equal(replay.status, 201, JSON.stringify(replay));
  assert.deepEqual(replay.data, first.data);
  assert.equal(
    await db.signal.count({ where: { organization_id: tenant, type: 'kristal_artifact_ready' } }),
    1,
  );
});


test('Kor work status command records one task checkpoint with replay safety', async () => {
  const create = await fetch(`${base}/api/v3/tasks`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${bearer}`,
      'Idempotency-Key': randomUUID(),
    },
    body: JSON.stringify({
      title: 'Konvergence E2E task',
      description: 'Task used to qualify Kor -> Orgo.',
      type: 'konvergence_seed',
      category: 'request',
      label: '1.11',
      visibility: 'INTERNAL',
      metadata: { source_case_id: 'CASE-DANCE-RED-001', synthetic: true },
    }),
  });
  const created = await create.json() as any;
  assert.equal(create.status, 201, JSON.stringify(created));
  const taskId = created.data.task_id as string;

  const key = `kor:work-status:${taskId}:konvergence-e2e`;
  const firstEnvelope = korWorkStatusEnvelope(key, taskId);
  const first = await postIk(firstEnvelope, key);
  assert.equal(first.status, 201, JSON.stringify(first));
  assert.equal(first.data.status, 'succeeded');
  assert.equal(first.data.data.task_id, taskId);

  const comments = await db.taskComment.findMany({ where: { task_id: taskId } });
  assert.equal(comments.length, 1);
  assert.match(comments[0].body, /Checkpoint submitted from Kor/);

  const replay = await postIk({ ...firstEnvelope, id: randomUUID(), time: new Date().toISOString() }, key);
  assert.equal(replay.status, 201, JSON.stringify(replay));
  assert.deepEqual(replay.data, first.data);
  assert.equal(await db.taskComment.count({ where: { task_id: taskId } }), 1);

  const conflict = await postIk(korWorkStatusEnvelope(key, taskId, 'Different semantic report.'), key);
  assert.equal(conflict.status, 409, JSON.stringify(conflict));
  assert.equal(conflict.error.code, 'IK_IDEMPOTENCY_CONFLICT');
  assert.equal(await db.taskComment.count({ where: { task_id: taskId } }), 1);
});

test('receipt lookup is read-only and waits for irreversible local work', async () => {
  const key = `decision:5201:r2:orgo:${tenant}:default:execute:v1`;
  const input = envelope(key, '2');
  const { data: accepted } = await postIk(input, key);
  const id = accepted.data.signal_id as string;
  const read = async (acceptanceId = accepted.id, world = 'main') => {
    const response = await fetch(`${base}/api/v3/ik/receipts/${id}`, {
      headers: { Authorization: `Bearer ${bearer}`, 'Idempotency-Key': key,
        'X-IK-Acceptance-ID': acceptanceId, 'X-Orgo-World-Key': world },
    });
    return { http: response.status, body: (await response.json() as any).data };
  };
  assert.equal((await read(randomUUID())).http, 404);
  assert.equal((await read(accepted.id, 'other')).http, 404);
  assert.deepEqual((await read()).body, accepted);
  assert.equal(await worker.tick(), true);
  assert.deepEqual((await read()).body, accepted);
  const work = app.get(WorkService);
  const ctx: ExecutionContext = { organizationId: tenant, actorUserId: null,
    actorType: 'system', permissions: ['*'], roleIds: [], correlationId: randomUUID(), source: 'api' };
  await db.$transaction(async (tx) => {
    const link = await tx.signalTask.findFirstOrThrow({where: {signal_id: id, organization_id: tenant}});
    const task = await work.getTask(ctx, link.task_id, tx);
    const started = await work.changeTaskStatus(ctx, task.id, 'IN_PROGRESS', task.revision, tx);
    await work.changeTaskStatus(ctx, task.id, 'COMPLETED', started.revision, tx);
    const parent = await work.getCase(ctx, task.case_id!, tx);
    await work.changeCaseStatus(ctx, parent.id, 'archived', parent.revision, tx);
  });
  const final = (await read()).body;
  assert.equal(final.status, 'succeeded');
  assert.equal(final.data.acceptance_id, accepted.id);
  assert.equal(final.interaction_id, input.id);
  assert.deepEqual((await read()).body, final);
  assert.deepEqual((await postIk(input, key)).data, accepted);
});

test('parallel sources share one target without duplicating old or new intents', async () => {
  const scoped = (world: string, revision: string) => {
    const keys = decisionRouteKeys(world, '3', '5201', revision, tenant, 'main');
    const seed = envelope(keys.key!, revision);
    const source = { system: 'konnaxion', world, release: '3' };
    return { ...seed, source, target: {...seed.target, world: 'main'},
      artifact_refs: seed.artifact_refs.map(ref => ({...ref, owner: source})),
      correlation_id: keys.key!.replace(/:/g, '.') };
  };
  const a = scoped('alpha', '3'), b = scoped('beta', '3');
  const replies = await Promise.all([a, b, a, b].map(env => postIk(env, env.idempotency_key)));
  assert.deepEqual(replies.map(reply => reply.status), [201, 201, 201, 201]);
  assert.deepEqual(replies[0].data, replies[2].data);
  assert.deepEqual(replies[1].data, replies[3].data);
  assert.notEqual(replies[0].data.data.signal_id, replies[1].data.data.signal_id);
  const changed = {...a, data: {...a.data, execution_scope: {changed: true}}};
  assert.equal((await postIk(changed, changed.idempotency_key)).status, 409);
  const legacy = (env: typeof a) => ({...env,
    idempotency_key: `decision:5201:r${env.data.decision_revision}:orgo:${tenant}:main:execute:v1`,
    correlation_id: 'decision:5201'});
  const older = legacy(a);
  assert.equal((await postIk(older, older.idempotency_key)).status, 409);
  const c = scoped('alpha', '4'), d = legacy(c);
  assert.equal((await postIk(d, d.idempotency_key)).status, 201);
  assert.equal((await postIk(c, c.idempotency_key)).status, 409);
  const e = scoped('beta', '4');
  assert.equal((await postIk(e, e.idempotency_key)).status, 201);
});
