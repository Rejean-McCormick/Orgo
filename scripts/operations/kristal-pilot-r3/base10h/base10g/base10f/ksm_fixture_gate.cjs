// Actual compiled owner modules, local-only. No network, database or route registry.
const assert = require('node:assert/strict');
const path = require('node:path');
const dist = path.resolve(process.argv[2]);
const load = r => require(path.join(dist,r));
let stage='environment';
async function main(){
  for(const k of ['KSM_IK_ROUTES_FILE','KONNAXION_IK_URL','KONNAXION_IK_TOKEN','ORGO_ALLOW_INSECURE_LOCAL_PROVIDER_HTTP']) assert.equal(process.env[k],undefined);
  let fetched=0;
  globalThis.fetch=async()=>{fetched++;throw Error('network forbidden in 10F probe')};
  stage='module_load';
  const routes=load('orgo/integrations/konnaxion/ksm-routes.js');
  const {publishKsmTaskEvents}=load('orgo/modules/integrations/ksm-impact.service.js');
  const {KonnaxionAdapter}=load('orgo/integrations/konnaxion/konnaxion.adapter.js');
  const deny=new Proxy({}, {get(){throw Error('fixture must not touch database/commands/operations')}});
  stage='disabled_registry';
  assert.deepEqual(routes.ksmRoutes(),[]);
  stage='noop_publication';
  assert.equal(await publishKsmTaskEvents(deny,deny,deny),0);
  stage='registry_schema';
  assert.throws(()=>routes.parseKsmRoutes({universe:routes.KSM_UNIVERSE,routes:[]}));
  stage='endpoint_policy';
  const valid='http://host.docker.internal:8080/api/integrations/ik/konnaxion/ksm-return/';
  assert.equal(routes.isLocalKsmEndpoint(valid),true);
  for(const url of [valid+'?x=1',valid+'#frag',valid.replace(':8080',''),valid.replace('host.docker.internal','example.test'),valid.replace('http:','https:'),valid.replace('ksm-return/','other/'),valid.replace('host.docker.internal','user:pwd@host.docker.internal')]) assert.equal(routes.isLocalKsmEndpoint(url),false);
  stage='adapter_refusals';
  const adapter=new KonnaxionAdapter();
  const request={operation_id:'fixture',organization_id:'fixture',operation:routes.KSM_OPERATION,idempotency_key:'fixture',correlation_id:'fixture',subject:{type:'task',id:'fixture'},input:{}};
  await assert.rejects(adapter.execute(request),e=>e.code==='KSM_ROUTE_NOT_CONFIGURED');
  await assert.rejects(adapter.execute({...request,operation:'legacy'}),e=>e.code==='PROVIDER_UNCONFIGURED');
  await assert.rejects(adapter.execute({...request,operation:'legacy',input:{demo_id:routes.KSM_UNIVERSE}}),e=>e.code==='KSM_OPERATION_REQUIRED');
  stage='network_count';
  assert.equal(fetched,0);
  console.log('OPS10F_KSM_INACTIVE_OK');
}
main().catch(()=>{console.error('OPS10F_KSM_INACTIVE_FAIL '+stage);process.exitCode=1});
