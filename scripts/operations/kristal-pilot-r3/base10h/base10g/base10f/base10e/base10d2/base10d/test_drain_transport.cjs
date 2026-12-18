// Actual loopback R2 signed responder, no PostgreSQL or owner data.
const {spawn}=require('node:child_process'),{mkdtempSync,readFileSync,writeFileSync,existsSync,rmSync}=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{randomUUID}=require('node:crypto');
const {ProtectedGate,parseConfig}=require(process.argv[2]);
const server=process.argv[3],tmp=mkdtempSync(path.join(path.dirname(process.argv[2]),'ops10d-transport-')),registry=path.join(tmp,'registry.json'),ready=path.join(tmp,'ready.json');
const entries={};const save=()=>writeFileSync(registry,JSON.stringify({phase:'active',entries}),{mode:0o600});
save();const child=spawn(process.execPath,[server,registry,ready],{stdio:'ignore',windowsHide:true,shell:false});
const wait=ms=>new Promise(r=>setTimeout(r,ms));let count=0;
(async()=>{
 try{
  for(let i=0;i<100&&!existsSync(ready);i++)await wait(50);
  const info=JSON.parse(readFileSync(ready,'utf8')),hex=()=>randomUUID().replaceAll('-','');
  const make=(purpose,mode)=>{const binding={audience:'orgo.protected-admission/v1',purpose,instance:hex(),generation:1,epoch:1,role:'fixture_'+purpose,roleOid:'1234',database:'fixture_source',databaseOid:'5678',cluster:'123456789012345',marker:'ops09-'+hex(),policy:hex()+hex(),launch:hex(),operation:''},token=hex()+hex();entries[binding.launch]={binding,token,mode};save();return parseConfig({binding,endpoint:'http://127.0.0.1:'+info.port+'/decision',keyId:info.keyId,publicKey:info.publicKey,token,password:hex()+hex(),port:5432},purpose);};
  const a=make('api','valid'),g=new ProtectedGate(a);await g.check();entries[a.binding.launch].mode='draining';save();assert.equal(await g.observe(),'DRAINING');count++;
  entries[a.binding.launch].mode='valid';save();await assert.rejects(g.observe());entries[a.binding.launch].mode='draining';save();await assert.rejects(g.observe());count++;
  await assert.rejects(new ProtectedGate(make('api','draining')).check());count++;
  const w=make('worker','valid'),wg=new ProtectedGate(w);await wg.check();entries[w.binding.launch].mode='draining';save();assert.equal(await wg.observe(),'DRAINING');count++;
  entries[w.binding.launch].mode='closed';save();await assert.rejects(wg.observe());entries[w.binding.launch].mode='draining';save();await assert.rejects(wg.observe());count++;
 }catch(e){console.error('OPS10D_TRANSPORT_FAILED '+count+' '+e.name);process.exitCode=1;}
 finally{
  if(child.exitCode===null&&child.signalCode===null){const done=new Promise(r=>child.once('exit',r));child.kill();await done;}
  rmSync(tmp,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
 if(count===5&&!process.exitCode)console.log('OPS10D_TRANSPORT_TESTS 5');
})();
