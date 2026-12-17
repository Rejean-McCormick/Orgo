import { requireWorker } from '../../platform/runtime-admission';
import { z } from 'zod';
import { Commands, Database } from '../../platform/database';
import { type ExecutionContext } from '../../platform/contracts';
import { OperationsService } from './operations.service';
import { KSM_OPERATION, KSM_UNIVERSE, ksmRoutes, status } from '../../integrations/konnaxion/ksm-routes';

const eventStatus=z.object({from:status,to:status}).passthrough();
const meta=(v:unknown)=>v&&typeof v==='object'&&!Array.isArray(v)?v as Record<string,unknown>:{};

export async function publishKsmTaskEvents(db:Database, commands:Commands, operations:OperationsService) {
  const routes=ksmRoutes();
  let queued=0;
  for(const route of routes) {
    if(queued>=32) break; // bounded, does not starve the general outbox
    const org=await db.organization.findFirst({where:{id:route.organization_id,slug:route.slug,status:'active'},select:{id:true}});
    if(!org) continue;
    const taskIds=Object.keys(route.tasks);
    const rows=await db.task.findMany({where:{organization_id:org.id,id:{in:taskIds}},select:{id:true,case_id:true,metadata:true}});
    const valid=new Set(rows.filter(t=>{
      const r=route.tasks[t.id], m=meta(t.metadata);
      return r&&t.case_id===r.case_id&&m.synthetic===true&&m.review_only===true&&m.universe_key===KSM_UNIVERSE&&m.world_key===route.world_key&&m.scenario_topic_ref===route.world_key+'-'+r.checkpoint.toLowerCase()&&m.step_ref===r.step_ref;
    }).map(t=>t.id));
    if(valid.size!==taskIds.length) continue; // fail closed on changes in the bound tenant
    const done=await db.integrationOperation.findMany({where:{organization_id:org.id,provider:'konnaxion',operation:KSM_OPERATION},select:{idempotency_key:true}});
    const ids=done.map(x=>x.idempotency_key).filter(x=>/^ksm-event:[0-9a-f-]{36}$/.test(x)).map(x=>x.slice(10));
    const events=await db.workEvent.findMany({
      where:{organization_id:org.id,aggregate_type:'task',aggregate_id:{in:[...valid]},event_type:'TaskStatusChanged',id:{notIn:ids}},
      orderBy:[{created_at:'asc'},{id:'asc'}],take:32-queued,
    });
    for(const ev of events) {
      const value=eventStatus.safeParse(ev.payload);
      if(!value.success||value.data.from===value.data.to) continue;
      const t=route.tasks[ev.aggregate_id];
      const key='ksm-event:'+ev.id;
      const ctx:ExecutionContext={organizationId:org.id,actorUserId:null,actorType:'system',
        permissions:['work:read','work:restricted','integrations:write'],roleIds:[],
        source:'api',worldKey:route.world_key,correlationId:'ksm-event:'+ev.id,idempotencyKey:key,causationId:ev.id};
      const input={provider:'konnaxion',operation:KSM_OPERATION,subject_type:'task',subject_id:ev.aggregate_id,
        request:{external_reference:'ksm:task-event:'+ev.id,demo_id:KSM_UNIVERSE,checkpoint:t.checkpoint,
          synthetic:true,epistemic_status:'synthetic_demo_fixture',authority_note:'Synthetic Orgo task status only; no institutional validation.',
          summary:{kind:'TaskStatusChanged',event_id:ev.id,occurred_at:ev.created_at.toISOString(),from:value.data.from,to:value.data.to,
            world_key:route.world_key,case_id:t.case_id,topic_id:t.topic_id,task_id:ev.aggregate_id,step_ref:t.step_ref,release_id:String(route.release_id)}}};
      // Native Commands and OperationsService own the transaction, persistence and outbox.
      await requireWorker(); // KSM: verify admission before each native write
      await commands.run(ctx,KSM_OPERATION,input,tx=>operations.request(ctx,input,key,tx));
      queued++;
    }
  }
  return queued;
}
