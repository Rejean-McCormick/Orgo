import { test } from 'node:test';
import assert from 'node:assert/strict';
import { planSchema, validatePlan, actionSchema, validateTeams } from '../../src/orgo/modules/education/education.contract';
import { educationMetadata, educationWorkContext } from '../../src/orgo/modules/work/education-boundary';
import type { ExecutionContext } from '../../src/orgo/platform/contracts';
const assignment={a:'00000000-0000-4000-8000-000000000001',b:'00000000-0000-4000-8000-000000000002'};
const step=(id:string,role:string,depends_on:string[])=>({id,role,depends_on,instruction:'Consigne',kind:'document',curriculum_ids:[],validation:'human_review'});
const fixture=()=>planSchema.parse({format:'koa.education-plan/1',mission_id:'test',source_version:'1',title:'Test',fiction:'Fiction',pattern:'enquete',course_id:null,roles:['a','b'],steps:[step('s-a','a',[]),step('s-b','b',['s-a'])],fragments:[],joins:[],activities:[],offers:[],help_enabled:true});
test('education plan: disallow cycles and cross-role challenge prerequisites',()=>{
 const p=fixture();assert.doesNotThrow(()=>validatePlan(p,assignment));p.steps[0].depends_on=['s-b'];assert.throws(()=>validatePlan(p,assignment));
 const q=fixture();q.offers.push({id:'challenge',role:'a',after:['s-b'],instruction:'Optional',kind:'challenge',tool:null});assert.throws(()=>validatePlan(q,assignment));
});
test('education generic Work marker cannot be supplied by unbranded context',()=>{
 const ctx:ExecutionContext={organizationId:'org',actorUserId:'actor',actorType:'user',permissions:['*'],roleIds:[],source:'api',correlationId:'id'};
 assert.throws(()=>educationMetadata(ctx,{education_session_ref:'s'}));
 assert.doesNotThrow(()=>educationMetadata(educationWorkContext(ctx,'s'),{education_session_ref:'s'}));
 assert.throws(()=>educationMetadata(educationWorkContext(ctx,'s'),{education_session_ref:'other'}));
});
test('education submissions reject extraneous artifact identity or score',()=>{
 const base={action:'submit',revision:0,step_id:'s-a',text:'Description',tool:'karacter',artifact:{format:'koa.education-artifact/1',status:'candidate',tool:'karacter',summary:'Personnage fictif'}};
 assert.equal(actionSchema.safeParse(base).success,true);
 assert.equal(actionSchema.safeParse({...base,artifact:{...base.artifact,score:100}}).success,false);
});

test('education prototype pattern is legal but reserved identifiers remain denied',()=>{
 const p=fixture();
 assert.equal(planSchema.safeParse({...p,pattern:'prototype'}).success,true);
 assert.equal(planSchema.safeParse({...p,mission_id:'prototype'}).success,false);
});
test('education teams keep primary owner, require distinct participants and cap class at forty',()=>{
 const p=fixture(),c='00000000-0000-4000-8000-000000000003';
 assert.deepEqual(validateTeams(p,assignment),{a:[assignment.a],b:[assignment.b]});
 assert.deepEqual(validateTeams(p,assignment,{a:[assignment.a,c],b:[assignment.b]}),{a:[assignment.a,c],b:[assignment.b]});
 assert.throws(()=>validateTeams(p,assignment,{a:[c,assignment.a],b:[assignment.b]}));
 assert.throws(()=>validateTeams(p,assignment,{a:[assignment.a,c],b:[assignment.b,c]}));
 assert.throws(()=>validateTeams(p,assignment,{a:[assignment.a],b:[]}));
 assert.throws(()=>validateTeams(p,assignment,{a:[assignment.a,...Array.from({length:39},(_,i)=>String(i))],b:[assignment.b]}));
 assert.equal(actionSchema.safeParse({action:'reteam',role:'a',members:[c],revision:1,reviewed_transfer:true}).success,true);
 assert.equal(actionSchema.safeParse({action:'reteam',role:'a',members:[c],revision:1,reviewed_transfer:false}).success,false);
});
