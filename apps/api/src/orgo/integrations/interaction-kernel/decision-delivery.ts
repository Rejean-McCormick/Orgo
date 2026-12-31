import { createHash } from 'node:crypto';

// The same ordered tuple as Konnaxion. Only strings, no locale dependent sort.
export function decisionRouteKeys(
  world: string | null | undefined,
  release: string | null | undefined,
  subject: string,
  revision: string,
  organization: string,
  target: string | null | undefined,
) {
  const legacy = `konnaxion:decision:${subject}:r${revision}`;
  if (!world || !release) return { legacy, scoped: null, key: null };
  const tuple = [world, release, subject, revision, organization, target || 'default'];
  const suffix = createHash('sha256').update(JSON.stringify(tuple)).digest('hex');
  return { legacy, scoped: 'konnaxion:decision:v2:' + suffix, key: 'decision:v2:' + suffix };
}

type Participant = { world?: string | null; release?: string | null };

// A previously accepted v1 may only coexist with v2 when its origin or
// destination is provably different. Missing historical data is ambiguous.
export function distinctLegacyRoute(payload: unknown, source: Participant, target?: Participant) {
  if (!payload || typeof payload !== 'object') return false;
  const old = payload as { source?: Participant; target?: Participant };
  const differs = (a?: string | null, b?: string | null) =>
    typeof a === 'string' && !!a && !!b && a !== b;
  return differs(old.source?.world, source.world)
    || differs(old.source?.release, source.release)
    || differs(old.target?.world, target?.world);
}

type Workflow = { id?: string; workflow_version_id: string | null; status: string; resolved_actions: unknown };
type WorkItem = { status: string; case_id: string | null };
type Impact = {
  organization_id: string; correlation_id: string; idempotency_key: string;
  provider: string; operation: string; subject_type: string; subject_id: string;
  request_metadata: unknown; status: string; error: string | null;
  external_reference: string | null; receipt: unknown;
  started_at: Date | null; completed_at: Date | null;
};
type ImpactEvidence = { organization: string; correlation: string; operation: Impact };

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

// Only the decision admission checkpoint is a supported external action.
function admissionCheckpoint(value: unknown, caseId: string) {
  return isRecord(value) && value.checkpoint === 'decision_accepted'
    && value.epistemic_status === 'operational_effect_recorded'
    && value.external_reference === caseId && isRecord(value.summary)
    && value.summary.kind === 'operational_effect' && value.summary.status === 'recorded'
    && value.summary.case_id === caseId;
}

function verifiedImpact(workflow: Workflow, item: unknown, caseId: string, evidence: ImpactEvidence) {
  if (!workflow.id || !isRecord(item) || typeof item.ruleId !== 'string' || !item.ruleId
      || item.actionIndex !== 2 || !isRecord(item.action) || !isRecord(item.action.input)
      || !evidence.organization || !evidence.correlation) return false;
  const input = item.action.input;
  const op = evidence.operation;
  const receipt = op.receipt;
  if (input.provider !== 'konnaxion' || input.operation !== 'publish_impact'
      || input.subject_type !== 'case' || input.subject_id !== '$case'
      || !admissionCheckpoint(input.request, '$case')
      || op.organization_id !== evidence.organization || op.correlation_id !== evidence.correlation
      || op.idempotency_key !== `${workflow.id}:${item.ruleId}:${item.actionIndex}`
      || op.provider !== input.provider || op.operation !== input.operation
      || op.subject_type !== 'case' || op.subject_id !== caseId
      || !admissionCheckpoint(op.request_metadata, caseId)
      || op.status !== 'SUCCEEDED' || op.error !== null || !op.started_at || !op.completed_at
      || !(op.started_at <= op.completed_at) || op.external_reference !== caseId
      || !isRecord(receipt) || receipt.status !== 'succeeded'
      || receipt.external_reference !== caseId || !isRecord(receipt.data)) return false;
  const publication = receipt.data.impact_publication_id;
  return typeof publication === 'number' && Number.isSafeInteger(publication) && publication > 0
    && typeof receipt.data.replayed === 'boolean';
}

// Deliberately narrow. An orchestration commit, an empty task set, a case
// that can reopen, or a remote operation alone cannot prove a business outcome.
export function localExecutionOutcome(
  workflow: Workflow, version: string, tasks: WorkItem[],
  linkedCase: { id: string; status: string } | null, caseTaskCount: number,
  impact?: ImpactEvidence,
): 'succeeded' | 'failed' | null {
  if (workflow.workflow_version_id !== version || workflow.status !== 'completed'
      || !Array.isArray(workflow.resolved_actions) || !tasks.length) return null;
  const types = workflow.resolved_actions.map(item => item?.action?.type);
  if (types.includes('REQUEST_INTEGRATION')) {
    if (types.length !== 3 || types[0] !== 'CREATE_CASE' || types[1] !== 'CREATE_TASK'
        || types[2] !== 'REQUEST_INTEGRATION' || !linkedCase || !impact
        || !verifiedImpact(workflow, workflow.resolved_actions[2], linkedCase.id, impact)) return null;
  } else if (types.some(type => type !== 'CREATE_CASE' && type !== 'CREATE_TASK')) return null;
  if (types.filter(type => type === 'CREATE_CASE').length !== (linkedCase ? 1 : 0)
      || types.filter(type => type === 'CREATE_TASK').length !== tasks.length) return null;
  if (linkedCase && (linkedCase.status !== 'archived' || caseTaskCount !== tasks.length)) return null;
  if (tasks.some(t => t.case_id !== (linkedCase?.id ?? null)
      || !['COMPLETED', 'FAILED', 'CANCELLED'].includes(t.status))) return null;
  return tasks.every(t => t.status === 'COMPLETED') ? 'succeeded' : 'failed';
}
