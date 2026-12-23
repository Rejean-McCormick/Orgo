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
