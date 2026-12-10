import { test } from 'node:test';
import assert from 'node:assert/strict';
import { failureFacts } from '../../src/orgo/platform/failure-facts';

test('retains only allowlisted Prisma and SQLSTATE information', () => {
  assert.deepEqual(failureFacts({ name: 'PrismaClientKnownRequestError', code: 'P2010', message: 'secret', meta: { code: '25P02', message: 'private query' }, stack: 'credentials' }), { failure_kind: 'PrismaClientKnownRequestError', prisma_code: 'P2010', sqlstate: '25P02' });
});
test('does not publish arbitrary fields or metadata', () => {
  assert.deepEqual(failureFacts({ name: 'private user', code: 'secret-token', meta: { code: 'P2010' } }), { failure_kind: 'unknown' });
  assert.deepEqual(failureFacts({ name: 'PrismaClientKnownRequestError', code: 'P2010', meta: { code: 'secret-token' } }), { failure_kind: 'PrismaClientKnownRequestError', prisma_code: 'P2010' });
  assert.deepEqual(failureFacts('private error text'), { failure_kind: 'unknown' });
});
test('retains initialization and transport codes', () => {
  assert.deepEqual(failureFacts({ name: 'PrismaClientInitializationError', errorCode: 'P1001' }), { failure_kind: 'PrismaClientInitializationError', prisma_code: 'P1001' });
  assert.deepEqual(failureFacts({ name: 'Error', code: 'ECONNRESET' }), { failure_kind: 'Error', transport_code: 'ECONNRESET' });
});
