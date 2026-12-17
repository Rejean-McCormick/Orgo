// Candidate fixture only. No dependency on NestJS or Prisma.
import { createPublicKey, randomUUID, verify } from 'node:crypto';
import { readFileSync, lstatSync } from 'node:fs';
import { isAbsolute } from 'node:path';
import { performance } from 'node:perf_hooks';
export type Purpose4B = 'api'|'worker'|'migrate'|'seed';
export const MODE = 'protected-postgres-fixture';
export const AUDIENCE = 'orgo.protected-admission/v1';
export const PROTECTED_PREFIX = 'ORGO_PROTECTED_';
export class ProtectedDenied extends Error { constructor(){super('Protected fixture admission denied');this.name='ProtectedDenied';} }
export function demand(x:unknown): asserts x { if(!x) throw new ProtectedDenied(); }
type Dict = Record<string,unknown>;
function record(x:unknown): Dict { demand(x!==null && typeof x==='object' && !Array.isArray(x)); return x as Dict; }
function exact(d:Dict, keys:string[]) { demand(Object.keys(d).sort().join(',')===keys.sort().join(',')); }
const integer=(x:unknown)=>typeof x==='number'&&Number.isSafeInteger(x)&&x>0;
const hex=(x:unknown)=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const id=(x:unknown)=>typeof x==='string'&&/^[a-f0-9]{32}$/.test(x);
export type Binding4B = {audience:string;purpose:Purpose4B; instance:string;generation:number;epoch:number;role:string;roleOid:string;database:string;databaseOid:string;cluster:string;marker:string;policy:string;launch:string;operation:string};
export type Challenge4B = Binding4B & {nonce:string;phase:'check'|'consume'};
export type Config4B = {binding:Binding4B;endpoint:string;publicKey:string;keyId:string;token:string;password:string;port:number};
export function requested(env:NodeJS.ProcessEnv=process.env):boolean {
 return env.ORGO_ADMISSION_PROFILE==='protected-postgres' || env.ORGO_ADMISSION_PROFILE===MODE || Object.keys(env).some(k=>k.startsWith(PROTECTED_PREFIX));
}
export function parseConfig(raw:unknown,purpose:Purpose4B):Config4B{
 const c=record(raw); exact(c,['binding','endpoint','publicKey','keyId','token','password','port']);
 const b=record(c.binding);exact(b,['audience','purpose','instance','generation','epoch','role','roleOid','database','databaseOid','cluster','marker','policy','launch','operation']);
 demand(b.audience===AUDIENCE&&b.purpose===purpose&&id(b.instance)&&integer(b.generation)&&integer(b.epoch)&&id(b.launch)&&hex(b.policy));
 demand(b.role==='fixture_'+(purpose==='migrate'?'migrate':purpose)&&b.database==='fixture_source');
 demand([b.roleOid,b.databaseOid].every(x=>typeof x==='string'&&/^[1-9][0-9]{0,9}$/.test(x))&&typeof b.cluster==='string'&&/^[0-9]{10,24}$/.test(b.cluster)&&typeof b.marker==='string'&&/^ops09-[a-f0-9]{32}$/.test(b.marker));
 demand((purpose==='api'||purpose==='worker')?b.operation==='':id(b.operation));
 demand(hex(c.token)&&hex(c.password)&&integer(c.port)&&Number(c.port)<65536&&id(c.keyId));
 demand(typeof c.publicKey==='string'&&c.publicKey.length<512&&createPublicKey(c.publicKey).asymmetricKeyType==='ed25519');
 demand(typeof c.endpoint==='string');const u=new URL(c.endpoint);
 demand(u.protocol==='http:'&&u.hostname==='127.0.0.1'&&u.port&&u.pathname==='/decision'&&!u.search&&!u.hash&&!u.username&&!u.password);
 return Object.freeze({...c,binding:Object.freeze({...b})}) as unknown as Config4B;
}
export function loadConfig(purpose:Purpose4B,env:NodeJS.ProcessEnv=process.env):Config4B {
 demand(env.ORGO_ADMISSION_PROFILE===MODE&&env.NODE_ENV==='test');
 demand(Object.keys(env).filter(k=>k.startsWith('ORGO_ADMISSION_')).join(',')==='ORGO_ADMISSION_PROFILE');
 demand(Object.keys(env).filter(k=>k.startsWith(PROTECTED_PREFIX)).join(',')==='ORGO_PROTECTED_CONFIG');
 demand(!Object.keys(env).some(k=>/^(DATABASE_URL|DIRECT_URL|SHADOW_DATABASE_URL|RESTORE_DATABASE_URL|PG[A-Z_]+|NODE_OPTIONS|SMTP_.*|ORGO_LOCAL_AUTO_LOGIN)$/i.test(k)));
 const f=env.ORGO_PROTECTED_CONFIG;demand(f&&isAbsolute(f));
 const s=lstatSync(f); demand(s.isFile()&&!s.isSymbolicLink()&&s.size<=8192);
 return parseConfig(JSON.parse(readFileSync(f,'utf8')),purpose);
}
export function dsn(c:Config4B):string{
 const b=c.binding;
 return 'postgresql://'+encodeURIComponent(b.role)+':'+encodeURIComponent(c.password)+'@127.0.0.1:'+c.port+'/'+b.database+'?connection_limit=2&connect_timeout=5&pool_timeout=5';
}
export type RuntimeDecision = 'ACTIVE'|'DRAINING';
function verifyObservation(raw:unknown,r:Challenge4B,c:Config4B,now:number,last:number,allowDrain=false):{number:number;state:RuntimeDecision|'MAINTENANCE'}{
 const env=record(raw);exact(env,['body','signature']);
 demand(typeof env.body==='string'&&env.body.length<=12000&&/^[A-Za-z0-9_-]+$/.test(env.body)&&typeof env.signature==='string'&&/^[A-Za-z0-9_-]{86}$/.test(env.signature));
 const bytes=Buffer.from(env.body,'base64url');demand(verify(null,bytes,createPublicKey(c.publicKey),Buffer.from(env.signature,'base64url')));
 const d=record(JSON.parse(bytes.toString('utf8')));
 exact(d,[...Object.keys(r),'keyId','issued','expires','number','state','anchored','pending','predecessorFenced','approvalConsumed','sqlGranted','quarantine','operationConsumed']);
 for(const k of Object.keys(r))demand(d[k]===r[k as keyof Challenge4B]);
 demand(d.keyId===c.keyId&&integer(d.number)&&Number(d.number)>last&&integer(d.issued)&&integer(d.expires));
 demand(Number(d.issued)<=now&&now<Number(d.expires)&&now-Number(d.issued)<=4000&&Number(d.expires)-Number(d.issued)<=4000);
 const maintenance=r.purpose==='migrate'||r.purpose==='seed';
 demand((d.state===(maintenance?'MAINTENANCE':'ACTIVE')||(!maintenance&&allowDrain&&r.phase==='check'&&d.state==='DRAINING'))&&d.anchored===true&&d.pending===false&&d.predecessorFenced===true&&d.approvalConsumed===true&&d.sqlGranted===true&&d.quarantine===false&&d.operationConsumed===(r.phase==='consume'));
 return {number:Number(d.number),state:d.state as RuntimeDecision|'MAINTENANCE'};
}
export function verifyDecision(raw:unknown,r:Challenge4B,c:Config4B,now:number,last:number):number{
 return verifyObservation(raw,r,c,now,last).number;
}
export async function transport(c:Config4B,r:Challenge4B):Promise<unknown>{
 const res=await fetch(c.endpoint,{method:'POST',headers:{'content-type':'application/json','authorization':'Bearer '+c.token},body:JSON.stringify(r),redirect:'error',signal:AbortSignal.timeout(1800)});
 demand(res.status===200&&res.body);
 const reader=res.body.getReader();let size=0;const chunks:Uint8Array[]=[];
 try{while(true){const x=await reader.read();if(x.done)break;size+=x.value.length;demand(size<=16000);chunks.push(x.value);}}
 finally{await reader.cancel().catch(()=>{});}
 return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}
export class ProtectedGate{
 private closed=false;private last=0;private serial:Promise<void>=Promise.resolve();private consumed=false;private activeSeen=false;private draining=false;
 private wall=Date.now();private mono=performance.now();
 readonly config:Config4B;
 private ask:(c:Config4B,r:Challenge4B)=>Promise<unknown>;
 constructor(c:Config4B,ask=transport){this.config=c;this.ask=ask;}
 close(){this.closed=true;}
 check(phase:'check'|'consume'='check'):Promise<void>{return this.enqueue(phase,false).then(()=>{});}
 observe():Promise<RuntimeDecision>{if(!['api','worker'].includes(this.config.binding.purpose)){this.close();return Promise.reject(new ProtectedDenied());}return this.enqueue('check',true) as Promise<RuntimeDecision>;}
 private enqueue(phase:'check'|'consume',allowDrain:boolean):Promise<RuntimeDecision|'MAINTENANCE'>{
  const action=this.serial.then(async()=>{
   try{
    demand(!this.closed&&!this.consumed);
    demand(phase==='check'||['migrate','seed'].includes(this.config.binding.purpose));
    demand(Math.abs((Date.now()-this.wall)-(performance.now()-this.mono))<1000);
    const r:Challenge4B={...this.config.binding,nonce:randomUUID(),phase};
    const d=verifyObservation(await this.ask(this.config,r),r,this.config,Date.now(),this.last,allowDrain&&this.activeSeen);
    demand(!this.draining||d.state==='DRAINING');
    if(d.state==='ACTIVE')this.activeSeen=true;
    if(d.state==='DRAINING')this.draining=true;
    this.last=d.number;
    demand(!this.closed&&Math.abs((Date.now()-this.wall)-(performance.now()-this.mono))<1000);
    if(phase==='consume')this.consumed=true;
    return d.state;
   }catch{this.closed=true;throw new ProtectedDenied();}
  });
  this.serial=action.then(()=>{},()=>{});return action;
 }
}
