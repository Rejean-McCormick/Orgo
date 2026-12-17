const assert=require('node:assert/strict'),{test}=require('node:test');
const {generateKeyPairSync,sign}=require('node:crypto');
const {parseConfig,verifyDecision,ProtectedGate,loadConfig,requested,dsn,transport}=require(process.argv[2]||process.env.OPS4B_CORE);
const keys=generateKeyPairSync('ed25519'), now=Date.now();
function config(purpose='api'){
return {binding:{audience:'orgo.protected-admission/v1',purpose,instance:'1'.repeat(32),generation:1,epoch:1,role:'fixture_'+purpose,roleOid:'1234',database:'fixture_source',databaseOid:'5678',cluster:'123456789012345',marker:'ops09-'+'2'.repeat(32),policy:'3'.repeat(64),launch:'4'.repeat(32),operation:['migrate','seed'].includes(purpose)?'5'.repeat(32):''},endpoint:'http://127.0.0.1:12345/decision',publicKey:keys.publicKey.export({type:'spki',format:'pem'}),keyId:'6'.repeat(32),token:'7'.repeat(64),password:'8'.repeat(64),port:5432};}
function decision(c,r,delta={},key=keys.privateKey,n=now){
 const d={...r,keyId:c.keyId,issued:n-1,expires:n+1000,number:1,state:['migrate','seed'].includes(r.purpose)?'MAINTENANCE':'ACTIVE',anchored:true,pending:false,predecessorFenced:true,approvalConsumed:true,sqlGranted:true,quarantine:false,operationConsumed:r.phase==='consume',...delta};const buf=Buffer.from(JSON.stringify(d));return {body:buf.toString('base64url'),signature:sign(null,buf,key).toString('base64url')};}
const c=config(),r={...c.binding,nonce:'nonce',phase:'check'};
test('valid signature and binding',()=>assert.equal(verifyDecision(decision(c,r),r,c,now,0),1));
for(const [k,v] of Object.entries({generation:2,epoch:2,role:'fixture_worker',roleOid:'9',databaseOid:'9',cluster:'bad',marker:'bad',policy:'0'.repeat(64),launch:'0'.repeat(32),purpose:'worker',audience:'wrong',nonce:'replayed',keyId:'0'.repeat(32),state:'DRAINING',quarantine:true,pending:true,anchored:false,predecessorFenced:false,approvalConsumed:false,sqlGranted:false,operationConsumed:true,expires:now,issued:now+1,number:0,extra:true})){
 test('reject '+k,()=>assert.throws(()=>verifyDecision(decision(c,r,{[k]:v}),r,c,now,0)));}
test('wrong signing key',()=>assert.throws(()=>verifyDecision(decision(c,r,{},generateKeyPairSync('ed25519').privateKey),r,c,now,0)));
test('decision number replay',()=>assert.throws(()=>verifyDecision(decision(c,r),r,c,now,1)));
test('config frozen',()=>{const p=parseConfig(config(),'api');assert.ok(Object.isFrozen(p.binding));assert.match(dsn(p),/^postgresql:\/\/fixture_api:/);});
test('purpose mismatch',()=>assert.throws(()=>parseConfig(config(),'worker')));
test('extra config rejected',()=>assert.throws(()=>parseConfig({...config(),extra:true},'api')));
test('nonloopback URL refused',()=>assert.throws(()=>parseConfig({...config(),endpoint:'http://example.com:123/decision'},'api')));
test('production refused',()=>assert.throws(()=>loadConfig('api',{ORGO_ADMISSION_PROFILE:'protected-postgres',NODE_ENV:'test'})));
test('missing selector refused',()=>assert.throws(()=>loadConfig('api',{NODE_ENV:'test'})));
test('old selector refused',()=>assert.throws(()=>loadConfig('api',{ORGO_ADMISSION_PROFILE:'fixture-10b2',NODE_ENV:'test'})));
test('inherited URL refused',()=>assert.throws(()=>loadConfig('api',{ORGO_ADMISSION_PROFILE:'protected-postgres-fixture',NODE_ENV:'test',ORGO_PROTECTED_CONFIG:'/nope',DATABASE_URL:'postgresql://unknown'})));
test('request recognition',()=>{assert.equal(requested({}),false);assert.equal(requested({ORGO_PROTECTED_CONFIG:'x'}),true);assert.equal(requested({ORGO_ADMISSION_PROFILE:'fixture-10b2'}),false);});
test('latch stays closed after failure',async()=>{let fail=true,n=0;const g=new ProtectedGate(c,async(c,r)=>{if(fail)throw Error();return decision(c,r,{number:++n},keys.privateKey,Date.now());});await assert.rejects(g.check());fail=false;await assert.rejects(g.check());assert.equal(n,0);});
test('serial concurrent checks',async()=>{let n=0;const g=new ProtectedGate(c,async(c,r)=>decision(c,r,{number:++n},keys.privateKey,Date.now()));await Promise.all([g.check(),g.check(),g.check()]);assert.equal(n,3);});
test('maintenance single consume',async()=>{const m=config('seed');let n=0;const g=new ProtectedGate(m,async(c,r)=>decision(c,r,{number:++n},keys.privateKey,Date.now()));await g.check();await g.check('consume');await assert.rejects(g.check('consume'));assert.equal(n,2);});
test('runtime consume denied',async()=>{const g=new ProtectedGate(c,async()=>{throw Error('not called');});await assert.rejects(g.check('consume'));});
