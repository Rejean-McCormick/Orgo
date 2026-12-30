import { execFile, spawn } from 'node:child_process';
import { mkdtemp, readdir, readFile, rm, rmdir, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { promisify } from 'node:util';
import { PGlite } from '@electric-sql/pglite';
import { PGLiteSocketServer } from '@electric-sql/pglite-socket';
import { localPgliteUrl } from './koali-pglite-profile.mjs';

const root = path.resolve(import.meta.dirname, '..');
const apiPort = Number(process.env.KOALI_ORGO_BACKEND_PORT || process.env.PORT || 21115);
const webPort = Number(process.env.KOALI_ORGO_PORT || 21114);
const dbPort = Number(process.env.KOALI_ORGO_DB_PORT || 21116);
if (!Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535) throw new Error('Invalid Orgo API port');
if (!Number.isInteger(dbPort) || dbPort < 1 || dbPort > 65535) throw new Error('Invalid Orgo PGlite port');

if (!Number.isInteger(webPort) || webPort < 1 || webPort > 65535) throw new Error('Invalid Orgo web port');

const npm = process.platform === 'win32' ? 'npm.cmd' : 'npm';
const databaseUrl = localPgliteUrl(dbPort);
const env = {
  ...process.env,
  DATABASE_URL: databaseUrl,
  PORT: String(apiPort),
  ORGO_BIND_HOST: '127.0.0.1',
  ORGO_PUBLIC_URL: process.env.ORGO_PUBLIC_URL?.trim() || `http://127.0.0.1:${webPort}`,
  ORGO_LOCAL_AUTO_LOGIN: 'true',
  ORGO_KOALI_FAILURE_DIAGNOSTICS: '1',
  ORGO_ORGANIZATION: process.env.ORGO_ORGANIZATION || 'orgo',
  ORGO_ADMIN_EMAIL: process.env.ORGO_ADMIN_EMAIL || 'admin@example.test',
  ORGO_ADMIN_PASSWORD: process.env.ORGO_ADMIN_PASSWORD || 'koali-local-dev-admin-password-01',
  NEXT_TELEMETRY_DISABLED: '1',
};

function runNpm(args) {
  return new Promise((resolve, reject) => {
    const child = spawn(npm, args, { cwd: root, env, stdio: 'inherit', shell: process.platform === 'win32' });
    child.once('error', reject);
    child.once('exit', (code, signal) => {
      if (code === 0) resolve();
      else reject(new Error(`npm ${args.join(' ')} exited (${signal ?? code ?? 'unknown'})`));
    });
  });
}

async function hasCurrentPrismaClient() {
  const apiRoot = path.join(root, 'apps', 'api');
  const apiRequire = createRequire(path.join(apiRoot, 'package.json'));
  const readJson = async file => JSON.parse(await readFile(file, 'utf8'));
  const normalized = text => text.replaceAll('\r\n', '\n').trimEnd();

  try {
    const clientRequire = createRequire(apiRequire.resolve('@prisma/client'));
    const generated = path.dirname(clientRequire.resolve('.prisma/client/default'));
    clientRequire.resolve('.prisma/client/index');
    const [installed, metadata, sourceSchema, generatedSchema] = await Promise.all([
      readJson(apiRequire.resolve('@prisma/client/package.json')),
      readJson(path.join(generated, 'package.json')),
      readFile(path.join(apiRoot, 'prisma', 'schema.prisma'), 'utf8'),
      readFile(path.join(generated, 'schema.prisma'), 'utf8'),
    ]);
    if (!installed.version || installed.version !== metadata.version) return false;
    if (normalized(sourceSchema) === normalized(generatedSchema)) return true;

    // Prisma formats its schema during generation. Compare a formatted copy to
    // preserve the owner schema and the generated client used by running apps.
    const cliPackage = apiRequire.resolve('prisma/package.json');
    const cli = await readJson(cliPackage);
    if (cli.version !== installed.version || !cli.bin?.prisma) return false;
    const directory = await mkdtemp(path.join(tmpdir(), 'orgo-prisma-schema-'));
    const schema = path.join(directory, 'schema.prisma');
    try {
      await writeFile(schema, sourceSchema, 'utf8');
      await promisify(execFile)(process.execPath, [
        path.resolve(path.dirname(cliPackage), cli.bin.prisma), 'format', '--schema', schema,
      ], { cwd: directory, env, timeout: 10000 });
      return normalized(await readFile(schema, 'utf8')) === normalized(generatedSchema);
    } finally {
      await rm(schema, { force: true });
      await rmdir(directory);
    }
  } catch {
    return false;
  }
}

if (await hasCurrentPrismaClient()) {
  console.log('[orgo:koali] Existing Prisma client matches the schema and package.');
} else {
  await runNpm(['run', 'db:generate']);
}

const db = await PGlite.create();
const migrations = path.join(root, 'apps', 'api', 'prisma', 'migrations');
for (const name of (await readdir(migrations)).sort()) {
  if (!/^\d/.test(name)) continue;
  await db.exec(await readFile(path.join(migrations, name, 'migration.sql'), 'utf8'));
}
const socket = new PGLiteSocketServer({ db, host: '127.0.0.1', port: dbPort, maxConnections: 16 });
await socket.start();
console.log(JSON.stringify({ event: 'orgo.koali.pglite.ready', port: dbPort }));

await runNpm(['run', 'db:seed']);

const children = [];
function start(label, args) {
  const child = spawn(npm, args, { cwd: root, env, stdio: 'inherit', shell: process.platform === 'win32' });
  children.push({ label, child });
  child.once('error', (error) => {
    console.error(`[orgo:koali] ${label} failed: ${error.message}`);
    void shutdown(1);
  });
  child.once('exit', (code, signal) => {
    if (stopping) return;
    console.error(`[orgo:koali] ${label} exited (${signal ?? code ?? 'unknown'})`);
    void shutdown(code === 0 ? 1 : (code ?? 1));
  });
}

let stopping = false;
async function shutdown(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const { child } of children) {
    if (child.exitCode == null && child.signalCode == null) {
      try { child.kill('SIGTERM'); } catch {}
    }
  }
  await Promise.all(children.map(({ child }) => new Promise((resolve) => {
    if (child.exitCode != null || child.signalCode != null) return resolve();
    const timer = setTimeout(resolve, 2500);
    child.once('exit', () => { clearTimeout(timer); resolve(); });
  })));
  try { await socket.stop(); } catch {}
  try { await db.close(); } catch {}
  process.exit(code);
}

process.once('SIGINT', () => void shutdown(0));
process.once('SIGTERM', () => void shutdown(0));
start('api', ['run', 'dev:api']);
start('worker', ['run', 'worker']);
