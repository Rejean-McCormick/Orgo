import { DrainClosing, drain } from './drain';
import { failureFacts } from './failure-facts';
import { PrismaClient } from '@prisma/client';
import { AdmissionDenied, binding, fixtureGate, Gate, profile as legacyProfile, Purpose } from './admission';
import { protectedRequested, protectedRequire, protectedIdentity, protectedObserve, closeProtected } from './protected-runtime';
export function profile(): boolean { return protectedRequested() || legacyProfile(); }
let gate: Gate | undefined;
let started = false;
export function fixtureStage(stage: string, error?: unknown): void {
  if (process.env.ORGO_ADMISSION_PROFILE !== 'fixture-10b2') return;
  console.error(JSON.stringify(error === undefined ? {event:'orgo.fixture.startup_stage',stage} :
    {event:'orgo.fixture.startup_failure',stage,...failureFacts(error),...(error instanceof AdmissionDenied ? {failure_kind:'AdmissionDenied'} : {})}));
}
export { AdmissionDenied };
function refuse(): never { closeProtected(); gate?.close(); throw new AdmissionDenied(); }
export async function verifyIdentity(db: PrismaClient): Promise<void> {
  if (!profile()) return;
  if (protectedRequested()) { try { await protectedIdentity(db); return; } catch { refuse(); } }
  if (!gate) refuse();
  try {
    fixtureStage('database_identity');
    const b = gate.expected;
    const rows = await db.$queryRaw<{session_role:string; role:string; database:string; marker:string; cluster:string; version:string; safe:boolean}[]>`
      SELECT session_user::text AS session_role, current_user::text AS role, current_database()::text AS database,
      shobj_description(d.oid,'pg_database') AS marker, (SELECT system_identifier::text FROM pg_control_system()) AS cluster,
      current_setting('server_version_num') AS version,
      (NOT r.rolsuper AND NOT r.rolcreatedb AND NOT r.rolcreaterole AND NOT r.rolreplication AND NOT r.rolbypassrls AND d.datdba<>r.oid
       AND NOT EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member=r.oid)
       AND NOT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relowner=r.oid)) AS safe
      FROM pg_database d, pg_roles r WHERE d.datname=current_database() AND r.rolname=current_user`;
    const x = rows[0];
    if (rows.length !== 1 || x.session_role !== b.role || x.role !== b.role || x.database !== b.database || x.marker !== b.marker || x.cluster !== b.cluster || Math.floor(Number(x.version)/10000) !== 16 || !x.safe) { fixtureStage('database_identity_mismatch'); refuse(); }
  } catch (error) { fixtureStage('database_identity',error); refuse(); }
}
export async function startAdmission(purpose: Purpose): Promise<void> {
  if (!profile()) return;
  if (protectedRequested()) { try { await protectedRequire(purpose); return; } catch { refuse(); } }
  let stage = 'admission_config';
  try {
    fixtureStage(stage);
    if (gate && gate.expected.purpose !== purpose) refuse();
    gate ??= fixtureGate(purpose);
    await gate.check();
    stage='admission_signed'; fixtureStage(stage);
    if (!started) {
      if (process.env.NODE_ENV !== 'test') refuse();
      const b = binding(purpose);
      stage='admission_url'; fixtureStage(stage);
      const url = new URL(process.env.DATABASE_URL ?? '');
      if (url.protocol !== 'postgresql:' || url.hostname !== '127.0.0.1' || !url.port || url.pathname !== '/fixture_source' || url.username !== b.role || !/^[a-f0-9]{64}$/.test(url.password) || [...url.searchParams.keys()].sort().join(',') !== 'connect_timeout,connection_limit,pool_timeout' || url.searchParams.get('connection_limit') !== '2' || url.searchParams.get('connect_timeout') !== '5' || url.searchParams.get('pool_timeout') !== '5' || url.hash) refuse();
      // Only after signed logical admission; temporary read-only identity probe.
      stage='admission_sql'; fixtureStage(stage);
      const db = new PrismaClient({datasources:{db:{url:url.toString()}}});
      try { await verifyIdentity(db); } finally { await db.$disconnect(); }
      stage='admission_sql_ok'; fixtureStage(stage);
      stage='admission_recheck'; fixtureStage(stage);
      await gate.check();
      started = true;
      console.log(JSON.stringify({event:'orgo.admission.probe_ok',purpose}));
    }
  } catch (error) { fixtureStage(stage,error); refuse(); }
}
export async function requireAdmission(): Promise<void> {
  if (!profile()) return;
  if (protectedRequested()) { try { await protectedRequire(); return; } catch (e) { if(e instanceof DrainClosing)throw e; refuse(); } }
  if (!started || !gate) refuse();
  await gate.check();
}
export async function requireWorker(): Promise<void> {
  if (!profile()) return;
  if (protectedRequested()) { try { await protectedRequire('worker'); return; } catch (e) { if(e instanceof DrainClosing)throw e; refuse(); } }
  if (gate?.expected.purpose !== 'worker') refuse();
  await requireAdmission();
}
export async function denyFixtureProvider(): Promise<void> {
  await requireWorker();
  if (profile()) refuse(); // fixture never calls a real provider
}

// A claim is a new unit. A previously admitted tick is not carte blanche for new claims.
export async function permitWorkerClaim():Promise<boolean>{
 if(!drain.enabled){await requireWorker();return true;}
 try{return await protectedObserve('worker')==='ACTIVE'&&drain.isOpen();}
 catch{refuse();}
}
