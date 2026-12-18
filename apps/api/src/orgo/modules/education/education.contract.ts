import { z } from 'zod';
import { DomainError, uuid } from '../../platform/contracts';
const id=z.string().regex(/^[a-z][a-z0-9-]{0,99}$/).refine(v=>!['constructor','prototype','tostring','valueof','hasownproperty'].includes(v));
const text=z.string().trim().min(1).max(4000);
const tool=z.enum(['kolor','karacter','khorus','konstellation']);
export const artifactSchema=z.object({format:z.literal('koa.education-artifact/1'),tool,summary:z.string().trim().min(1).max(2000),status:z.literal('candidate')}).strict();
export type Artifact=z.infer<typeof artifactSchema>;
const step=z.object({id,role:id,instruction:text,kind:id,depends_on:z.array(id).max(40),curriculum_ids:z.array(z.string().max(200)).max(40),validation:z.literal('human_review')}).strict();
const offer=z.object({id,role:id,after:z.array(id).min(1).max(40),instruction:text,kind:z.literal('challenge'),tool:tool.nullable()}).strict();
// Teacher-reviewed resource references; no embeds, scripts or credentials.
const publicKristal=z.string().max(700).refine(value=>{
  try{
    const u=new URL(value);
    if(u.protocol!=='https:'||u.username||u.password||u.hash||!/^\/kristals-publics(?:\/index\.html|\/)?$/.test(u.pathname))return false;
    const keys=[...u.searchParams.keys()];
    return keys.length===2&&keys.includes('k')&&keys.includes('r')&&
      ['k','r'].every(key=>/^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$/.test(u.searchParams.get(key)??''));
  }catch{return false;}
},'Expected public Kristal revision URL');
const resourceBase={id,step_id:id,title:z.string().trim().min(1).max(160)};
export const resourceSchema=z.discriminatedUnion('kind',[
  z.object({...resourceBase,kind:z.literal('reference'),text}).strict(),
  z.object({...resourceBase,kind:z.literal('hint'),text}).strict(),
  z.object({...resourceBase,kind:z.literal('team'),role:id,text}).strict(),
  z.object({...resourceBase,kind:z.literal('support'),text}).strict(),
  z.object({...resourceBase,kind:z.literal('youtube'),video_id:z.string().regex(/^[A-Za-z0-9_-]{11}$/)}).strict(),
  z.object({...resourceBase,kind:z.literal('kristal'),url:publicKristal}).strict(),
]);
export const planSchema=z.object({
  format:z.literal('koa.education-plan/1'),mission_id:id,source_version:z.string().min(1).max(40),title:text,fiction:text,pattern:z.union([id,z.literal('prototype')]),
  course_id:z.string().max(200).nullable(),roles:z.array(id).min(1).max(40),steps:z.array(step).min(1).max(80),
  fragments:z.array(z.object({id,holder_role:id,content:text}).strict()).max(80),
  joins:z.array(z.object({id,fragment_ids:z.array(id).min(1).max(40),unlock_step:id}).strict()).max(80),
  activities:z.array(z.object({step_id:id,tool,instruction:text,fallback:text}).strict()).max(80),
  offers:z.array(offer).max(100),help_enabled:z.boolean(),
  resources:z.array(resourceSchema).max(160).optional(),
}).strict();
export type Plan=z.infer<typeof planSchema>;
const learnerUuid=uuid.transform(v=>v.toLowerCase());
const members=z.array(learnerUuid).min(1).max(40);
export const createSchema=z.object({world_id:uuid,release_id:uuid,plan:planSchema,assignments:z.record(learnerUuid),teams:z.record(members).optional(),reviewed:z.literal(true)}).strict();
export type Teams=Record<string,string[]>;
/** The first member is the canonical Work owner; all members share the role's activity.
 * Old sessions have one learner per role and require no physical migration.
 */
export function roleTeams(assignments:Record<string,string>,teams?:Teams):Teams{
  return teams??Object.fromEntries(Object.entries(assignments).map(([role,actor])=>[role,[actor]]));
}
export function validateTeams(p:Plan,assignments:Record<string,string>,teams?:Teams):Teams{
  const result=roleTeams(assignments,teams);
  const ids=Object.values(result).flat();
  if(Object.keys(result).length!==p.roles.length||!p.roles.every(r=>Object.prototype.hasOwnProperty.call(result,r)&&result[r].length>0&&result[r][0]===assignments[r])||
     ids.length>40||new Set(ids).size!==ids.length)
    throw new DomainError('INVALID_EDUCATION_TEAMS','Invalid team membership, duplicate learner or class limit');
  return result;
}
export const actionSchema=z.discriminatedUnion('action',[
  z.object({action:z.literal('reteam'),revision:z.number().int().nonnegative(),role:id,members,reviewed_transfer:z.literal(true)}).strict(),
  z.object({action:z.literal('admit'),revision:z.number().int().nonnegative(),plan_hash:z.string().regex(/^[a-f0-9]{64}$/)}).strict(),
  z.object({action:z.literal('submit'),revision:z.number().int().nonnegative(),step_id:id,text,tool:tool.optional(),artifact:artifactSchema.optional()}).strict(),
  z.object({action:z.literal('review'),revision:z.number().int().nonnegative(),step_id:id,accepted:z.boolean(),feedback:text}).strict(),
  z.object({action:z.literal('share_fragment'),revision:z.number().int().nonnegative(),fragment_id:id}).strict(),
  z.object({action:z.literal('offer_request'),revision:z.number().int().nonnegative(),offer_id:id}).strict(),
  z.object({action:z.literal('offer_review'),revision:z.number().int().nonnegative(),offer_id:id,accepted:z.boolean()}).strict(),
  z.object({action:z.literal('offer_submit'),revision:z.number().int().nonnegative(),offer_id:id,text,artifact:artifactSchema.optional()}).strict(),
  z.object({action:z.literal('offer_finish'),revision:z.number().int().nonnegative(),offer_id:id,accepted:z.boolean(),feedback:text}).strict(),
  z.object({action:z.literal('help_request'),revision:z.number().int().nonnegative(),step_id:id,text}).strict(),
  z.object({action:z.literal('help_offer'),revision:z.number().int().nonnegative(),help_id:uuid}).strict(),
  z.object({action:z.literal('help_review'),revision:z.number().int().nonnegative(),help_id:uuid,accepted:z.boolean()}).strict(),
  z.object({action:z.literal('help_finish'),revision:z.number().int().nonnegative(),help_id:uuid,text}).strict(),
  z.object({action:z.literal('advance'),revision:z.number().int().nonnegative()}).strict(),
  z.object({action:z.literal('close'),revision:z.number().int().nonnegative()}).strict(),
  z.object({action:z.literal('cancel'),revision:z.number().int().nonnegative()}).strict(),
]);
export type Action=z.infer<typeof actionSchema>;
export function validatePlan(p:Plan, assignments:Record<string,string>){
  const fail=()=>{throw new DomainError('INVALID_EDUCATION_PLAN','Invalid role graph, join or assignment');};
  const roles=new Set(p.roles), steps=new Map(p.steps.map(s=>[s.id,s])),fragments=new Map(p.fragments.map(f=>[f.id,f]));
  if(roles.size!==p.roles.length||steps.size!==p.steps.length||fragments.size!==p.fragments.length||Object.keys(assignments).length!==roles.size||
    !p.roles.every(r=>Object.prototype.hasOwnProperty.call(assignments,r))||new Set(Object.values(assignments)).size!==roles.size||
    new Set(p.offers.map(o=>o.id)).size!==p.offers.length||new Set(p.joins.map(j=>j.id)).size!==p.joins.length)fail();
  const visiting=new Set<string>(),done=new Set<string>();
  const visit=(sid:string)=>{if(done.has(sid))return;if(visiting.has(sid)||!steps.has(sid))fail();visiting.add(sid);for(const d of steps.get(sid)!.depends_on)visit(d);visiting.delete(sid);done.add(sid);};
  for(const s of p.steps){if(!roles.has(s.role)||new Set(s.depends_on).size!==s.depends_on.length)fail();visit(s.id);}
  for(const f of p.fragments)if(!roles.has(f.holder_role))fail();
  for(const j of p.joins)if(!steps.has(j.unlock_step)||new Set(j.fragment_ids).size!==j.fragment_ids.length||j.fragment_ids.some(f=>!fragments.has(f)))fail();
  for(const a of p.activities)if(!steps.has(a.step_id))fail();
  for(const o of p.offers)if(!roles.has(o.role)||o.after.some(s=>steps.get(s)?.role!==o.role))fail();
  const resourceIds=new Set<string>();
  for(const r of p.resources??[]){
    if(resourceIds.has(r.id)||!steps.has(r.step_id))fail();
    if(r.kind==='team'&&(!roles.has(r.role)||steps.get(r.step_id)?.role===r.role))fail();
    resourceIds.add(r.id);
  }
}
