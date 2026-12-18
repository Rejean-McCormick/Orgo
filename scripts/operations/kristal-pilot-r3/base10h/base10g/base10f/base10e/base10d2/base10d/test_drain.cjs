const assert=require('node:assert/strict'),{test}=require('node:test');
const {generateKeyPairSync,sign}=require('node:crypto');
const {DrainTracker,DrainClosing,runUnit,monitorDrain}=require(process.argv[2]);
const {ProtectedGate}=require(process.argv[3]);
const keys=generateKeyPairSync('ed25519');
function config(purpose='api'){return {binding:{audience:'orgo.protected-admission/v1',purpose,instance:'1'.repeat(32),generation:1,epoch:1,role:'fixture_'+purpose,roleOid:'12',database:'fixture_source',databaseOid:'34',cluster:'123456789012345',marker:'ops09-'+'2'.repeat(32),policy:'3'.repeat(64),launch:'4'.repeat(32),operation:purpose==='api'||purpose==='worker'?'':'5'.repeat(32)},endpoint:'http://127.0.0.1:12345/decision',publicKey:keys.publicKey.export({type:'spki',format:'pem'}),keyId:'6'.repeat(32),token:'7'.repeat(64),password:'8'.repeat(64),port:5432};}
function responder(purpose='api'){
 let state='ACTIVE',n=0,delta={},fail=false;
 const c=config(purpose),g=new ProtectedGate(c,async(c,r)=>{
  if(fail)throw Error('offline');
  const now=Date.now(),d={...r,keyId:c.keyId,issued:now-2,expires:now+2000,number:++n,state,anchored:true,pending:false,predecessorFenced:true,approvalConsumed:true,sqlGranted:true,quarantine:false,operationConsumed:r.phase==='consume',...delta};
  const buf=Buffer.from(JSON.stringify(d));return {body:buf.toString('base64url'),signature:sign(null,buf,keys.privateKey).toString('base64url')};
 });
 return {g,set:(s,d={})=>{state=s;delta=d;},offline:()=>{fail=true;}};
}
const armed=(notice=()=>{},now=()=>0,budget=25000)=>{const t=new DrainTracker(notice,now,budget);t.arm('api');return t;};
test('legacy disabled is inert',async()=>{const t=new DrainTracker();assert.equal(await runUnit(async()=>{},async()=>42,t),42);assert.equal(t.active,0);});
test('arm only once',()=>{assert.throws(()=>armed().arm('worker'));});
test('admission closes synchronously and one receipt',()=>{const events=[],t=armed((event,e)=>events.push([event,e]));const p=t.enter();t.begin();assert.equal(t.active,1);assert.throws(()=>t.enter(),DrainClosing);assert.equal(t.outcome(),undefined);t.leave(p);assert.equal(t.outcome(),true);assert.equal(t.receipt(true),true);assert.throws(()=>t.receipt(true));assert.equal(events[0][1].active,1);});
test('completion idempotent',()=>{const t=armed(),p=t.enter();t.leave(p);t.leave(p,true);assert.equal(t.state,'OPEN');assert.equal(t.active,0);});
test('abort uncertainty persists',()=>{const t=armed(),p=t.enter();t.begin();t.leave(p,true);t.begin();assert.equal(t.state,'UNCERTAIN');assert.equal(t.receipt(true),false);});
test('premature receipt refused',()=>{const t=armed();t.enter();t.begin();assert.equal(t.receipt(true),false);});
test('deadline never clean',()=>{let n=0;const t=armed(()=>{},()=>n,20),p=t.enter();t.begin();n=20;t.leave(p);assert.equal(t.outcome(),false);});
test('no drain without explicit decision',()=>{const t=armed();assert.equal(t.outcome(),undefined);assert.equal(t.receipt(true),false);});
test('existing async permit and no new permit',async()=>{const t=armed(),p=t.enter();await t.scope(p,async()=>{assert.equal(t.hasPermit(),true);t.begin();await Promise.resolve();assert.equal(t.hasPermit(),true);assert.throws(()=>t.enter(),DrainClosing);});assert.equal(t.hasPermit(),false);t.leave(p);assert.equal(t.hasPermit(),false);});
test('stale async context not a permit',async()=>{const t=armed(),p=t.enter();await t.scope(p,async()=>{t.leave(p);assert.equal(t.hasPermit(),false);});});
test('runUnit waits before receipt',async()=>{const t=armed();let done;const task=runUnit(async()=>{},async()=>{t.begin();await new Promise(r=>done=r);return 7;},t);await new Promise(r=>setImmediate(r));assert.equal(t.outcome(),undefined);done();assert.equal(await task,7);assert.equal(t.outcome(),true);});
test('worker error remains uncertain',async()=>{const t=armed();await assert.rejects(runUnit(async()=>{},async()=>{throw Error('unknown transaction outcome');},t));assert.equal(t.state,'UNCERTAIN');assert.equal(t.active,0);});
test('delayed admission cannot cross cutoff',async()=>{const t=armed();let called=false;await assert.rejects(runUnit(async()=>{t.begin();},async()=>{called=true;},t),DrainClosing);assert.equal(called,false);assert.equal(t.state,'DRAINING');});
test('monitor explicit decision',async()=>{const t=armed();assert.equal(await monitorDrain(async()=>t.begin(),t),true);});
test('monitor failure not graceful',async()=>{const t=armed();assert.equal(await monitorDrain(async()=>{throw Error('offline');},t),false);});
test('startup DRAINING denied',async()=>{const r=responder();r.set('DRAINING');await assert.rejects(r.g.check());});
test('observe DRAINING before active denied',async()=>{const r=responder();r.set('DRAINING');await assert.rejects(r.g.observe());});
test('signed draining only after active',async()=>{const r=responder();await r.g.check();r.set('DRAINING');assert.equal(await r.g.observe(),'DRAINING');assert.equal(await r.g.observe(),'DRAINING');});
test('regrant cannot reopen',async()=>{const r=responder();await r.g.check();r.set('DRAINING');await r.g.observe();r.set('ACTIVE');await assert.rejects(r.g.observe());r.set('DRAINING');await assert.rejects(r.g.observe());});
test('invalid draining is not an authorization',async()=>{const r=responder();await r.g.check();r.set('DRAINING',{generation:2});await assert.rejects(r.g.observe());});
test('lost authority during draining latches',async()=>{const r=responder();await r.g.check();r.set('DRAINING');await r.g.observe();r.offline();await assert.rejects(r.g.observe());});
test('unsigned or quarantined draining refused',async()=>{const r=responder();await r.g.check();r.set('DRAINING',{quarantine:true});await assert.rejects(r.g.observe());});
test('maintenance not a drain participant',async()=>{const r=responder('seed');r.set('MAINTENANCE');await r.g.check();await assert.rejects(r.g.observe());});
test('strict check cannot accept draining',async()=>{const r=responder();await r.g.check();r.set('DRAINING');await assert.rejects(r.g.check());});
