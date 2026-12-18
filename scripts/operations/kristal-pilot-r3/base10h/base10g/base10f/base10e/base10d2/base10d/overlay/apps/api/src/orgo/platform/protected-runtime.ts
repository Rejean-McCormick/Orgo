import { drain, DrainClosing } from './drain';
import { ProtectedGate, loadConfig, dsn, demand, requested, Purpose4B, ProtectedDenied, MODE } from './protected-protocol';
import type { PrismaClient } from '@prisma/client';
let gate:ProtectedGate|undefined;
let initialized=false;
let maintenanceConsumed:Purpose4B|undefined;
let configPath:string|undefined;
export function protectedRequested(){return !!gate||requested();}
export function protectedEvent(event:string,stage:string){console.log(JSON.stringify({event,stage}));}
export function closeProtected(){gate?.close();if(drain.enabled)drain.fail();}
export async function protectedIdentity(db:PrismaClient){
 demand(gate);
 const b=gate.config.binding;
 const x=await db.$queryRaw<{session_role:string;role:string;role_oid:string;database:string;database_oid:string;cluster:string;marker:string;version:string;safe:boolean;owner:boolean;connected:boolean;two_pc:string}[]>`
 SELECT session_user::text AS session_role,current_user::text AS role,r.oid::text AS role_oid,
 d.datname::text AS database,d.oid::text AS database_oid,
 (SELECT system_identifier::text FROM pg_catalog.pg_control_system()) AS cluster,
 pg_catalog.shobj_description(d.oid,'pg_database') AS marker,
 current_setting('server_version_num') AS version,
 current_setting('max_prepared_transactions') AS two_pc,
 d.datdba=r.oid AS owner,has_database_privilege(r.oid,d.oid,'CONNECT') AS connected,
 (NOT r.rolsuper AND NOT r.rolcreatedb AND NOT r.rolcreaterole AND NOT r.rolreplication AND NOT r.rolbypassrls AND NOT r.rolinherit
 AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member=r.oid)
 AND (r.rolname='fixture_migrate' OR NOT EXISTS (SELECT 1 FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relowner=r.oid))) AS safe
 FROM pg_catalog.pg_database d,pg_catalog.pg_roles r WHERE d.datname=current_database() AND r.rolname=current_user`;
 const a=x[0];demand(x.length===1&&a.session_role===b.role&&a.role===b.role&&a.role_oid===b.roleOid&&a.database===b.database&&a.database_oid===b.databaseOid&&a.cluster===b.cluster&&a.marker===b.marker&&Math.floor(Number(a.version)/10000)===16&&a.two_pc==='0'&&a.safe&&a.connected&&a.owner===(b.purpose==='migrate'));
}
export async function initializeProtected(purpose:Purpose4B){
 let stage='configuration';
 try{
  demand(!gate&&!initialized);
  gate=new ProtectedGate(loadConfig(purpose));configPath=process.env.ORGO_PROTECTED_CONFIG;
  stage='logical';await gate.check();
  stage='sql';const url=dsn(gate.config);
  const {PrismaClient}=await import('@prisma/client');
  const db=new PrismaClient({datasources:{db:{url}}});
  try { await protectedIdentity(db); } finally { await db.$disconnect(); }
  stage='recheck';await gate.check();
  // Only this purpose's DSN, never any inherited URL.
  process.env.DATABASE_URL=url;initialized=true;
  protectedEvent('orgo.protected.probe_ok',purpose);
 }catch{closeProtected();protectedEvent('orgo.protected.denied',stage);throw new ProtectedDenied();}
}
function runtimeGate(purpose?:Purpose4B){
 demand(initialized&&gate&&(!purpose||purpose===gate.config.binding.purpose));
 demand(process.env.ORGO_ADMISSION_PROFILE===MODE&&process.env.ORGO_PROTECTED_CONFIG===configPath&&process.env.DATABASE_URL===dsn(gate.config));
 return gate;
}
// Only an already running, identity-verified API or Worker can observe DRAINING.
export async function protectedObserve(purpose?:Purpose4B){
 try{
  demand(drain.enabled&&drain.state!=='UNCERTAIN');
  const current=runtimeGate(purpose);
  demand(current.config.binding.purpose==='api'||current.config.binding.purpose==='worker');
  const state=await current.observe();
  if(state==='DRAINING')drain.begin();
  demand(drain.outcome()!==false);
  return state;
 }catch{closeProtected();protectedEvent('orgo.protected.denied','runtime');throw new ProtectedDenied();}
}
export async function protectedRequire(purpose?:Purpose4B){
 try{
  runtimeGate(purpose);
  if(!drain.enabled){await runtimeGate(purpose).check();return;}
  const state=await protectedObserve();
  if(state==='DRAINING'&&!drain.hasPermit())throw new DrainClosing();
 }catch(error){
  if(error instanceof DrainClosing)throw error;
  closeProtected();protectedEvent('orgo.protected.denied','runtime');throw new ProtectedDenied();
 }
}
export async function consumeMaintenance(purpose:'migrate'|'seed'){
 await protectedRequire(purpose);demand(gate);await gate.check('consume');maintenanceConsumed=purpose;protectedEvent('orgo.protected.maintenance_consumed',purpose);
}

export function requireConsumedSeed(){ if(requested()) { demand(initialized&&maintenanceConsumed==='seed'&&gate?.config.binding.purpose==='seed'); maintenanceConsumed=undefined; } }
