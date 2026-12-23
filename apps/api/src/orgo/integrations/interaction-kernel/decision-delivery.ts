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

type Workflow = { workflow_version_id: string | null; status: string; resolved_actions: unknown };
type WorkItem = { status: string; case_id: string | null };

// Deliberately narrow. An orchestration commit, an empty task set, a case
// that can reopen, or a remote operation cannot prove a business outcome.
export function localExecutionOutcome(
  workflow: Workflow, version: string, tasks: WorkItem[],
  linkedCase: { id: string; status: string } | null, caseTaskCount: number,
): 'succeeded' | 'failed' | null {
  if (workflow.workflow_version_id !== version || workflow.status !== 'completed'
      || !Array.isArray(workflow.resolved_actions) || !tasks.length) return null;
  const types = workflow.resolved_actions.map(item => item?.action?.type);
  if (types.some(type => type !== 'CREATE_CASE' && type !== 'CREATE_TASK')
      || types.filter(type => type === 'CREATE_CASE').length !== (linkedCase ? 1 : 0)
      || types.filter(type => type === 'CREATE_TASK').length !== tasks.length) return null;
  if (linkedCase && (linkedCase.status !== 'archived' || caseTaskCount !== tasks.length)) return null;
  if (tasks.some(t => t.case_id !== (linkedCase?.id ?? null)
      || !['COMPLETED', 'FAILED', 'CANCELLED'].includes(t.status))) return null;
  return tasks.every(t => t.status === 'COMPLETED') ? 'succeeded' : 'failed';
}
