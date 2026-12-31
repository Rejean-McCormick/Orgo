// Node 24 standalone test, without a database or the NestJS runtime.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { decisionRouteKeys, distinctLegacyRoute, localExecutionOutcome } from '../../src/orgo/integrations/interaction-kernel/decision-delivery.ts';

test('scoped references agree with the Python producer and retain a common v1 lock', () => {
  const keys = (world, release = '3') => decisionRouteKeys(world, release, '7', '1', 'tenant', 'shared');
  const a = keys('alpha');
  assert.equal(a.key, 'decision:v2:33f2108a57b65935560b43c5677cb654a9c9595a2eb784a5dbad5e1f854b4912');
  assert.equal(a.legacy, 'konnaxion:decision:7:r1');
  for (const b of [keys('beta'), keys('alpha', '4')]) {
    assert.notEqual(a.key, b.key);
    assert.notEqual(a.scoped, b.scoped);
    assert.equal(a.legacy, b.legacy);
  }
  assert.equal(keys(null).scoped, null);
});

test('indeterminate legacy provenance blocks a new generation', () => {
  const same = { world: 'alpha', release: '3' };
  assert.equal(distinctLegacyRoute(null, same), false);
  assert.equal(distinctLegacyRoute({}, same), false);
  assert.equal(distinctLegacyRoute({source: same}, same), false);
  assert.equal(distinctLegacyRoute({source: {world: 'beta'}}, same), true);
});

const parent = { id: 'case', status: 'archived' };
const completed = { case_id: parent.id, status: 'COMPLETED' };
const workflow = (...types) => ({
  workflow_version_id: 'v1', status: 'completed', resolved_actions: types.map(type => ({ action: {type} })),
});
const standard = workflow('CREATE_CASE', 'CREATE_TASK');

test('local work can terminate only with matching, complete evidence', () => {
  assert.equal(localExecutionOutcome(standard, 'v1', [completed], parent, 1), 'succeeded');
  for (const status of ['FAILED', 'CANCELLED'])
    assert.equal(localExecutionOutcome(standard, 'v1', [{...completed, status}], parent, 1), 'failed');
  assert.equal(localExecutionOutcome(workflow('CREATE_TASK'), 'v1', [{...completed, case_id: null}], null, 0), 'succeeded');
});

test('pending, incomplete, reversible or external actions have no terminal projection', () => {
  for (const args of [
    [standard, 'v2', [completed], parent, 1],
    [standard, 'v1', [], parent, 1],
    [standard, 'v1', [completed], parent, 2],
    [standard, 'v1', [completed], {...parent, status: 'resolved'}, 1],
    [standard, 'v1', [{...completed, status: 'IN_PROGRESS'}], parent, 1],
    [standard, 'v1', [{...completed, case_id: 'other'}], parent, 1],
    [workflow('CREATE_CASE', 'CREATE_TASK', 'NOTIFY'), 'v1', [completed], parent, 1],
    [workflow('CREATE_CASE', 'CREATE_TASK', 'REQUEST_INTEGRATION'), 'v1', [completed], parent, 1],
  ]) assert.equal(localExecutionOutcome(...args), null);
});

const checkpoint = caseId => ({
  checkpoint: 'decision_accepted', epistemic_status: 'operational_effect_recorded',
  external_reference: caseId,
  summary: { kind: 'operational_effect', status: 'recorded', case_id: caseId },
});
const publication = {
  provider: 'konnaxion', operation: 'publish_impact', subject_type: 'case',
};
const withImpact = { ...workflow('CREATE_CASE', 'CREATE_TASK'), id: 'instance' };
withImpact.resolved_actions.push({
  ruleId: 'decision', actionIndex: 2,
  action: { type: 'REQUEST_INTEGRATION', input: { ...publication, subject_id: '$case', request: checkpoint('$case') } },
});
const impact = {
  ...publication, subject_id: parent.id, organization_id: 'org', correlation_id: 'correlation',
  idempotency_key: 'instance:decision:2', request_metadata: checkpoint(parent.id), status: 'SUCCEEDED',
  error: null, started_at: new Date(1000), completed_at: new Date(2000), external_reference: parent.id,
  receipt: { status: 'succeeded', external_reference: parent.id, data: { impact_publication_id: 12, replayed: false } },
};
const outcome = (operation, action = withImpact, task = completed, linkedCase = parent) =>
  localExecutionOutcome(action, 'v1', [task], linkedCase, 1, { organization: 'org', correlation: 'correlation', operation });

test('the completed decision and its exact published impact prove a terminal outcome together', () => {
  assert.equal(outcome(impact), 'succeeded');
  assert.equal(outcome(impact, withImpact, { ...completed, status: 'FAILED' }), 'failed');
  assert.equal(outcome(impact, withImpact, { ...completed, status: 'IN_PROGRESS' }), null);
  assert.equal(outcome(impact, withImpact, completed, { ...parent, status: 'open' }), null);
});

test('unrelated, pending or incomplete publications leave the decision accepted', () => {
  for (const change of [
    { organization_id: 'other' }, { correlation_id: 'other' }, { idempotency_key: 'other:decision:2' },
    { subject_id: 'other' }, { subject_type: 'task' }, { provider: 'other' }, { operation: 'other' },
    { request_metadata: checkpoint('other') }, { status: 'RUNNING' }, { error: 'FAILED' },
    { completed_at: null }, { completed_at: new Date(0) }, { external_reference: 'other' },
    { receipt: null }, { receipt: { ...impact.receipt, status: 'accepted' } },
    { receipt: { ...impact.receipt, external_reference: 'other' } },
    { receipt: { ...impact.receipt, data: { replayed: false } } },
  ]) assert.equal(outcome({ ...impact, ...change }), null);
  for (const change of [{ subject_id: 'other' }, { provider: 'other' }, { request: checkpoint('other') }]) {
    const other = structuredClone(withImpact);
    Object.assign(other.resolved_actions[2].action.input, change);
    assert.equal(outcome(impact, other), null);
  }
});
