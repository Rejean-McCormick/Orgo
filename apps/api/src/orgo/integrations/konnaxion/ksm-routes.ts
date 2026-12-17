import { readFileSync } from 'node:fs';
import { z } from 'zod';
import { DeliveryError, type IntegrationRequest } from '../port';

export const KSM_UNIVERSE = 'koali-scenario-mosaic';
export const KSM_OPERATION = 'ksm_publish_task_status_v1';
const uuid = z.string().uuid();
const checkpoint = z.string().regex(/^T[0-5]$/);
const routeSchema = z.object({
  world_key: z.string().regex(/^ksm-[a-z0-9-]+$/),
  organization_id: uuid,
  slug: z.string(),
  world_id: z.number().int().positive(),
  release_id: z.number().int().positive(),
  release: z.number().int().positive(),
  checksum: z.string().min(1),
  endpoint: z.string().url(),
  token: z.string().regex(/^[a-f0-9]{64}$/),
  tasks: z.record(z.object({
    case_id: uuid, topic_id: z.string().regex(/^\d+$/), checkpoint, step_ref: z.string().min(1),
  }).strict()),
}).strict();
const registrySchema = z.object({universe:z.literal(KSM_UNIVERSE),routes:z.array(routeSchema).length(13)}).strict();
export type KsmRoute=z.infer<typeof routeSchema>;
const keys = new Set('ksm-roadworks ksm-ekole ksm-ekole-secondary ksm-university ksm-police-ops ksm-hospital-ops ksm-health-continuity ksm-credentials ksm-vehicle-diagnostics ksm-recipes ksm-math-atlas ksm-news-evidence ksm-jeremie'.split(' '));
export const isLocalKsmEndpoint=(value:string)=>{
  const u=new URL(value);
  return u.protocol==='http:' && u.hostname==='host.docker.internal' && /^\d+$/.test(u.port) && u.pathname==='/api/integrations/ik/konnaxion/ksm-return/' && !u.username && !u.password && !u.search && !u.hash;
};
export function parseKsmRoutes(raw:unknown):KsmRoute[] {
  const {routes}=registrySchema.parse(raw);
  const tasks=routes.flatMap(r=>Object.keys(r.tasks));
  const cases=new Set(routes.flatMap(r=>Object.values(r.tasks).map(t=>t.case_id)));
  if(routes.some(r=>!keys.has(r.world_key)||r.slug!==r.world_key+'-050'||!isLocalKsmEndpoint(r.endpoint)) ||
     new Set(routes.map(r=>r.world_key)).size!==13||new Set(routes.map(r=>r.organization_id)).size!==13||
     new Set(routes.map(r=>r.token)).size!==13||tasks.length!==153||new Set(tasks).size!==153||cases.size!==70||
     tasks.some(id=>!uuid.safeParse(id).success))
    throw new Error('KSM registry scope mismatch');
  return routes;
}
export function ksmRoutes():KsmRoute[] {
  const file=process.env.KSM_IK_ROUTES_FILE;
  if(!file) return [];
  if(file!=='/run/koali-ksm/routes.json') throw new Error('KSM registry path mismatch');
  return parseKsmRoutes(JSON.parse(readFileSync(file,'utf8')));
}
export const status=z.enum(['PENDING','IN_PROGRESS','ON_HOLD','COMPLETED','FAILED','ESCALATED','CANCELLED']);
const summary=z.object({
  kind:z.literal('TaskStatusChanged'), event_id:uuid, occurred_at:z.string().datetime(),
  from:status, to:status, world_key:z.string(), case_id:uuid, topic_id:z.string(), task_id:uuid,
  step_ref:z.string(), release_id:z.string(),
}).strict();
const impact=z.object({
  external_reference:z.string(), demo_id:z.literal(KSM_UNIVERSE), checkpoint,
  synthetic:z.literal(true), epistemic_status:z.literal('synthetic_demo_fixture'),
  summary, authority_note:z.literal('Synthetic Orgo task status only; no institutional validation.'),
}).strict();
export function validateKsmRequest(r:KsmRoute, req:IntegrationRequest) {
  const d=impact.parse(req.input), s=d.summary, t=r.tasks[req.subject.id];
  if(req.operation!==KSM_OPERATION||req.organization_id!==r.organization_id||req.subject.type!=='task'||!t||
     req.idempotency_key!==r.organization_id+':'+req.operation_id||
     d.external_reference!=='ksm:task-event:'+s.event_id||d.checkpoint!==t.checkpoint||
     s.world_key!==r.world_key||s.case_id!==t.case_id||s.topic_id!==t.topic_id||s.task_id!==req.subject.id||
     s.step_ref!==t.step_ref||s.release_id!==String(r.release_id)||s.from===s.to)
     throw new DeliveryError('KSM_SCOPE_MISMATCH',false);
  return d;
}
