// Disposable socket regression: no .env, no external database, no business data.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { readdir, readFile } from 'node:fs/promises';
import path from 'node:path';
import { PGlite } from '@electric-sql/pglite';
import { PGLiteSocketServer } from '@electric-sql/pglite-socket';
import { PrismaClient } from '@prisma/client';
import { localPgliteUrl } from './koali-pglite-profile.mjs';

const root = path.resolve(import.meta.dirname, '..');
const port = 55433;
const marker = randomUUID();
const ids = [randomUUID(), randomUUID()];
const clients = [];
let db, server, stage = 'setup';
// Safe diagnostics: no raw messages, SQL, connection strings or stack traces.
function failureFacts(error) {
  const kinds = new Set(['Error', 'TypeError', 'RangeError', 'AssertionError', 'PrismaClientKnownRequestError', 'PrismaClientUnknownRequestError', 'PrismaClientInitializationError', 'PrismaClientValidationError', 'PrismaClientRustPanicError']);
  const codes = new Set(['EADDRINUSE', 'EACCES', 'EPERM', 'EADDRNOTAVAIL', 'ECONNREFUSED', 'ECONNRESET', 'ETIMEDOUT', 'EPIPE', 'ERR_ASSERTION']);
  const code = error?.code;
  return {
    failure_kind: kinds.has(error?.name) ? error.name : 'UnknownError',
    prisma_code: typeof code === 'string' && /^P\d{4}$/.test(code) ? code : undefined,
    system_code: codes.has(code) ? code : undefined,
  };
}
function fail(reason, error) {
  process.exitCode = 1;
  console.error(JSON.stringify({ result: 'FAIL', stage, reason, ...failureFacts(error) }));
}
const deadline = setTimeout(() => {
  console.error(JSON.stringify({ result: 'FAIL', stage, reason: 'timeout' }));
  process.exit(1);
}, 180_000);
try {
  db = await PGlite.create();
  const migrations = path.join(root, 'apps/api/prisma/migrations');
  for (const name of (await readdir(migrations)).sort()) {
    if (!/^\d/.test(name)) continue;
    await db.exec(await readFile(path.join(migrations, name, 'migration.sql'), 'utf8'));
  }
  await db.exec('CREATE TABLE public.koali_socket_probe (marker text NOT NULL)');
  await db.query('INSERT INTO public.koali_socket_probe VALUES ($1)', [marker]);
  stage = 'socket_construct';
  server = new PGLiteSocketServer({ db, host: '127.0.0.1', port, maxConnections: 16 });
  stage = 'socket_event_registration';
  // PGLiteSocketServer is an EventTarget, not a Node EventEmitter.
  if (typeof server.addEventListener !== 'function') throw new TypeError('Unsupported socket event API');
  server.addEventListener('error', event => fail('socket_error', event.detail ?? event.error));
  stage = 'socket_start';
  await server.start();
  if (process.exitCode) throw new Error('Socket startup reported an error');
  stage = 'prisma_clients';
  const datasourceUrl = localPgliteUrl(port);
  clients.push(new PrismaClient({ datasourceUrl }));
  clients.push(new PrismaClient({ datasourceUrl }));
  stage = 'identity';
  // Verify both clients reach the newly created disposable database before any write.
  for (const client of clients) {
    const rows = await client.$queryRaw`SELECT marker FROM public.koali_socket_probe`;
    assert.equal(rows.length, 1);
    assert.equal(rows[0].marker, marker);
  }
  stage = 'parallel_heartbeat_readiness';
  const started = new Date();
  for (let round = 0; round < 40; round++) {
    const now = new Date();
    const result = await Promise.allSettled([
      clients[0].workerHeartbeat.upsert({
        where: { id: ids[0] },
        create: { id: ids[0], started_at: started, last_seen_at: now, processed: 1 },
        update: { last_seen_at: now, processed: { increment: 1 } },
      }),
      clients[1].$queryRaw`SELECT ${round}::int AS observed`,
    ]);
    for (const outcome of result) if (outcome.status === 'rejected') throw outcome.reason;
    assert.equal(result[0].value.processed, round + 1);
    assert.equal(result[1].value[0].observed, round);
  }
  stage = 'parallel_transactions';
  // Same two distinct pools, actual transactions, independent heartbeat rows.
  for (let round = 0; round < 10; round++) {
    const outcomes = await Promise.allSettled(clients.map((client, i) =>
      client.$transaction(async tx => {
        const row = await tx.workerHeartbeat.upsert({
          where: { id: ids[i] },
          create: { id: ids[i], started_at: started, last_seen_at: new Date(), processed: 1 },
          update: { processed: { increment: 1 } },
        });
        const found = await tx.workerHeartbeat.findUnique({ where: { id: ids[i] } });
        assert.equal(found.processed, row.processed);
        return row.processed;
      }, { timeout: 15000, maxWait: 10000 })
    ));
    for (const outcome of outcomes) if (outcome.status === 'rejected') throw outcome.reason;
    assert.equal(outcomes[0].value, 41 + round);
    assert.equal(outcomes[1].value, 1 + round);
  }
  stage = 'verify';
  const rows = await db.query('SELECT id, processed FROM public.worker_heartbeats ORDER BY id');
  assert.equal(rows.rows.length, 2);
  assert.equal(rows.rows.find(r => r.id === ids[0]).processed, 50);
  assert.equal(rows.rows.find(r => r.id === ids[1]).processed, 10);
} catch (error) {
  fail('exception', error);
} finally {
  stage = 'cleanup_clients';
  const cleanup = await Promise.allSettled(clients.map(c => c.$disconnect()));
  for (const result of cleanup) if (result.status === 'rejected') fail('cleanup', result.reason);
  stage = 'cleanup_socket';
  try { if (server) await server.stop(); } catch (error) { fail('cleanup', error); }
  stage = 'cleanup_database';
  try { if (db) await db.close(); } catch (error) { fail('cleanup', error); }
  clearTimeout(deadline);
}
if (!process.exitCode) console.log(JSON.stringify({ result: 'PASS', clients: 2, heartbeat_readiness_rounds: 40, transaction_rounds: 10, disposable: true }));
else console.error('Disposable socket validation failed; do not qualify the runtime.');
