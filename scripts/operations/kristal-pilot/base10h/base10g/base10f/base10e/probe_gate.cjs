const assert=require('node:assert/strict');
const fs=require('node:fs');
const {ProtectedGate,parseConfig}=require(process.argv[2]);
const raw=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const c=parseConfig(raw,raw.binding.purpose);
(async()=>{
 const g=new ProtectedGate(c);const mode=process.argv[4];
 if(mode==='active'){await g.check();assert.equal(await g.observe(),'ACTIVE');}
 else if(mode==='denied'){await assert.rejects(()=>g.check(),{name:'ProtectedDenied'});await assert.rejects(()=>g.check(),{name:'ProtectedDenied'});}
 else if(mode==='maintenance'){await g.check();await g.check('consume');await assert.rejects(()=>g.check(),{name:'ProtectedDenied'});}
 else if(mode==='drain-live'){
  await g.check();process.stdout.write('OPS10E_ACTIVE\n');
  const until=Date.now()+12000;
  while(Date.now()<until){await new Promise(r=>setTimeout(r,80));const phase=await g.observe();if(phase==='DRAINING'){console.log('OPS10E_DRAINING');return;}}
  throw Error('drain not seen');
 } else if(mode==='loss-live'){
  await g.check();console.log('OPS10E_ACTIVE');
  const until=Date.now()+12000;while(Date.now()<until){await new Promise(r=>setTimeout(r,80));try{await g.observe();}catch(e){assert.equal(e.name,'ProtectedDenied');await assert.rejects(()=>g.check(),{name:'ProtectedDenied'});console.log('OPS10E_LATCHED');return;}}
  throw Error('loss not seen');
 } else throw Error('bad mode');
 console.log('OPS10E_GATE_OK');
})().catch(e=>{console.log('OPS10E_GATE_FAIL '+e.name);process.exitCode=1});
