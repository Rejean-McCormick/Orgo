// 10A fixture only: one credential per process, actual owner Prisma classes.
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {writeFileSync,existsSync} from 'node:fs';
import {setTimeout as sleep} from 'node:timers/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {checkPrisma} from './prisma_check.mjs';
const [root,phase,marker,ready,release]=process.argv.slice(2);
const roles={api:'fixture_api',worker:'fixture_worker',hold:'fixture_api'};
const facts={}; const pass=(k)=>{facts[k]=true;console.log('CHECK '+k+' PASS');};
let db;
try {
  assert.ok(Object.hasOwn(roles,phase));assert.match(marker,/^[a-f0-9]{32}$/);
  const url=new URL(process.env.DATABASE_URL);
  assert.equal(url.protocol,'postgresql:');assert.equal(url.hostname,'127.0.0.1');assert.equal(url.pathname,'/fixture_source');assert.equal(url.username,roles[phase]);assert.match(url.password,/^[a-f0-9]{64}$/);assert.ok(url.port);
  const {req}=checkPrisma(root);globalThis.fetch=async()=>{throw Error('fixture fetch forbidden');};req('reflect-metadata');
  const src=async rel=>{const m=await import(pathToFileURL(path.join(root,'apps/api/src/orgo',rel)).href);return {...m.default,...m};};
  const {Database,Commands}=await src('platform/database.ts');
  db=new Database({datasources:{db:{url:process.env.DATABASE_URL}}});
  const [g]=await db.$queryRaw`SELECT current_user::text AS role, current_database()::text AS name, shobj_description(oid,'pg_database') AS marker, current_setting('server_version_num') AS version FROM pg_database WHERE datname=current_database()`;
  assert.equal(g.role,roles[phase]);assert.equal(g.name,'fixture_source');assert.equal(g.marker,'ops09-'+marker);assert.equal(Math.floor(Number(g.version)/10000),16);pass('prisma_identity');
  if(phase==='hold'){
    writeFileSync(ready,'ready',{flag:'wx'});
    const deadline=Date.now()+90000;while(!existsSync(release)&&Date.now()<deadline)await sleep(100);
    assert.ok(existsSync(release),'release missing');
    await assert.rejects(()=>db.organization.count());pass('revoked_prisma_session');
  }else{
    const {IdentityService,passwordHash}=await src('modules/identity/identity.service.ts');
    const ident=new IdentityService(db);
    if(phase==='api'){
      const {WorkService}=await src('modules/work/work.service.ts');
      const {OperationsService}=await src('modules/integrations/operations.service.ts');
      const work=new WorkService(db),ops=new OperationsService(db,work),commands=new Commands(db);
      assert.equal(await db.organization.count(),2);
      assert.equal((await db.outboxMessage.updateMany({where:{type:'fixture.never-dispatch'},data:{status:'DEAD'}})).count,2);
      const permission=await db.permission.upsert({where:{code:'*'},create:{code:'*',description:'Fixture only'},update:{}});
      const identities=[];
      for(const letter of ['a','b']){
        const org=await db.organization.findUniqueOrThrow({where:{slug:'fixture-'+letter}});
        const task=await db.task.findFirstOrThrow({where:{organization_id:org.id}});
        const email=letter+'@example.test',password='fixture-'+randomUUID();
        const user=await db.userAccount.create({data:{organization_id:org.id,email,display_name:'Fixture '+letter,password_hash:await passwordHash(password),auth_provider:'local',status:'active'}});
        const role=await db.role.create({data:{organization_id:org.id,code:'fixture-admin',display_name:'Fixture admin',description:'Fixture',is_system_role:true}});
        await db.rolePermission.create({data:{role_id:role.id,permission_id:permission.id,granted_at:new Date()}});
        await db.userRoleAssignment.create({data:{user_id:user.id,role_id:role.id,scope_type:'global',assigned_at:new Date()}});
        const login=await ident.login(org.slug,email,password);const ctx=await ident.authenticate(login.token,{idempotency:'ops10a-patch'});assert.equal(ctx.organizationId,org.id);
        identities.push({org:org.id,task:task.id,ctx});
      }
      const [a,b]=identities;await assert.rejects(()=>work.getTask(b.ctx,a.task),e=>e?.code==='NOT_FOUND');pass('owner_identity_tenant_boundary');
      const old=await work.getTask(a.ctx,a.task),patch={title:'Fixture 10A owner mutation'};
      const mutate=()=>commands.run(a.ctx,'fixture.patch',{id:a.task,patch,revision:old.revision},tx=>work.patchTask(a.ctx,a.task,patch,old.revision,tx));
      const results=await Promise.all([mutate(),mutate()]);assert.equal(results[0].id,results[1].id);assert.equal((await work.getTask(a.ctx,a.task)).revision,old.revision+1);pass('owner_idempotent_concurrency');
      const before=await work.getTask(a.ctx,a.task),events=await db.workEvent.count();
      await assert.rejects(()=>commands.run({...a.ctx,idempotencyKey:'ops10a-rollback'},'fixture.rollback',{},async tx=>{await work.patchTask(a.ctx,a.task,{title:'must rollback'},before.revision,tx);throw Error('fixture forced rollback');}),/fixture forced rollback/);
      assert.equal((await work.getTask(a.ctx,a.task)).title,before.title);assert.equal(await db.workEvent.count(),events);assert.equal(await db.idempotencyRecord.count({where:{key:'ops10a-rollback'}}),0);pass('owner_rollback');
      for(const [i,x] of identities.entries()){
        const op=await db.$transaction(tx=>ops.request(x.ctx,{provider:'koa',operation:'fixture-only',request:{},subject_type:'task',subject_id:x.task},'ops10a-'+i,tx));
        const msg=await db.outboxMessage.findFirstOrThrow({where:{aggregate_id:op.id,type:'integration'}});
        assert.equal(msg.status,'PENDING');await db.outboxMessage.update({where:{id:msg.id},data:{available_at:new Date(i)}});
      }
      assert.equal(await db.integrationOperation.count({where:{status:'PENDING'}}),2);pass('owner_outbox_requests');
    }else{
      const {OutboxWorker}=await src('platform/outbox/worker.service.ts');const worker=new OutboxWorker(db,{process(){throw Error('fixture intake forbidden');}},ident);
      let calls=0;for(const k of Object.keys(worker.adapters))worker.adapters[k]={async execute(){throw Error('fixture provider forbidden');}};
      worker.adapters.koa={async execute(r){calls++;assert.equal(r.operation,'fixture-only');assert.equal(r.idempotency_key,`${r.organization_id}:${r.operation_id}`);return {status:'succeeded',external_reference:'fixture-'+randomUUID(),data:{validated:true}};}};
      const rows=await db.outboxMessage.findMany({where:{type:'integration',status:'PENDING'},orderBy:{available_at:'asc'}});assert.equal(rows.length,2);
      let picked;await db.$transaction(async tx=>{await tx.$queryRaw`SELECT id FROM outbox_messages WHERE id=${rows[0].id}::uuid FOR UPDATE`;picked=await worker.claim();assert.equal(picked?.id,rows[1].id);},{timeout:20000});pass('owner_skip_locked');
      await worker.handle(picked);const next=await worker.claim();assert.equal(next?.id,rows[0].id);await worker.handle(next);
      assert.equal(calls,2);assert.equal(await db.outboxMessage.count({where:{type:'integration',status:'SUCCEEDED'}}),2);assert.equal(await db.integrationOperation.count({where:{status:'SUCCEEDED'}}),2);pass('owner_mock_delivery');
    }
  }
  console.log('OPS09_EVIDENCE '+JSON.stringify(facts));
}catch(e){console.log('OPS10A_ERROR '+JSON.stringify({name:typeof e?.name==='string'&&/^[A-Za-z][A-Za-z0-9_]{0,80}$/.test(e.name)?e.name:'Error',code:typeof e?.code==='string'&&/^[A-Z][A-Z0-9_]{1,80}$/.test(e.code)?e.code:null,locations:[...new Set((e?.stack||'').match(/(?:role_probe\.mjs|[A-Za-z0-9_.-]+\.service\.ts|database\.ts):\d+:\d+/g)||[])].slice(0,10)}));process.exitCode=1;}
finally{if(db)await db.$disconnect();}
