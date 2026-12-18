import { Inject, Injectable } from '@nestjs/common';
import { randomUUID } from 'node:crypto';
import type { Task, TandemEducationSession } from '@prisma/client';
import { Commands, Database, json, lock, recordEvent, Tx } from '../../platform/database';
import { DomainError, ExecutionContext, hash, parse, requirePermission } from '../../platform/contracts';
import { WorkService, educationWorkContext, educationMarker } from '../work/public';
import { Artifact, actionSchema, createSchema, Plan, planSchema, validatePlan, Teams, roleTeams, validateTeams } from './education.contract';
import { worldScope } from './world-peer';

type Submission={text:string;tool?:string;artifact?:Artifact;status:'pending'|'accepted'|'revise';feedback?:string};
type OfferState={artifact?:Artifact;status:'requested'|'accepted'|'declined'|'submitted'|'completed'|'cancelled';text?:string;feedback?:string};
type Help={id:string;requester:string;step_id:string;text:string;helper?:string;status:'open'|'proposed'|'accepted'|'closed'|'declined'|'cancelled';note?:string};
type RosterChange={role:string;before:string[];after:string[];revision:number};
type State={assignments:Record<string,string>;teams?:Teams;roster_history?:RosterChange[]; tasks:Record<string,string>; submissions:Record<string,Submission>; shared:string[]; offers:Record<string,OfferState>; help:Help[]};
const conflict=(message:string):never=>{throw new DomainError('EDUCATION_CONFLICT',message,409);};
const forbid=():never=>{throw new DomainError('EDUCATION_FORBIDDEN','Education action not authorized',403);};
const findOrFail=<T>(v:T|undefined):T=>{if(v===undefined)throw new DomainError('EDUCATION_NOT_FOUND','Session resource not found',404);return v;};
const teacherActions=new Set(['admit','review','offer_review','offer_finish','help_review','advance','close','cancel','reteam']);
const scope=(world_id:string)=>({access_scope_type:'custom' as const,access_scope_reference:world_id});

@Injectable()
export class EducationService{
  constructor(@Inject(Database) private readonly db:Database,@Inject(Commands) private readonly commands:Commands,@Inject(WorkService) private readonly work:WorkService){}
  private async active(ctx:ExecutionContext,tx:Tx,ids:string[]){
    if(process.env.ORGO_EDUCATION_RUNTIME!=='local-qualification'||ctx.actorType!=='user'||!ctx.actorUserId)forbid();
    const wanted=[...new Set([ctx.actorUserId!,...ids])];
    if(await tx.userAccount.count({where:{id:{in:wanted},organization_id:ctx.organizationId,status:'active'}})!==wanted.length)forbid();
  }
  private teacher(ctx:ExecutionContext,world:string){
    requirePermission(ctx,'education:write');
    for(const permission of ['work:read','work:write','work:restricted'])this.work.assertAccess(ctx,scope(world),permission);
  }
  private async load(ctx:ExecutionContext,id:string,tx:Tx=this.db){
    const row=await tx.tandemEducationSession.findFirst({where:{id,organization_id:ctx.organizationId}});
    if(!row)throw new DomainError('EDUCATION_NOT_FOUND','Session not found',404);
    return row;
  }
  private plan(row:TandemEducationSession){return parse(planSchema,row.plan);}
  private state(row:TandemEducationSession){return row.state as unknown as State;}
  private participants(s:State){return Object.values(roleTeams(s.assignments,s.teams)).flat();}
  private owns(s:State,role:string,actor:string){return roleTeams(s.assignments,s.teams)[role]?.includes(actor)??false;}
  private busy(p:Plan,s:State,actor:string){
    const team=p.roles.find(r=>this.owns(s,r,actor));
    const colleagues=team?roleTeams(s.assignments,s.teams)[team]:[actor];
    return s.help.some(h=>!!h.helper&&colleagues.includes(h.helper)&&['proposed','accepted'].includes(h.status))||
      p.offers.some(o=>this.owns(s,o.role,actor)&&['requested','accepted','submitted'].includes(s.offers[o.id]?.status));
  }
  private async access(ctx:ExecutionContext,row:TandemEducationSession,tx:Tx,teacherOnly=false,all=false){
    const s=this.state(row), teacher=row.teacher_id===ctx.actorUserId;
    if(teacher){this.teacher(ctx,row.world_id);}
    else{
      if(teacherOnly||!this.participants(s).includes(ctx.actorUserId??''))forbid();
      requirePermission(ctx,'education:read');
    }
    await this.active(ctx,tx,all?this.participants(s):[]);
    await worldScope(ctx,row,teacher,all?this.participants(s):[]);
    return teacher;
  }
  async create(ctx:ExecutionContext,raw:unknown){
    const input=parse(createSchema,raw);
    validatePlan(input.plan,input.assignments);
    const teams=validateTeams(input.plan,input.assignments,input.teams);
    const participants=Object.values(teams).flat();
    if(participants.includes(ctx.actorUserId??''))forbid();
    this.teacher(ctx,input.world_id);
    await this.active(ctx,this.db,participants);await worldScope(ctx,input,true,participants);
    return this.commands.run(ctx,'education.create',input,async tx=>{
      await this.active(ctx,tx,participants);await worldScope(ctx,input,true,participants);
      const state:State={assignments:input.assignments,teams,tasks:{},submissions:{},shared:[],offers:{},help:[]};
      const plan_hash=hash({plan:input.plan,assignments:input.assignments,teams,world_id:input.world_id,release_id:input.release_id});
      const row=await tx.tandemEducationSession.create({data:{organization_id:ctx.organizationId,teacher_id:ctx.actorUserId!,world_id:input.world_id,release_id:input.release_id,status:'reviewed',plan_hash,plan:json(input.plan),state:json(state)}});
      await recordEvent(tx,ctx,'education_session',row.id,'EducationPlanReviewed',{plan_hash});
      return {id:row.id,revision:row.revision,plan_hash,status:row.status};
    });
  }
  private async taskMap(ctx:ExecutionContext,row:TandemEducationSession,state:State,tx:Tx){
    const ids=Object.values(state.tasks);
    const tasks=ids.length?await tx.task.findMany({where:{id:{in:ids},organization_id:ctx.organizationId,case_id:row.case_id}}):[];
    if(tasks.length!==ids.length||tasks.some(t=>(t.metadata as Record<string,unknown>)[educationMarker]!==row.id))conflict('Canonical work mapping invalid');
    return new Map(Object.entries(state.tasks).map(([step,id])=>[step,findOrFail(tasks.find(t=>t.id===id))]));
  }
  private isReady(p:Plan,state:State,step:Plan['steps'][number],tasks:Map<string,Task>){
    return step.depends_on.every(d=>tasks.get(d)?.status==='COMPLETED')&&
      p.joins.filter(j=>j.unlock_step===step.id).every(j=>j.fragment_ids.every(f=>state.shared.includes(f)));
  }
  private finished(p:Plan,state:State,actor:string,tasks:Map<string,Task>){
    const own=p.steps.filter(s=>this.owns(state,s.role,actor));
    return own.length>0&&own.every(s=>tasks.get(s.id)?.status==='COMPLETED');
  }
  private async advance(ctx:ExecutionContext,row:TandemEducationSession,p:Plan,state:State,tasks:Map<string,Task>,tx:Tx){
    const workCtx=educationWorkContext(ctx,row.id);
    for(const step of p.steps){
      const task=findOrFail(tasks.get(step.id));
      if(task.status==='PENDING'&&this.isReady(p,state,step,tasks)){
        tasks.set(step.id,await this.work.changeTaskStatus(workCtx,task.id,'IN_PROGRESS',task.revision,tx,'Education dependencies validated'));
      }
    }
  }
  async get(ctx:ExecutionContext,id:string){
    return this.db.$transaction(async tx=>{
      const row=await this.load(ctx,id,tx), teacher=await this.access(ctx,row,tx);
      if(!teacher&&row.status==='reviewed')forbid();
      const p=this.plan(row),s=this.state(row),tasks=await this.taskMap(ctx,row,s,tx);
      const actor=ctx.actorUserId!;
      const own=(role:string)=>this.owns(s,role,actor);
      const steps=p.steps.filter(x=>teacher||own(x.role)).map(x=>({
        id:x.id,role:x.role,instruction:x.instruction,kind:x.kind,curriculum_ids:x.curriculum_ids,status:tasks.get(x.id)?.status??'NOT_ADMITTED',
        submission:s.submissions[x.id]??null,activities:p.activities.filter(a=>a.step_id===x.id),
        resources:(teacher||(row.status==='active'&&['IN_PROGRESS','COMPLETED'].includes(tasks.get(x.id)?.status??'')))
          ?(p.resources??[]).filter(r=>r.step_id===x.id):[],
        waiting_for:teacher?x.depends_on.filter(d=>tasks.get(d)?.status!=='COMPLETED'):undefined,
      }));
      const fragments=p.fragments.filter(f=>teacher||own(f.holder_role)||(
        s.shared.includes(f.id)&&p.joins.some(j=>j.fragment_ids.includes(f.id)&&p.steps.some(x=>x.id===j.unlock_step&&own(x.role)&&tasks.get(x.id)?.status!=='PENDING'))
      )).map(f=>({id:f.id,content:f.content,shared:s.shared.includes(f.id),can_share:!teacher&&own(f.holder_role)&&row.status==='active'&&!s.shared.includes(f.id)}));
      const free=this.finished(p,s,actor,tasks);
      const busy=this.busy(p,s,actor);
      const offers=p.offers.filter(o=>teacher||own(o.role)&&(s.offers[o.id]||free)).map(o=>({
        ...o,state:s.offers[o.id]??null,can_request:!teacher&&free&&!busy&&(!s.offers[o.id]||s.offers[o.id].status==='cancelled')&&row.status==='active',
      }));
      const help=s.help.filter(h=>teacher||h.requester===actor||h.helper===actor||free&&!busy&&h.status==='open'&&h.requester!==actor)
        .map(h=>teacher||h.requester===actor||h.helper===actor&&['accepted','closed'].includes(h.status)?
        {...h,can_finish:!teacher&&h.helper===actor&&h.status==='accepted',requester:teacher?h.requester:undefined,helper:teacher?h.helper:undefined}:
        {id:h.id,status:h.status,can_offer:!teacher&&free&&!busy&&h.status==='open'});
      return {id:row.id,title:p.title,fiction:p.fiction,pattern:p.pattern,status:row.status,revision:row.revision,teacher,
        plan_hash:teacher?row.plan_hash:undefined,case_id:teacher?row.case_id:undefined,
        roles:teacher?s.assignments:p.roles.filter(own),
        teams:teacher?roleTeams(s.assignments,s.teams):undefined,
        roster_history:teacher?s.roster_history??[]:undefined,
        team_size:teacher?undefined:roleTeams(s.assignments,s.teams)[p.roles.find(own)!]?.length??1,
        steps,fragments,offers,help,help_enabled:p.help_enabled,
        can_close:teacher&&row.status==='active'&&p.steps.every(x=>tasks.get(x.id)?.status==='COMPLETED')};
    });
  }
  async evidence(ctx:ExecutionContext,id:string){
    return this.db.$transaction(async tx=>{
      const row=await this.load(ctx,id,tx);
      await this.access(ctx,row,tx,true);
      const p=this.plan(row),s=this.state(row),tasks=await this.taskMap(ctx,row,s,tx);
      return {format:'orgo.education-reviewed-evidence/1',session_id:id,mission_id:p.mission_id,source_version:p.source_version,
        course_id:p.course_id,revision:row.revision,automatic_grade:false,
        items:p.steps.filter(x=>tasks.get(x.id)?.status==='COMPLETED'&&s.submissions[x.id]?.status==='accepted').map(x=>({
          step_id:x.id,role:x.role,curriculum_ids:x.curriculum_ids,observation:s.submissions[x.id]?.feedback??'',review:'teacher_accepted',
        }))};
    });
  }
  async act(ctx:ExecutionContext,id:string,raw:unknown){
    const a=parse(actionSchema,raw), pre=await this.load(ctx,id);
    await this.access(ctx,pre,this.db,teacherActions.has(a.action),teacherActions.has(a.action)&&!['cancel','close','reteam'].includes(a.action));
    return this.commands.run(ctx,'education.action:'+id,a,async tx=>{
      await lock(tx,'education:'+ctx.organizationId+':'+id);
      let row=await this.load(ctx,id,tx);
      const teacher=await this.access(ctx,row,tx,teacherActions.has(a.action),teacherActions.has(a.action)&&!['cancel','close','reteam'].includes(a.action));
      if(a.revision!==row.revision)conflict('Revision changed; reload');
      if(!teacher&&teacherActions.has(a.action)||teacher&&!teacherActions.has(a.action))forbid();
      const p=this.plan(row), s=this.state(row), actor=ctx.actorUserId!, wc=educationWorkContext(ctx,id);
      let status=row.status,case_id=row.case_id,plan_hash=row.plan_hash;
      const own=(role:string)=>this.owns(s,role,actor);
      if(a.action==='reteam'){
        if(status!=='reviewed'&&status!=='active')conflict('Session not editable');
        if(!p.roles.includes(a.role)||a.members.includes(actor))forbid();
        const teams=roleTeams(s.assignments,s.teams),before=teams[a.role];
        if(JSON.stringify(before)===JSON.stringify(a.members))conflict('Team unchanged');
        if((s.roster_history?.length??0)>=100)conflict('Roster change limit');
        const nextAssignments={...s.assignments,[a.role]:a.members[0]};
        const nextTeams=validateTeams(p,nextAssignments,{...teams,[a.role]:a.members});
        const participants=Object.values(nextTeams).flat();
        if(participants.includes(actor))forbid();
        // Revalidate the changed team, not departed or other absent learners.
        // Ordinary teacher mutation still checks the full roster; multiple absences
        // can be corrected one role at a time without waiving those checks.
        await this.active(ctx,tx,a.members);await worldScope(ctx,row,true,a.members);
        if(status==='active'){
          const tasks=await this.taskMap(ctx,row,s,tx);
          for(const step of p.steps.filter(x=>x.role===a.role)){
            const task=findOrFail(tasks.get(step.id));
            if(['PENDING','IN_PROGRESS','ON_HOLD','ESCALATED'].includes(task.status)&&task.owner_user_id!==a.members[0]){
              await this.work.assign(wc,task.id,{revision:task.revision,owner_user_id:a.members[0],reason:'Education role reassignment'},tx);
            }
            // No pending answer is accepted on behalf of a newly composed team.
            if(s.submissions[step.id]?.status==='pending')
              s.submissions[step.id]={...s.submissions[step.id],status:'revise',feedback:'Équipe modifiée : vérifier et remettre le travail.'};
          }
          for(const offer of p.offers.filter(o=>o.role===a.role)){
            const value=s.offers[offer.id];
            if(value&&['requested','accepted','submitted'].includes(value.status))s.offers[offer.id]={status:'cancelled'};
          }
          const removed=before.filter(id=>!a.members.includes(id));
          for(const help of s.help)if(['open','proposed','accepted'].includes(help.status)&&
              (removed.includes(help.requester)||!!help.helper&&removed.includes(help.helper)))help.status='cancelled';
        }
        s.assignments=nextAssignments;s.teams=nextTeams;
        s.roster_history=[...(s.roster_history??[]),{role:a.role,before,after:a.members,revision:a.revision+1}];
        if(status==='reviewed')plan_hash=hash({plan:p,assignments:nextAssignments,teams:nextTeams,world_id:row.world_id,release_id:row.release_id});
        await recordEvent(tx,ctx,'education_session',id,'EducationRosterChanged',{role:a.role,revision:a.revision+1,before_count:before.length,after_count:a.members.length});
      }else if(a.action==='admit'){
        if(status!=='reviewed'||a.plan_hash!==row.plan_hash)conflict('Review fingerprint does not match');
        const parent=await this.work.createCase(wc,{...scope(row.world_id),title:'Séance pédagogique',label:'2.11',visibility:'RESTRICTED',metadata:{[educationMarker]:id}},tx);
        case_id=parent.id;
        for(const step of p.steps){
          const task=await this.work.createTask(wc,{...scope(row.world_id),case_id,title:'Activité pédagogique',type:'education',category:'request',label:'2.11',visibility:'RESTRICTED',owner_user_id:s.assignments[step.role],metadata:{[educationMarker]:id}},tx);
          s.tasks[step.id]=task.id;
        }
        await this.work.changeCaseStatus(wc,parent.id,'in_progress',parent.revision,tx);
        status='active';
        row={...row,case_id};
        await this.advance(ctx,row,p,s,await this.taskMap(ctx,row,s,tx),tx);
      }else if(a.action==='cancel'&&status==='reviewed'){status='cancelled';}
      else{
        if(status!=='active')conflict('Session not active');
        const tasks=await this.taskMap(ctx,row,s,tx);
        const free=this.finished(p,s,actor,tasks);
        const busy=this.busy(p,s,actor);
        switch(a.action){
          case 'submit':{
            const step=findOrFail(p.steps.find(x=>x.id===a.step_id));
            if(!own(step.role))forbid();
            if(tasks.get(step.id)?.status!=='IN_PROGRESS'||s.submissions[step.id]?.status==='pending')conflict('Step unavailable');
            if(a.tool&&!p.activities.some(x=>x.step_id===step.id&&x.tool===a.tool))forbid();
            if(a.artifact&&(!a.tool||a.artifact.tool!==a.tool))forbid();
            s.submissions[step.id]={text:a.text,tool:a.tool,artifact:a.artifact,status:'pending'};break;
          }
          case 'review':{
            const task=findOrFail(tasks.get(a.step_id)),submission=findOrFail(s.submissions[a.step_id]);
            if(task.status!=='IN_PROGRESS'||submission.status!=='pending')conflict('Submission not pending');
            s.submissions[a.step_id]={...submission,status:a.accepted?'accepted':'revise',feedback:a.feedback};
            if(a.accepted){
              tasks.set(a.step_id,await this.work.changeTaskStatus(wc,task.id,'COMPLETED',task.revision,tx,'Teacher review accepted'));
              for(const h of s.help)if(h.step_id===a.step_id&&!['closed','declined','cancelled'].includes(h.status))h.status='cancelled';
              await this.advance(ctx,row,p,s,tasks,tx);
            }break;
          }
          case 'share_fragment':{
            const f=findOrFail(p.fragments.find(x=>x.id===a.fragment_id));if(!own(f.holder_role))forbid();
            if(s.shared.includes(f.id))conflict('Fragment already shared');
            s.shared.push(f.id);
            // No learner Work mutation: teacher must validate the next pending transition.
            break;
          }
          case 'offer_request':{
            const o=findOrFail(p.offers.find(x=>x.id===a.offer_id));
            if(!own(o.role)||!free)forbid();if(busy||(s.offers[o.id]&&s.offers[o.id].status!=='cancelled'))conflict('Optional activity already active');
            s.offers[o.id]={status:'requested'};break;
          }
          case 'offer_review':{
            const o=findOrFail(s.offers[a.offer_id]);if(o.status!=='requested')conflict('Not requested');
            o.status=a.accepted?'accepted':'declined';break;
          }
          case 'offer_submit':{
            const o=findOrFail(p.offers.find(x=>x.id===a.offer_id));if(!own(o.role))forbid();
            const v=findOrFail(s.offers[o.id]);if(v.status!=='accepted')conflict('Challenge not accepted');
            if(a.artifact&&a.artifact.tool!==o.tool)forbid();
            v.status='submitted';v.text=a.text;v.artifact=a.artifact;break;
          }
          case 'offer_finish':{
            const v=findOrFail(s.offers[a.offer_id]);if(v.status!=='submitted')conflict('No challenge submission');
            v.status=a.accepted?'completed':'accepted';v.feedback=a.feedback;break;
          }
          case 'help_request':{
            const step=findOrFail(p.steps.find(x=>x.id===a.step_id));
            if(!p.help_enabled||!own(step.role)||tasks.get(step.id)?.status!=='IN_PROGRESS')forbid();
            if(s.help.length>=100||s.help.some(h=>h.requester===actor&&['open','proposed','accepted'].includes(h.status)))conflict('Help already requested');
            s.help.push({id:randomUUID(),requester:actor,step_id:step.id,text:a.text,status:'open'});break;
          }
          case 'help_offer':{
            const h=findOrFail(s.help.find(h=>h.id===a.help_id));
            if(!p.help_enabled||!free||busy||h.requester===actor||h.status!=='open')forbid();
            h.helper=actor;h.status='proposed';break;
          }
          case 'help_review':{
            const h=findOrFail(s.help.find(h=>h.id===a.help_id));if(h.status!=='proposed')conflict('Help not proposed');
            h.status=a.accepted?'accepted':'declined';break;
          }
          case 'help_finish':{
            const h=findOrFail(s.help.find(h=>h.id===a.help_id));if(h.helper!==actor||h.status!=='accepted')forbid();
            h.status='closed';h.note=a.text;break;
          }
          case 'advance':break;
          case 'close':
          case 'cancel':{
            if(a.action==='close'&&!p.steps.every(x=>tasks.get(x.id)?.status==='COMPLETED'))conflict('Required work not completed');
            if(a.action==='cancel')for(const t of tasks.values()){
              let current=t;
              if(current.status==='IN_PROGRESS')current=await this.work.changeTaskStatus(wc,t.id,'ON_HOLD',current.revision,tx,'Session cancelled');
              if(['PENDING','ON_HOLD'].includes(current.status))await this.work.changeTaskStatus(wc,t.id,'CANCELLED',current.revision,tx,'Session cancelled');
              else if(current.status==='ESCALATED')await this.work.changeTaskStatus(wc,t.id,'FAILED',current.revision,tx,'Session cancelled');
            }
            const parent=await this.work.getCase(wc,case_id!,tx);
            await this.work.changeCaseStatus(wc,parent.id,a.action==='close'?'resolved':'archived',parent.revision,tx);
            for(const o of Object.values(s.offers))if(['requested','accepted','submitted'].includes(o.status))o.status='cancelled';
            for(const h of s.help)if(['open','proposed','accepted'].includes(h.status))h.status='cancelled';
            status=a.action==='close'?'closed':'cancelled';break;
          }
        }
        if(teacher&&status==='active')await this.advance(ctx,row,p,s,tasks,tx);
      }
      const updated=await tx.tandemEducationSession.updateMany({where:{id,organization_id:ctx.organizationId,revision:a.revision},data:{status,case_id,plan_hash,state:json(s),revision:{increment:1}}});
      if(updated.count!==1)conflict('Revision changed');
      await recordEvent(tx,ctx,'education_session',id,'EducationAction',{action:a.action,revision:a.revision+1});
      // Never store private content in the generic idempotency response or Work events.
      return {id,status,revision:a.revision+1};
    });
  }
}
