const {spawn}=require('node:child_process'),{mkdtempSync,readFileSync,writeFileSync,existsSync,rmSync}=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict'),{randomUUID}=require('node:crypto');
const {ProtectedGate,parseConfig}=require(process.argv[2]);
const server=process.argv[3], tmp=mkdtempSync(path.join(path.dirname(process.argv[2]),'ops4b-auth-')),registry=path.join(tmp,'registry.json'),ready=path.join(tmp,'ready.json');
const entries={};let phase='active';
function save(){writeFileSync(registry,JSON.stringify({phase,entries}),{mode:0o600});}
save();
const child=spawn(process.execPath,[server,registry,ready],{stdio:'ignore',windowsHide:true,shell:false});
const till=ms=>new Promise(r=>setTimeout(r,ms));
let tests=0;
(async()=>{
 try{
  for(let i=0;i<100&&!existsSync(ready);i++)await till(50);
  const info=JSON.parse(readFileSync(ready,'utf8'));
  const hex=()=>randomUUID().replaceAll('-','');
  const make=(purpose,mode,operation)=>{const binding={audience:'orgo.protected-admission/v1',purpose,instance:hex(),generation:1,epoch:1,role:'fixture_'+purpose,roleOid:'1234',database:'fixture_source',databaseOid:'5678',cluster:'123456789012345',marker:'ops09-'+hex(),policy:hex()+hex(),launch:hex(),operation:operation||''};const token=hex()+hex();entries[binding.launch]={binding,token,mode};save();return parseConfig({binding,endpoint:'http://127.0.0.1:'+info.port+'/decision',keyId:info.keyId,publicKey:info.publicKey,token,password:hex()+hex(),port:5432},purpose);};
  const a=make('api','valid');await new ProtectedGate(a).check();tests++;
  await assert.rejects(new ProtectedGate({...a,token:'0'.repeat(64)}).check());tests++;
  await assert.rejects(new ProtectedGate({...a,binding:{...a.binding,epoch:2}}).check());tests++;
  const rp=new ProtectedGate(make('api','replay'));await rp.check();await assert.rejects(rp.check());tests++;
  await assert.rejects(new ProtectedGate(make('api','oversized')).check());tests++;
  await assert.rejects(new ProtectedGate(make('api','redirect')).check());tests++;
  const op=hex();const mc=make('seed','valid',op);await assert.rejects(new ProtectedGate(mc).check());
  phase='maintenance';save();const m=new ProtectedGate(mc);await m.check();await m.check('consume');tests++;
  await assert.rejects(new ProtectedGate(make('seed','valid',op)).check());tests++;
 }catch(e){console.error('OPS4B_AUTHORITY_TEST_FAILED '+tests+' '+e.name);process.exitCode=1;}
 finally{
  if(child.exitCode===null&&child.signalCode===null){const finished=new Promise(r=>child.once('exit',r));child.kill();await finished;}
  rmSync(tmp,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
 if(tests===8&&!process.exitCode)console.log('OPS4B_AUTHORITY_TESTS 8');
})();
