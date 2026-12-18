import 'reflect-metadata';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID, X509Certificate } from 'node:crypto';
import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync, rmSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { createServer } from 'node:net';
import type { INestApplication } from '@nestjs/common';
import { createApp } from '../../src/bootstrap';
import { Database } from '../../src/orgo/platform/database';
import { IdentityService, passwordHash } from '../../src/orgo/modules/identity/identity.service';
import { planSchema, artifactSchema, type Artifact } from '../../src/orgo/modules/education/education.contract';

import { browserClassroomFixture } from './education-browser-fixture';
const enabled = process.env.ORGO_EDU_E2E === '1';
const fixtureUrl='postgresql://postgres:postgres@127.0.0.1:55432/postgres?connection_limit=1&pgbouncer=true';
const mustEnv=(key:string)=>{const v=process.env[key];assert.ok(v,'Missing '+key);return v;};
const qualificationKeys=['ORGO_EDUCATION_RUNTIME','ORGO_EDU_PEER_PORT','ORGO_EDU_CLIENT_KEY','ORGO_EDU_CLIENT_CERT','ORGO_EDU_CLIENT_CA','ORGO_EDU_SERVER_FINGERPRINT','ORGO_EDU_CLASSROOM_AUTH_LIMIT'];
const log=(name:string)=>console.log('EDU_E2E_CHECK '+name+' PASS');
async function unusedLoopbackPort(){
  const server=createServer();
  await new Promise<void>((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
  const address=server.address();assert.ok(address&&typeof address==='object');
  await new Promise<void>((resolve,reject)=>server.close(error=>error?reject(error):resolve()));
  return address.port;
}
function makeCerts(dir:string){
  const openssl=mustEnv('ORGO_EDU_OPENSSL');
  const cmd=(...args:string[])=>execFileSync(openssl,args,{cwd:dir,stdio:'pipe',timeout:30000});
  writeFileSync(path.join(dir,'req.cnf'),'[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=Qualification only\n');
  cmd('req','-config','req.cnf','-x509','-newkey','rsa:2048','-sha256','-nodes','-days','2','-subj','/CN=Edu E2E CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign','-keyout','ca.key','-out','ca.pem');
  for(const name of ['server','client','untrusted-client']){
    cmd('req','-config','req.cnf','-new','-newkey','rsa:2048','-nodes','-subj','/CN=Edu E2E '+name,'-keyout',name+'.key','-out',name+'.csr');
    writeFileSync(path.join(dir,name+'.ext'),'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage='+(name==='server'?'serverAuth\nsubjectAltName=IP:127.0.0.1\n':'clientAuth\n'));
    cmd('x509','-req','-in',name+'.csr','-CA','ca.pem','-CAkey','ca.key','-set_serial',name==='server'?'1':name==='client'?'2':'3','-days','2','-sha256','-extfile',name+'.ext','-out',name+'.pem');
  }
  const file=(n:string)=>path.join(dir,n);
  const fingerprint=(n:string)=>new X509Certificate(readFileSync(file(n))).fingerprint256;
  return {file,fingerprint};
}
async function startPeer(worldsRoot:string,env:NodeJS.ProcessEnv){
  const child=spawn(process.execPath,['--import','tsx','apps/api/src/orgo/adapters/inbound/http/worlds.controller.ts'],{
    cwd:worldsRoot,env:{...env,TSX_TSCONFIG_PATH:path.join(worldsRoot,'apps/api/tsconfig.json')},stdio:['ignore','pipe','pipe'],windowsHide:true,
  });
  let output='';
  try {
    await new Promise<void>((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error('Worlds peer startup timed out: '+output.slice(-3000))),20000);
      const done=(error?:Error)=>{clearTimeout(timer);if(error)reject(error);else resolve();};
      child.once('error',done);
      child.once('exit',(code,signal)=>done(Error('Worlds peer exited '+code+' '+signal+': '+output.slice(-3000))));
      child.stdout?.on('data',chunk=>{output=(output+String(chunk)).slice(-12000);if(output.includes('Worlds education peer: local qualification'))done();});
      child.stderr?.on('data',chunk=>{output=(output+String(chunk)).slice(-12000);});
    });
    return child;
  }catch(error){child.kill();throw error;}
}
async function stopPeer(child:ChildProcess|undefined){
  if(!child||child.exitCode!==null||child.signalCode!==null)return;
  await new Promise<void>(resolve=>{
    const timer=setTimeout(()=>{child.kill('SIGKILL');resolve();},4000);
    child.once('exit',()=>{clearTimeout(timer);resolve();});child.kill();
  });
}

test(process.env.ORGO_EDU_E2E_CATALOG?'real Orgo education: Boulangerie security baseline and full owner catalog (17 missions)':'real Ekole/Kompose plan + Orgo API + native Work + mTLS Worlds: Boulangerie', {
  skip: enabled ? false : 'Explicit ORGO_EDU_E2E=1 required; run through isolated test:pglite',
  timeout:process.env.ORGO_EDU_E2E_CATALOG ? 600000 : 180000,
}, async()=>{
  // Never connect to a non-disposable database. Parent test:pglite supplies this exact URL.
  assert.equal(process.env.ORGO_TEST_ENGINE,'pglite');
  assert.equal(process.env.DATABASE_URL,fixtureUrl);
  const worldsRoot=mustEnv('ORGO_EDU_E2E_WORLDS');
  const draft=JSON.parse(readFileSync(mustEnv('ORGO_EDU_E2E_PLAN'),'utf8'));
  assert.equal(draft.format,'ekole.education-teacher-draft/1');
  const plan=planSchema.parse({...draft.plan,resources:[
    {id:'test-ref-boulanger',step_id:'phase-1',title:'Reference test',kind:'reference',text:'RESOURCE_A_ONLY_SYNTHETIC'},
    {id:'test-ref-fermier',step_id:'phase-2',title:'Reference test',kind:'hint',text:'RESOURCE_B_LOCKED_SYNTHETIC'},
    {id:'test-ref-comptable',step_id:'phase-3',title:'Reference test',kind:'reference',text:'RESOURCE_C_LOCKED_SYNTHETIC'},
  ]});
  assert.equal(plan.mission_id,'boulangerie');
  assert.equal(plan.course_id,'qc-pri-ma-006');
  assert.equal(plan.steps.length,3);
  assert.equal(plan.help_enabled,true);
  const catalogFolder=process.env.ORGO_EDU_E2E_CATALOG;
  const catalogPlans=catalogFolder?readdirSync(catalogFolder).filter(name=>name.endsWith('.json')).sort().map(name=>{
    const draft=JSON.parse(readFileSync(path.join(catalogFolder,name),'utf8'));
    assert.equal(draft.format,'ekole.education-teacher-draft/1');
    return planSchema.parse(draft.plan);
  }):[];
  if(catalogFolder){assert.equal(catalogPlans.length,17);assert.equal(new Set(catalogPlans.map(p=>p.mission_id)).size,17);}


  const temp=mkdtempSync(path.join(tmpdir(),'edu-e2e-'));
  const original=Object.fromEntries(qualificationKeys.map(k=>[k,process.env[k]]));
  let app:INestApplication|undefined, peer:ChildProcess|undefined;
  try{
    const cert=makeCerts(temp), port=await unusedLoopbackPort();
    app=await createApp();
    await app.listen(0,'127.0.0.1');
    const base=(await app.getUrl())+'/api/v3';
    const db=app.get(Database);
    const identity=app.get(IdentityService);
    const org=await db.organization.create({data:{slug:'edu-e2e-'+randomUUID(),display_name:'Qualification fictive',status:'active',timezone:'UTC',default_locale:'fr'}});
    const otherOrg=await db.organization.create({data:{slug:'edu-e2e-other-'+randomUUID(),display_name:'Organisation distincte',status:'active',timezone:'UTC',default_locale:'fr'}});
    const password='fixture-only-'+randomUUID();
    const password_hash=await passwordHash(password);
    const role=async (organization_id:string,code:string,permissions:string[])=>{
      const role=await db.role.create({data:{organization_id,code,display_name:code,description:'Qualification only',is_system_role:false}});
      for(const code of permissions){
        const permission=await db.permission.upsert({where:{code},create:{code,description:code},update:{}});
        await db.rolePermission.create({data:{role_id:role.id,permission_id:permission.id,granted_at:new Date()}});
      }
      return role.id;
    };
    const teacherRole=await role(org.id,'edu-teacher',['education:write','work:read','work:write','work:restricted','work:assign']);
    const pupilRole=await role(org.id,'edu-pupil',['education:read']);
    const otherRole=await role(otherOrg.id,'edu-other',['education:read']);
    const api=async(token:string,route:string,method='GET',body?:unknown,key=randomUUID())=>{
      const r=await fetch(base+'/'+route,{method,headers:{'Content-Type':'application/json','Idempotency-Key':key,...(token?{Authorization:'Bearer '+token}:{})},body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(20000)});
      return {status:r.status,...await r.json()} as any;
    };
    const expect=(r:any,status:number,message:string)=>{
      assert.equal(r.status,status,message+': '+JSON.stringify({status:r.status,error:r.error}));
      return r.data;
    };
    const account=async(name:string,role_id:string,organization=org,fixtureOnly=false)=>{
      const user=await db.userAccount.create({data:{organization_id:organization.id,email:name+'@example.test',display_name:name,password_hash,auth_provider:'local',status:'active'}});
      await db.userRoleAssignment.create({data:{user_id:user.id,role_id,scope_type:'global',assigned_at:new Date()}});
      const login=fixtureOnly?await identity.login(organization.slug,user.email,password):expect(await api('','auth/login','POST',{organization:organization.slug,email:user.email,password}),201,'Login '+name);
      assert.ok(login.token);
      return {id:user.id,token:login.token as string};
    };
    const teacher=await account('teacher',teacherRole), a=await account('boulanger',pupilRole), b=await account('fermier',pupilRole), c=await account('comptable',pupilRole), outsider=await account('unassigned',pupilRole), viewer=await account('viewer',pupilRole), foreign=await account('foreign',otherRole,otherOrg);
    const pupilPool=[a,b,c];
    if(catalogPlans.length){
      const maxRoles=Math.max(...catalogPlans.map(p=>p.roles.length));
      for(let i=pupilPool.length;i<maxRoles;i++)pupilPool.push(await account('catalog-pupil-'+i,pupilRole,org,true));
    }
    const world=randomUUID(),release=randomUUID(),oldRelease=randomUUID(),now=new Date().toISOString();
    const members=[{user_id:teacher.id,role:'owner'},...pupilPool.map(p=>({user_id:p.id,role:'member'})),{user_id:outsider.id,role:'member'},{user_id:viewer.id,role:'viewer'}].map(x=>({...x,id:randomUUID(),world_id:world,is_active:true}));
    const store={version:1,worlds:[{id:world,organization_id:org.id,key:'edu-e2e',title:'World fictif',description:'Qualification',status:'active',visibility:'private',is_default:false,current_release_id:release,created_at:now}],
      releases:[{id:release,world_id:world,release_number:2,status:'current',label:'Current',config:{},content_hash:'fixture',created_at:now,promoted_at:now},{id:oldRelease,world_id:world,release_number:1,status:'frozen',label:'Old',config:{},content_hash:'fixture',created_at:now}],
      memberships:members};
    const statePath=cert.file('worlds.json');
    writeFileSync(statePath,JSON.stringify(store));
    const peerEnv={...process.env,NODE_ENV:'test',ORGO_WORLDS_API_HOST:'127.0.0.1',ORGO_WORLDS_STATE_FILE:statePath,ORGO_EDUCATION_RUNTIME:'local-qualification',
      ORGO_EDU_PEER_PORT:String(port),ORGO_EDU_PEER_KEY:cert.file('server.key'),ORGO_EDU_PEER_CERT:cert.file('server.pem'),ORGO_EDU_PEER_CA:cert.file('ca.pem'),ORGO_EDU_CLIENT_FINGERPRINT:cert.fingerprint('client.pem')};
    // Worlds child uses a fresh state file; no real Worlds state, database or control-plane listener.
    delete (peerEnv as NodeJS.ProcessEnv).DATABASE_URL;
    peer=await startPeer(worldsRoot,peerEnv);
    Object.assign(process.env,{ORGO_EDUCATION_RUNTIME:'local-qualification',ORGO_EDU_PEER_PORT:String(port),ORGO_EDU_CLIENT_KEY:cert.file('client.key'),ORGO_EDU_CLIENT_CERT:cert.file('client.pem'),ORGO_EDU_CLIENT_CA:cert.file('ca.pem'),ORGO_EDU_SERVER_FINGERPRINT:cert.fingerprint('server.pem')});
    const input={world_id:world,release_id:release,plan,assignments:{boulanger:a.id,fermier:b.id,comptable:c.id},reviewed:true};
    const route='education/sessions';
    expect(await api('',route,'POST',input),401,'Unauthenticated');
    expect(await api(a.token,route,'POST',input),403,'Student cannot approve');
    expect(await api(teacher.token,route,'POST',{...input,release_id:oldRelease}),403,'Old release');
    expect(await api(teacher.token,route,'POST',{...input,assignments:{...input.assignments,comptable:viewer.id}}),403,'Viewer cannot be assigned');
    // Same CA but wrong pinned client. TLS cert chain alone is insufficient.
    process.env.ORGO_EDU_CLIENT_KEY=cert.file('untrusted-client.key');process.env.ORGO_EDU_CLIENT_CERT=cert.file('untrusted-client.pem');
    expect(await api(teacher.token,route,'POST',input),403,'Wrong pinned client');
    process.env.ORGO_EDU_CLIENT_KEY=cert.file('client.key');process.env.ORGO_EDU_CLIENT_CERT=cert.file('client.pem');
    process.env.ORGO_EDU_SERVER_FINGERPRINT='00:'.repeat(31)+'00';
    expect(await api(teacher.token,route,'POST',input),403,'Wrong pinned server');
    process.env.ORGO_EDU_SERVER_FINGERPRINT=cert.fingerprint('server.pem');
    log('identity-world-release-and-both-certificate-pins');

    const createKey=randomUUID();
    const created=expect(await api(teacher.token,route,'POST',input,createKey),201,'Review');
    const idem=expect(await api(teacher.token,route,'POST',input,createKey),201,'Review retry');
    assert.deepEqual(idem,created);
    assert.equal(await db.case.count({where:{organization_id:org.id}}),0);
    assert.equal(await db.task.count({where:{organization_id:org.id}}),0);
    const session=route+'/'+created.id;
    let revision=created.revision as number;
    const get=async(token:string)=>expect(await api(token,session),200,'Projection');
    const action=async(token:string,body:Record<string,unknown>,status=201,key=randomUUID(),rev=revision)=>{
      const data=expect(await api(token,session+'/actions','POST',{...body,revision:rev},key),status,String(body.action));
      if(status===201)revision=data.revision;
      return data;
    };
    const actionAt=async(token:string,body:Record<string,unknown>,status:number,rev:number,key=randomUUID())=>expect(await api(token,session+'/actions','POST',{...body,revision:rev},key),status,String(body.action));
    const step=(projection:any,id:string)=>projection.steps.find((x:any)=>x.id===id);
    expect(await api(a.token,session),403,'No learner access before admission');
    expect(await api(outsider.token,session),403,'Unassigned World member');
    expect(await api(foreign.token,session),404,'Cross organization');
    await action(teacher.token,{action:'admit',plan_hash:'0'.repeat(64)},409);
    const admissionRev=revision,admissionKey=randomUUID();
    const admission={action:'admit',plan_hash:created.plan_hash};
    const admitted=await action(teacher.token,admission,201,admissionKey);
    assert.deepEqual(await actionAt(teacher.token,admission,201,admissionRev,admissionKey),admitted);
    assert.equal(await db.case.count({where:{organization_id:org.id}}),1);
    assert.equal(await db.task.count({where:{organization_id:org.id}}),3);
    const tv=await get(teacher.token);
    const caseId=tv.case_id;
    const tasks=await db.task.findMany({where:{organization_id:org.id,case_id:caseId}});
    assert.equal(tasks.length,3);
    assert.equal(step(tv,'phase-1').status,'IN_PROGRESS');
    assert.equal(step(tv,'phase-2').status,'PENDING');
    assert.equal(step(tv,'phase-3').status,'PENDING');
    const work=tasks.find(t=>t.owner_user_id===a.id)!;
    assert.ok(work);
    expect(await api(teacher.token,'tasks/'+work.id+'/status','PATCH',{status:'COMPLETED',revision:work.revision}),403,'Generic Work bypass');
    log('review-is-not-admission-idempotent-native-work-and-generic-bypass-denied');

    const av=await get(a.token);
    assert.deepEqual(av.steps.map((x:any)=>x.id),['phase-1']);
    assert.deepEqual(av.fragments.map((x:any)=>x.id),['indice-un']);
    assert.equal(av.plan_hash,undefined);assert.equal(av.case_id,undefined);
    const cv=await get(c.token);assert.equal(cv.fragments.length,0);
    assert.equal(step(av,'phase-1').resources[0].text,'RESOURCE_A_ONLY_SYNTHETIC');
    assert.ok(!JSON.stringify(av).includes('RESOURCE_B_LOCKED_SYNTHETIC'));
    assert.deepEqual(step(cv,'phase-3').resources,[]);
    assert.deepEqual(step(await get(b.token),'phase-2').resources,[]);
    assert.equal(step(tv,'phase-2').resources[0].text,'RESOURCE_B_LOCKED_SYNTHETIC');
    await action(c.token,{action:'submit',step_id:'phase-3',text:'Premature'},409);
    await action(a.token,{action:'share_fragment',fragment_id:'indice-deux'},403);
    await action(a.token,{action:'offer_request',offer_id:'defi-boulanger'},403);
    await action(a.token,{action:'submit',step_id:'phase-1',text:'Commande fictive',tool:'karacter'},403);
    await action(a.token,{action:'submit',step_id:'phase-1',text:'Commande fictive',tool:'kolor',artifact:{format:'koa.education-artifact/1',tool:'kolor',status:'candidate',summary:'Palette fictive de commande'}});
    await actionAt(teacher.token,{action:'advance'},409,revision-1);
    await action(b.token,{action:'review',step_id:'phase-1',accepted:true,feedback:'Interdit'},403);
    await action(teacher.token,{action:'review',step_id:'phase-1',accepted:false,feedback:'Préciser la quantité'});
    assert.equal(step(await get(a.token),'phase-1').submission.status,'revise');
    await action(a.token,{action:'submit',step_id:'phase-1',text:'Commande corrigée : douze portions'});
    await action(a.token,{action:'share_fragment',fragment_id:'indice-un'});
    assert.equal((await get(c.token)).fragments.length,0);
    await action(teacher.token,{action:'review',step_id:'phase-1',accepted:true,feedback:'Commande vérifiée'});
    assert.equal(step(await get(b.token),'phase-2').status,'IN_PROGRESS');
    assert.equal(step(await get(c.token),'phase-3').status,'PENDING');
    log('role-projection-fragments-blocked-steps-revision-and-human-review');

    await action(a.token,{action:'offer_request',offer_id:'defi-boulanger'});
    await action(teacher.token,{action:'offer_review',offer_id:'defi-boulanger',accepted:true});
    await action(b.token,{action:'help_request',step_id:'phase-2',text:'Quelle méthode de comptage utiliser ?'});
    const helpId=(await get(teacher.token)).help[0].id;
    await action(a.token,{action:'help_offer',help_id:helpId},403); // busy on optional challenge
    await action(a.token,{action:'offer_submit',offer_id:'defi-boulanger',text:'Une commande alternative'});
    await action(teacher.token,{action:'offer_finish',offer_id:'defi-boulanger',accepted:true,feedback:'Extension réussie'});
    const h=(await get(a.token)).help.find((x:any)=>x.id===helpId);
    assert.ok(h.can_offer);assert.equal(h.text,undefined);
    await action(a.token,{action:'help_offer',help_id:helpId});
    await action(a.token,{action:'help_finish',help_id:helpId,text:'Prématuré'},403);
    await action(teacher.token,{action:'help_review',help_id:helpId,accepted:true});
    await action(b.token,{action:'help_finish',help_id:helpId,text:'Pas le volontaire'},403);
    await action(a.token,{action:'help_finish',help_id:helpId,text:'Former des groupes égaux puis les compter'});
    assert.equal((await get(a.token)).help.find((x:any)=>x.id===helpId).status,'closed');
    assert.deepEqual((await get(a.token)).steps.map((x:any)=>x.id),['phase-1']);
    await action(a.token,{action:'offer_request',offer_id:'atelier-kolor'});
    await action(teacher.token,{action:'offer_review',offer_id:'atelier-kolor',accepted:true});
    log('optional-challenge-and-teacher-mediated-peer-help');

    await action(b.token,{action:'submit',step_id:'phase-2',text:'Douze pains préparés en simulation'});
    await action(teacher.token,{action:'review',step_id:'phase-2',accepted:true,feedback:'Quantité vérifiée'});
    assert.equal(step(await get(c.token),'phase-3').status,'PENDING');
    await action(b.token,{action:'share_fragment',fragment_id:'indice-deux'});
    assert.equal(step(await get(c.token),'phase-3').status,'PENDING');
    await action(teacher.token,{action:'advance'});
    const joined=await get(c.token);
    assert.equal(step(joined,'phase-3').status,'IN_PROGRESS');
    assert.deepEqual(joined.fragments.map((x:any)=>x.id).sort(),['indice-deux','indice-un']);
    await action(teacher.token,{action:'close'},409); // last required work still open
    await action(c.token,{action:'submit',step_id:'phase-3',text:'Comptes fictifs vérifiés'});
    await action(teacher.token,{action:'review',step_id:'phase-3',accepted:true,feedback:'Bilan validé'});
    assert.equal((await get(teacher.token)).can_close,true);
    await action(teacher.token,{action:'close'});
    const closed=await get(teacher.token);assert.equal(closed.status,'closed');
    assert.equal(closed.offers.find((x:any)=>x.id==='atelier-kolor').state.status,'cancelled');
    assert.equal((await db.case.findUniqueOrThrow({where:{id:caseId}})).status,'resolved');
    assert.equal(await db.task.count({where:{organization_id:org.id,case_id:caseId,status:'COMPLETED'}}),3);
    const evidence=expect(await api(teacher.token,session+'/evidence'),200,'Reviewed observations');
    assert.equal(evidence.automatic_grade,false);assert.equal(evidence.items.length,3);
    expect(await api(a.token,session+'/evidence'),403,'Learner cannot export teacher packet');
    const serializedEvidence=JSON.stringify(evidence);
    for(const actor of [a,b,c])assert.ok(!serializedEvidence.includes(actor.id));
    for(const fragment of plan.fragments)assert.ok(!serializedEvidence.includes(fragment.content));
    assert.ok(!serializedEvidence.includes('RESOURCE_A_ONLY_SYNTHETIC'));
    log('join-unlocks-canonical-work-close-without-optional-block-and-minimal-evidence');

    const draftCancelled=expect(await api(teacher.token,route,'POST',input),201,'Review for cancellation');
    const cancelledBefore=expect(await api(teacher.token,route+'/'+draftCancelled.id+'/actions','POST',{action:'cancel',revision:draftCancelled.revision}),201,'Cancel before admission');
    assert.equal(cancelledBefore.status,'cancelled');
    assert.equal(await db.case.count({where:{organization_id:org.id}}),1);
    const activeCancelled=expect(await api(teacher.token,route,'POST',input),201,'Second admitted review');
    const activeTwo=expect(await api(teacher.token,route+'/'+activeCancelled.id+'/actions','POST',{action:'admit',revision:activeCancelled.revision,plan_hash:activeCancelled.plan_hash}),201,'Second admission');
    const cancelledView=expect(await api(teacher.token,route+'/'+activeCancelled.id),200,'Second projection');
    const cancelledAfter=expect(await api(teacher.token,route+'/'+activeCancelled.id+'/actions','POST',{action:'cancel',revision:activeTwo.revision}),201,'Cancel active');
    assert.equal(cancelledAfter.status,'cancelled');
    assert.equal((await db.case.findUniqueOrThrow({where:{id:cancelledView.case_id}})).status,'archived');
    assert.equal(await db.task.count({where:{organization_id:org.id,case_id:cancelledView.case_id,status:'CANCELLED'}}),3);
    log('cancel-reviewed-without-work-and-active-with-native-transitions');

    if(catalogPlans.length){
      const artifactsRaw=JSON.parse(readFileSync(mustEnv('ORGO_EDU_E2E_ARTIFACTS'),'utf8'));
      const artifacts=new Map<string,Artifact>();
      for(const value of artifactsRaw){
        const artifact=artifactSchema.parse(value);
        assert.ok(!artifacts.has(artifact.tool),'Duplicate tool artifact');
        artifacts.set(artifact.tool,artifact);
      }
      assert.deepEqual([...artifacts.keys()].sort(),['karacter','khorus','kolor','konstellation']);
      const evidenceDirectory=mustEnv('ORGO_EDU_E2E_EVIDENCE');
      let totalSteps=0,totalFragments=0,totalJoins=0,artifactCount=0,declinedSoloHelp=0;
      const patterns=new Set<string>(),artifactTools=new Set<string>();
      for(const scenario of catalogPlans){
        const mission=scenario.mission_id;
        const participants=new Map(scenario.roles.map((r,i)=>[r,pupilPool[i]] as const));
        const assigned=Object.fromEntries([...participants].map(([role,pupil])=>[role,pupil.id]));
        const learner=(role:string)=>{const pupil=participants.get(role);assert.ok(pupil,mission+': unknown role');return pupil;};
        const init=expect(await api(teacher.token,route,'POST',{world_id:world,release_id:release,plan:scenario,assignments:assigned,reviewed:true}),201,mission+' review');
        const sessionRoute=route+'/'+init.id;
        let rev=init.revision as number;
        const project=async(token:string)=>expect(await api(token,sessionRoute),200,mission+' projection');
        const advance=async(token:string,data:Record<string,unknown>,status=201)=>{
          const result=expect(await api(token,sessionRoute+'/actions','POST',{...data,revision:rev}),status,mission+' '+String(data.action));
          if(status===201)rev=result.revision;
          return result;
        };
        await advance(teacher.token,{action:'admit',plan_hash:init.plan_hash});
        let projection=await project(teacher.token);
        const nativeCaseId=projection.case_id as string;
        assert.equal(await db.task.count({where:{organization_id:org.id,case_id:nativeCaseId}}),scenario.steps.length,mission+' native work count');
        for(const source of scenario.steps){
          const readyAtStart=!source.depends_on.length&&!scenario.joins.some(j=>j.unlock_step===source.id);
          assert.equal(step(projection,source.id).status,readyAtStart?'IN_PROGRESS':'PENDING',mission+' initial readiness '+source.id);
        }
        for(const [role,pupil] of participants){
          const view=await project(pupil.token);
          assert.deepEqual(view.steps.map((x:any)=>x.id).sort(),scenario.steps.filter(x=>x.role===role).map(x=>x.id).sort(),mission+' own task privacy');
          assert.deepEqual(view.fragments.map((x:any)=>x.id).sort(),scenario.fragments.filter(x=>x.holder_role===role).map(x=>x.id).sort(),mission+' own fragment privacy');
          assert.equal(view.case_id,undefined);assert.equal(view.plan_hash,undefined);
        }
        const firstOffer=scenario.offers[0];
        assert.ok(firstOffer,mission+' optional work');
        await advance(learner(firstOffer.role).token,{action:'offer_request',offer_id:firstOffer.id},403);
        if(!scenario.help_enabled){
          const root=scenario.steps.find(s=>step(projection,s.id).status==='IN_PROGRESS')!;
          assert.ok(root,mission+' initial active step');
          await advance(learner(root.role).token,{action:'help_request',step_id:root.id,text:'Qualification : demande fictive'},403);
          declinedSoloHelp++;
        }

        // Confirm a held, unshared fragment keeps a join blocked even after its Work dependencies.
        const completed=new Set<string>(),shared=new Set<string>();
        let optionalId:string|undefined;
        const canUnlock=(source:typeof scenario.steps[number])=>source.depends_on.every(d=>completed.has(d))&&
          scenario.joins.filter(j=>j.unlock_step===source.id).every(j=>j.fragment_ids.every(id=>shared.has(id)));
        // Follow the real dependency graph. Only share necessary fragments when progress
        // would otherwise stop, rather than bypassing joins with synthetic state writes.
        while(completed.size<scenario.steps.length){
          projection=await project(teacher.token);
          const available=scenario.steps.filter(s=>!completed.has(s.id)&&canUnlock(s));
          for(const source of scenario.steps){
            const expected=completed.has(source.id)?'COMPLETED':canUnlock(source)?'IN_PROGRESS':'PENDING';
            assert.equal(step(projection,source.id).status,expected,mission+' graph status '+source.id);
          }
          if(!available.length){
            // Work graph is acyclic, so some remaining step has all ordinary prerequisites.
            const blocked=scenario.steps.find(s=>!completed.has(s.id)&&s.depends_on.every(d=>completed.has(d)));
            assert.ok(blocked,mission+' graph deadlock');
            const withheld=[...new Set(scenario.joins.filter(j=>j.unlock_step===blocked.id).flatMap(j=>j.fragment_ids))].filter(id=>!shared.has(id));
            assert.ok(withheld.length,mission+' no progress and no missing fragment');
            for(const fid of withheld){
              const fragment=scenario.fragments.find(f=>f.id===fid)!;
              await advance(learner(fragment.holder_role).token,{action:'share_fragment',fragment_id:fid});
              shared.add(fid);
            }
            // Sharing alone does not write native Work; the teacher explicitly advances.
            assert.equal(step(await project(teacher.token),blocked.id).status,'PENDING',mission+' teacher-controlled transition');
            await advance(teacher.token,{action:'advance'});
            continue;
          }
          const source=available[0],pupil=learner(source.role);
          const before=await project(pupil.token);
          assert.equal(step(before,source.id).status,'IN_PROGRESS');
          for(const join of scenario.joins.filter(j=>j.unlock_step===source.id)){
            for(const fid of join.fragment_ids)assert.ok(before.fragments.some((f:any)=>f.id===fid),mission+' joined fragment not delivered');
          }
          const activity=scenario.activities.find(a=>a.step_id===source.id);
          const body:Record<string,unknown>={action:'submit',step_id:source.id,text:'Qualification fictive : '+source.id};
          if(activity){
            const candidate=artifacts.get(activity.tool);assert.ok(candidate,mission+' artifact '+activity.tool);
            body.tool=activity.tool;body.artifact=candidate;artifactTools.add(activity.tool);artifactCount++;
          }
          await advance(pupil.token,body);
          const submission=step(await project(pupil.token),source.id).submission;
          assert.equal(submission.status,'pending');
          if(activity)assert.deepEqual(submission.artifact,artifacts.get(activity.tool));
          await advance(teacher.token,{action:'review',step_id:source.id,accepted:true,feedback:'Observation fictive validee : '+source.id});
          completed.add(source.id);
          if(!optionalId){
            const readyOffer=scenario.offers.find(o=>scenario.steps.filter(s=>s.role===o.role).every(s=>completed.has(s.id)));
            if(readyOffer){
              await advance(learner(readyOffer.role).token,{action:'offer_request',offer_id:readyOffer.id});
              await advance(teacher.token,{action:'offer_review',offer_id:readyOffer.id,accepted:true});
              optionalId=readyOffer.id;
            }
          }
        }
        assert.ok(optionalId,mission+' missing optional path');
        assert.equal((await project(teacher.token)).can_close,true,mission+' closable despite optional work');
        await advance(teacher.token,{action:'close'});
        const result=await project(teacher.token);
        assert.equal(result.status,'closed');
        assert.equal(result.offers.find((x:any)=>x.id===optionalId).state.status,'cancelled');
        assert.equal((await db.case.findUniqueOrThrow({where:{id:nativeCaseId}})).status,'resolved');
        assert.equal(await db.task.count({where:{organization_id:org.id,case_id:nativeCaseId,status:'COMPLETED'}}),scenario.steps.length);
        const reviewed=expect(await api(teacher.token,sessionRoute+'/evidence'),200,mission+' evidence');
        assert.equal(reviewed.automatic_grade,false);assert.equal(reviewed.items.length,scenario.steps.length);
        const evidenceJson=JSON.stringify(reviewed);
        for(const pupil of participants.values())assert.ok(!evidenceJson.includes(pupil.id),mission+' identity leaked');
        for(const fragment of scenario.fragments)assert.ok(!evidenceJson.includes(fragment.content),mission+' private fragment leaked');
        writeFileSync(path.join(evidenceDirectory,mission+'.json'),evidenceJson,{flag:'wx'});
        totalSteps+=scenario.steps.length;totalFragments+=scenario.fragments.length;totalJoins+=scenario.joins.length;patterns.add(scenario.pattern);
        console.log('EDU_CATALOG_CHECK '+mission+' '+scenario.pattern+' '+scenario.steps.length+' PASS');
      }
      assert.equal(catalogPlans.length,17);assert.equal(totalSteps,92);assert.equal(totalFragments,43);assert.equal(totalJoins,19);
      assert.equal(patterns.size,8);assert.equal(declinedSoloHelp,1);assert.equal(artifactCount,18);
      assert.deepEqual([...artifactTools].sort(),['karacter','khorus','kolor','konstellation']);
      console.log('EDU_CATALOG_SUMMARY '+JSON.stringify({missions:catalogPlans.length,patterns:patterns.size,steps:totalSteps,fragments:totalFragments,joins:totalJoins,artifactCount,artifactTools:[...artifactTools].sort()}));
    }

    if(catalogPlans.length&&process.env.ORGO_EDU_E2E_PHASE5==='1'){
      // Team membership is private; one canonical task per step, even when a role is shared.
      const initialTeams={boulanger:[a.id,outsider.id],fermier:[b.id],comptable:[c.id]};
      expect(await api(teacher.token,route,'POST',{...input,teams:{...initialTeams,fermier:[b.id,outsider.id]}}),400,'Duplicate learner across teams');
      expect(await api(teacher.token,route,'POST',{...input,teams:{...initialTeams,boulanger:[outsider.id,a.id]}}),400,'Lead must match Work owner');
      expect(await api(teacher.token,route,'POST',{...input,teams:{...initialTeams,boulanger:[a.id,viewer.id]}}),403,'Viewer cannot join a team');
      const teamCreated=expect(await api(teacher.token,route,'POST',{...input,teams:initialTeams}),201,'Create class team');
      const teamRoute=route+'/'+teamCreated.id;
      let teamRevision=teamCreated.revision;
      const teamGet=async(token:string)=>expect(await api(token,teamRoute),200,'Team projection');
      const teamAct=async(token:string,body:Record<string,unknown>,status=201,rev=teamRevision)=>{
        const result=expect(await api(token,teamRoute+'/actions','POST',{...body,revision:rev}),status,'Team '+String(body.action));
        if(status===201)teamRevision=result.revision;return result;
      };
      assert.deepEqual((await teamGet(teacher.token)).teams,initialTeams);
      expect(await api(outsider.token,teamRoute),403,'No access before admission');
      await teamAct(teacher.token,{action:'reteam',role:'boulanger',members:[outsider.id,a.id],reviewed_transfer:true});
      const revised=await teamGet(teacher.token);
      assert.notEqual(revised.plan_hash,teamCreated.plan_hash);
      await teamAct(teacher.token,{action:'admit',plan_hash:teamCreated.plan_hash},409);
      await teamAct(teacher.token,{action:'admit',plan_hash:revised.plan_hash});
      const leadBefore=await teamGet(teacher.token);
      const teamCase=leadBefore.case_id;
      const teamTasks=await db.task.findMany({where:{organization_id:org.id,case_id:teamCase}});
      assert.equal(teamTasks.length,3);
      const leadTask=teamTasks.find(t=>t.owner_user_id===outsider.id)!;assert.ok(leadTask);
      const av=await teamGet(a.token),ov=await teamGet(outsider.token);
      assert.equal(av.team_size,2);assert.equal(ov.team_size,2);assert.deepEqual(av.steps,ov.steps);
      assert.deepEqual(av.fragments,ov.fragments);
      assert.ok(!JSON.stringify(av).includes(outsider.id));assert.ok(!JSON.stringify(ov).includes(a.id));
      assert.equal(av.teams,undefined);assert.equal(av.roster_history,undefined);
      await teamAct(a.token,{action:'reteam',role:'boulanger',members:[a.id],reviewed_transfer:true},403);
      await teamAct(a.token,{action:'submit',step_id:'phase-1',text:'Travail de groupe fictif'});
      assert.equal(step(await teamGet(outsider.token),'phase-1').submission.text,'Travail de groupe fictif');
      await teamAct(outsider.token,{action:'submit',step_id:'phase-1',text:'Double remise'},409);
      // Simulate an inactive lead. The teacher can replace them even though ordinary
      // teacher actions require the full active roster. New lead is still checked by Worlds.
      await db.userAccount.update({where:{id:outsider.id},data:{status:'disabled'}});
      try{
        await teamAct(teacher.token,{action:'advance'},403);
        await teamAct(teacher.token,{action:'reteam',role:'boulanger',members:[a.id,viewer.id],reviewed_transfer:true},403);
        await teamAct(teacher.token,{action:'reteam',role:'boulanger',members:[a.id,b.id],reviewed_transfer:true},400);
        const prior=teamRevision;
        await teamAct(teacher.token,{action:'reteam',role:'boulanger',members:[a.id],reviewed_transfer:true});
        await teamAct(teacher.token,{action:'reteam',role:'boulanger',members:[a.id,outsider.id],reviewed_transfer:true},409,prior);
      }finally{await db.userAccount.update({where:{id:outsider.id},data:{status:'active'}});}
      expect(await api(outsider.token,teamRoute),403,'Removed team member denied even after account reactivation');
      expect(await api(outsider.token,teamRoute+'/actions','POST',{action:'submit',revision:teamRevision,step_id:'phase-1',text:'Forbidden'}),403,'Removed team member cannot submit');
      const newOwner=await db.task.findUniqueOrThrow({where:{id:leadTask.id}});
      assert.equal(newOwner.owner_user_id,a.id);assert.equal(newOwner.status,'IN_PROGRESS');
      assert.equal(step(await teamGet(a.token),'phase-1').submission.status,'revise');
      assert.equal((await teamGet(teacher.token)).roster_history.length,2);
      await teamAct(a.token,{action:'submit',step_id:'phase-1',text:'Travail revu après remplacement'});
      await teamAct(teacher.token,{action:'review',step_id:'phase-1',accepted:true,feedback:'Remise commune revue'});
      const complete=await db.task.findUniqueOrThrow({where:{id:leadTask.id}});
      assert.equal(complete.status,'COMPLETED');
      await teamAct(teacher.token,{action:'reteam',role:'boulanger',members:[outsider.id],reviewed_transfer:true});
      assert.equal((await db.task.findUniqueOrThrow({where:{id:leadTask.id}})).owner_user_id,a.id); // historical owner preserved
      await teamAct(teacher.token,{action:'cancel'});
      console.log('EDU_PHASE5_CHECK shared-role-reassignment-private-roster-native-owner-history PASS');

      // Same-IP login wave: 30 distinct users via the actual HTTP auth controller.
      // Five concurrent requests per wave: PGlite has one multiplexed Prisma connection.
      // The opt-in qualification bucket is separate from the untouched default bucket.
      process.env.ORGO_EDU_CLASSROOM_AUTH_LIMIT='60';
      const classUsers:Array<{id:string;email:string}>=[];
      for(let i=0;i<30;i++){
        const user=await db.userAccount.create({data:{organization_id:org.id,email:'class-'+i+'@example.test',display_name:'Fictif '+i,password_hash,auth_provider:'local',status:'active'}});
        await db.userRoleAssignment.create({data:{user_id:user.id,role_id:pupilRole,scope_type:'global',assigned_at:new Date()}});
        classUsers.push(user);
      }
      const sessions:string[]=[];
      for(let offset=0;offset<classUsers.length;offset+=5){
        sessions.push(...await Promise.all(classUsers.slice(offset,offset+5).map(async user=>{
          const login=expect(await api('','auth/login','POST',{organization:org.slug,email:user.email,password}),201,'Class login '+user.email);
          assert.ok(login.token);return login.token as string;
        })));
      }
      assert.equal(new Set(sessions).size,30);
      for(let i=0;i<sessions.length;i++){
        const me=expect(await api(sessions[i],'auth/me'),200,'Class auth/me');assert.equal(me.actorUserId,classUsers[i].id);
      }
      // Per-account limit is maintained even when the shared-IP window is enlarged.
      const blocked='blocked@example.test';
      const attempt=async()=>api('','auth/login','POST',{organization:org.slug,email:blocked,password:'not-a-real-password'});
      // Run a real series; only the final 429 is required. If a minute boundary is
      // crossed, subsequent attempts still remain below the explicit 60-IP bound.
      let blockedByPolicy=false;
      for(let i=0;i<11;i++){const response=await attempt();assert.ok([401,429].includes(response.status));if(response.status===429){blockedByPolicy=true;break;}}
      assert.ok(blockedByPolicy,'Account throttling must remain active');
      assert.ok(await db.rateLimitBucket.count({where:{key:{startsWith:'login-account:'}}})>=30,'Hashed account buckets persisted');
      console.log('EDU_PHASE5_CHECK thirty-distinct-http-logins-and-account-throttle PASS');
      if(process.env.ORGO_EDU_E2E_BROWSER==='1'){
        await browserClassroomFixture({base,port:await unusedLoopbackPort(),org:org.slug,password,draftFile:mustEnv('ORGO_EDU_E2E_PLAN'),world,release,teacher,a,b,c,colleague:outsider});
      }
      delete process.env.ORGO_EDU_CLASSROOM_AUTH_LIMIT;
    }

    // Frozen store revocation is exercised by a fresh owner process, not by mutating real state.
    await stopPeer(peer);peer=undefined;
    members.find(m=>m.user_id===b.id)!.is_active=false;
    writeFileSync(statePath,JSON.stringify(store));
    peer=await startPeer(worldsRoot,peerEnv);
    expect(await api(b.token,session),403,'Revoked member denied');
    expect(await api(teacher.token,route,'POST',input),403,'Revoked participant prevents approval');
    log('world-membership-revocation-after-owner-restart');
  }finally{
    await stopPeer(peer);
    if(app)await app.close();
    for(const key of qualificationKeys){const old=original[key];if(old===undefined)delete process.env[key];else process.env[key]=old;}
    rmSync(temp,{force:true,recursive:true});
  }
});
