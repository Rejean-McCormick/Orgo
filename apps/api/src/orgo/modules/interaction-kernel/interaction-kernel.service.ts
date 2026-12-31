import { Inject, Injectable } from '@nestjs/common';
import { z } from 'zod';
import { Commands, Database, lock, type Tx } from '../../platform/database';
import { DomainError, type ExecutionContext, parse, requirePermission, uuid } from '../../platform/contracts';
import { IntakeService } from '../intake/intake.service';
import { WorkflowService } from '../orchestration/workflow.service';
import { WorkService } from '../work/public';
import {
  decisionExecuteData,
  ikReceipt,
  ikSha256,
  ikRequestFingerprint,
  ikSemanticProjection,
  interactionEnvelope,
  kristalArtifactReadyData,
  korWorkStatusSubmitData,
  KRISTAL_STANDARD_VERSION,
  type InteractionEnvelope,
} from '../../integrations/interaction-kernel/contracts';

import { decisionRouteKeys, distinctLegacyRoute, localExecutionOutcome } from '../../integrations/interaction-kernel/decision-delivery';

const category = z.enum(['request','incident','update','report','distribution']);
const severity = z.enum(['MINOR','MODERATE','MAJOR','CRITICAL']);
const label = z.string().regex(/^[1-9]\d*\.[1-9][1-5](?:\.[A-Za-z0-9]+)*$/);

@Injectable()
export class InteractionKernelService {
  constructor(
    @Inject(Database) private readonly db: Database,
    @Inject(Commands) private readonly commands: Commands,
    @Inject(IntakeService) private readonly intake: IntakeService,
    @Inject(WorkflowService) private readonly workflow: WorkflowService,
    @Inject(WorkService) private readonly work: WorkService,
  ) {}

  private validateTarget(ctx: ExecutionContext, envelope: InteractionEnvelope) {
    if (envelope.target?.system && envelope.target.system !== 'orgo')
      throw new DomainError('IK_TARGET_NOT_FOUND', 'Orgo target required', 422);
    if (envelope.target?.organization && envelope.target.organization !== ctx.organizationId)
      throw new DomainError('IK_TARGET_NOT_FOUND', 'Target organization does not match authenticated tenant', 404);
    const expectedWorld = ctx.worldKey ?? process.env.ORGO_IK_WORLD?.trim();
    if (expectedWorld && envelope.target?.world && envelope.target.world !== expectedWorld)
      throw new DomainError('IK_TARGET_NOT_FOUND', 'Target World does not match configured Orgo routing', 404);
  }

  private validateDecision(ctx: ExecutionContext, envelope: InteractionEnvelope) {
    if (envelope.class !== 'command' || envelope.profile.id !== 'governance.decision.execute' || envelope.profile.version !== '1.0.0')
      throw new DomainError('IK_UNKNOWN_PROFILE', 'governance.decision.execute/1.0.0 required', 422);
    if (envelope.source.system !== 'konnaxion')
      throw new DomainError('IK_UNAUTHORIZED', 'Konnaxion source required', 403);
    this.validateTarget(ctx, envelope);
    if (envelope.subject.type !== 'decision')
      throw new DomainError('IK_INVALID_ENVELOPE', 'subject.type must be decision', 422);
    if (!envelope.idempotency_key)
      throw new DomainError('IK_INVALID_ENVELOPE', 'idempotency_key is required', 400);
    if (ctx.idempotencyKey && ctx.idempotencyKey !== envelope.idempotency_key)
      throw new DomainError('IK_IDEMPOTENCY_CONFLICT', 'Header idempotency key differs from envelope', 409);
    if (envelope.authority?.kind !== 'governance-mandate')
      throw new DomainError('IK_UNAUTHORIZED', 'governance-mandate authority is required', 403);
    if (!envelope.artifact_refs.some((ref) => ref.owner.system === 'konnaxion' && ref.artifact_type === 'konnaxion.decision_record'))
      throw new DomainError('IK_INVALID_ENVELOPE', 'A Konnaxion decision artifact is required', 422);
    return parse(decisionExecuteData, envelope.data ?? {});
  }

  private validateKorWorkStatus(ctx: ExecutionContext, envelope: InteractionEnvelope) {
    if (envelope.class !== 'command' || envelope.profile.id !== 'orgo.work.status.submit' || envelope.profile.version !== '1.1.0')
      throw new DomainError('IK_UNKNOWN_PROFILE', 'orgo.work.status.submit/1.1.0 required', 422);
    if (envelope.source.system !== 'kor')
      throw new DomainError('IK_UNAUTHORIZED', 'Kor source required', 403);
    this.validateTarget(ctx, envelope);
    if (envelope.subject.type !== 'task')
      throw new DomainError('IK_INVALID_ENVELOPE', 'subject.type must be task', 422);
    if (!envelope.idempotency_key)
      throw new DomainError('IK_INVALID_ENVELOPE', 'idempotency_key is required', 400);
    if (ctx.idempotencyKey && ctx.idempotencyKey !== envelope.idempotency_key)
      throw new DomainError('IK_IDEMPOTENCY_CONFLICT', 'Header idempotency key differs from envelope', 409);
    if (envelope.authority?.kind !== 'kor-user-action')
      throw new DomainError('IK_UNAUTHORIZED', 'kor-user-action authority is required', 403);
    const data = parse(korWorkStatusSubmitData, envelope.data ?? {});
    if (data.work_ref !== envelope.subject.id)
      throw new DomainError('IK_INVALID_ENVELOPE', 'data.work_ref must equal subject.id', 422);
    return data;
  }

  private validateKristalArtifact(ctx: ExecutionContext, envelope: InteractionEnvelope) {
    if (envelope.class !== 'event' || envelope.profile.id !== 'kristal.artifact.ready' || envelope.profile.version !== '2.0.0')
      throw new DomainError('IK_UNKNOWN_PROFILE', 'kristal.artifact.ready/2.0.0 required', 422);
    if (envelope.source.system !== 'daat')
      throw new DomainError('IK_UNAUTHORIZED', 'Da’at source required for Kristal artifact events', 403);
    this.validateTarget(ctx, envelope);
    if (!envelope.artifact_refs.length)
      throw new DomainError('IK_INVALID_ENVELOPE', 'Kristal artifact event requires artifact_refs', 422);
    return parse(kristalArtifactReadyData, envelope.data ?? {});
  }

  private decisionRoute() {
    const workflowCode = process.env.KONNAXION_DECISION_WORKFLOW_CODE?.trim();
    const rawLabel = process.env.KONNAXION_DECISION_LABEL?.trim();
    if (!workflowCode || !rawLabel)
      throw new DomainError('IK_TARGET_NOT_READY', 'Configure KONNAXION_DECISION_WORKFLOW_CODE and KONNAXION_DECISION_LABEL', 409);
    return {
      workflowCode,
      label: parse(label, rawLabel),
      type: process.env.KONNAXION_DECISION_TYPE?.trim() || 'governance_decision',
      category: parse(category, process.env.KONNAXION_DECISION_CATEGORY?.trim() || 'request'),
      severity: parse(severity, process.env.KONNAXION_DECISION_SEVERITY?.trim() || 'MODERATE'),
    };
  }

  private kristalSemanticSummary(envelope: InteractionEnvelope) {
    const roles = new Set<string>();
    const actionabilityModes = new Set<string>();
    let humanValidationRequired = false;
    const visit = (record: Record<string, unknown>) => {
      const role = record.record_role;
      if (typeof role === 'string') roles.add(role);
      const actionability = record.actionability;
      if (actionability && typeof actionability === 'object' && !Array.isArray(actionability)) {
        const value = actionability as Record<string, unknown>;
        const mode = value.mode;
        if (typeof mode === 'string') actionabilityModes.add(mode);
        if (value.requires_human_validation === true) humanValidationRequired = true;
      }
    };
    for (const ref of envelope.artifact_refs) {
      const content = ref.content;
      if (!content || typeof content !== 'object' || Array.isArray(content)) continue;
      visit(content);
      const assertions = content.assertions;
      if (Array.isArray(assertions))
        for (const assertion of assertions)
          if (assertion && typeof assertion === 'object' && !Array.isArray(assertion))
            visit(assertion as Record<string, unknown>);
    }
    return {
      record_roles: [...roles].sort(),
      actionability_modes: [...actionabilityModes].sort(),
      human_validation_required: humanValidationRequired,
    };
  }

  private kristalRoute() {
    const rawLabel = process.env.KRISTAL_ARTIFACT_LABEL?.trim();
    if (!rawLabel)
      throw new DomainError('IK_TARGET_NOT_READY', 'Configure KRISTAL_ARTIFACT_LABEL before subscribing Orgo to Kristal artifact events', 409);
    return {
      label: parse(label, rawLabel),
      workflowCode: process.env.KRISTAL_ARTIFACT_WORKFLOW_CODE?.trim() || null,
      type: process.env.KRISTAL_ARTIFACT_TYPE?.trim() || 'kristal_artifact_ready',
      category: parse(category, process.env.KRISTAL_ARTIFACT_CATEGORY?.trim() || 'update'),
      severity: parse(severity, process.env.KRISTAL_ARTIFACT_SEVERITY?.trim() || 'MINOR'),
    };
  }

  private async receiveDecision(original: ExecutionContext, envelope: InteractionEnvelope) {
    const data = this.validateDecision(original, envelope);
    const route = this.decisionRoute();
    const keys = decisionRouteKeys(envelope.source.world, envelope.source.release,
      envelope.subject.id, data.decision_revision, original.organizationId, envelope.target?.world);
    const scoped = envelope.idempotency_key!.startsWith('decision:v2:');
    if (scoped && (!keys.key || keys.key !== envelope.idempotency_key
        || envelope.correlation_id !== keys.key.replace(/:/g, '.')
        || !envelope.target?.organization || !envelope.target.world))
      throw new DomainError('IK_IDEMPOTENCY_CONFLICT', 'Decision scope does not match its key', 409);
    const ctx: ExecutionContext = {
      ...original,
      idempotencyKey: envelope.idempotency_key!,
      correlationId: envelope.correlation_id || original.correlationId,
      source: 'api',
    };
    const semantic = ikSemanticProjection(envelope);
    try {
      return await this.commands.run(ctx, 'ik.governance.decision.execute', semantic, async (tx: Tx) => {
        // Reuse the existing Intake lock even across different command keys.
        // A matching legacy record must be reconciled using its original key.
        await lock(tx, `${ctx.organizationId}:signal:api:${keys.legacy}`);
        const opposite = await tx.signal.findFirst({
          where: {
            organization_id: ctx.organizationId, source: 'api',
            ...(scoped ? { external_reference: keys.legacy }
              : keys.scoped ? { external_reference: keys.scoped }
              : { external_reference: { startsWith: 'konnaxion:decision:v2:' },
                  AND: [{ payload: { path: ['decision_id'], equals: envelope.subject.id } },
                        { payload: { path: ['decision_revision'], equals: data.decision_revision } }] }),
          },
          select: { payload: true },
        });
        if (opposite && (!scoped || !distinctLegacyRoute(opposite.payload, envelope.source, envelope.target)))
          throw new DomainError('IK_IDEMPOTENCY_CONFLICT', 'Existing decision uses another key generation', 409);
        const version = await this.workflow.activeVersionByCode(ctx, route.workflowCode, tx);
        const signal = await this.intake.accept(ctx, {
          source: 'api',
          external_reference: scoped ? keys.scoped! : keys.legacy,
          type: route.type,
          category: route.category,
          severity: route.severity,
          label: route.label,
          title: `Governed decision ${envelope.subject.id}`,
          description: `Konnaxion DecisionRecord revision ${data.decision_revision}`,
          payload: {
            interaction_id: envelope.id,
            correlation_id: envelope.correlation_id,
            decision_id: envelope.subject.id,
            decision_revision: data.decision_revision,
            effective_at: data.effective_at ?? null,
            execution_scope: data.execution_scope ?? {},
            source: envelope.source,
            target: envelope.target,
            artifact_refs: envelope.artifact_refs,
            request_fingerprint: ikRequestFingerprint(envelope),
          },
          workflow_version_id: version.id,
        }, tx);
        return ikReceipt({
          interactionId: envelope.id,
          organizationId: ctx.organizationId,
          correlationId: envelope.correlation_id,
          status: 'accepted',
          externalReference: `orgo:signal:${signal.id}`,
          data: {
            signal_id: signal.id,
            workflow_version_id: version.id,
            request_fingerprint: ikRequestFingerprint(envelope),
          },
        });
      });
    } catch (error) {
      if (error instanceof DomainError && error.code === 'IDEMPOTENCY_CONFLICT')
        throw new DomainError('IK_IDEMPOTENCY_CONFLICT', error.message, 409, error.details);
      throw error;
    }
  }

  private async receiveKorWorkStatus(original: ExecutionContext, envelope: InteractionEnvelope) {
    const data = this.validateKorWorkStatus(original, envelope);
    const ctx: ExecutionContext = {
      ...original,
      idempotencyKey: envelope.idempotency_key!,
      correlationId: envelope.correlation_id || original.correlationId,
      causationId: envelope.causation_id || original.causationId,
      source: 'api',
    };
    const semantic = ikSemanticProjection(envelope);
    try {
      return await this.commands.run(ctx, 'ik.orgo.work.status.submit', semantic, async (tx: Tx) => {
        const task = await this.work.getTask(ctx, envelope.subject.id, tx);
        const comment = await this.work.comment(
          ctx,
          task.id,
          `[Kor checkpoint ${data.checkpoint_ref} @ ${data.reported_at}]\n${data.report}`,
          'internal_only',
          tx,
        );
        return ikReceipt({
          interactionId: envelope.id,
          organizationId: ctx.organizationId,
          correlationId: envelope.correlation_id,
          status: 'succeeded',
          externalReference: `orgo:task-comment:${comment.id}`,
          data: {
            task_id: task.id,
            task_revision: task.revision,
            comment_id: comment.id,
            checkpoint_ref: data.checkpoint_ref,
            request_fingerprint: ikRequestFingerprint(envelope),
          },
        });
      });
    } catch (error) {
      if (error instanceof DomainError && error.code === 'IDEMPOTENCY_CONFLICT')
        throw new DomainError('IK_IDEMPOTENCY_CONFLICT', error.message, 409, error.details);
      throw error;
    }
  }

  private async receiveKristalArtifact(original: ExecutionContext, envelope: InteractionEnvelope) {
    const data = this.validateKristalArtifact(original, envelope);
    const route = this.kristalRoute();
    const eventKey = envelope.idempotency_key || `kristal.artifact.ready:${envelope.id}`;
    if (original.idempotencyKey && original.idempotencyKey !== eventKey)
      throw new DomainError('IK_IDEMPOTENCY_CONFLICT', 'Header idempotency key differs from event identity', 409);
    const ctx: ExecutionContext = {
      ...original,
      idempotencyKey: eventKey,
      correlationId: envelope.correlation_id || original.correlationId,
      source: 'api',
    };
    const semantic = ikSemanticProjection(envelope);
    const kristal = this.kristalSemanticSummary(envelope);
    try {
      return await this.commands.run(ctx, 'ik.kristal.artifact.ready', semantic, async (tx: Tx) => {
        const version = route.workflowCode
          ? await this.workflow.activeVersionByCode(ctx, route.workflowCode, tx)
          : null;
        const signal = await this.intake.accept(ctx, {
          source: 'api',
          external_reference: `kristal:build:${data.build_ref}:stage:${data.stage}`,
          type: route.type,
          category: route.category,
          severity: route.severity,
          label: route.label,
          title: `Kristal artifact ready — ${data.stage}`,
          description: `Da’at announced Kristal Standard ${KRISTAL_STANDARD_VERSION} output for build ${data.build_ref}.`,
          payload: {
            interaction_id: envelope.id,
            correlation_id: envelope.correlation_id,
            kristal_standard: KRISTAL_STANDARD_VERSION,
            build_ref: data.build_ref,
            stage: data.stage,
            source: envelope.source,
            target: envelope.target ?? null,
            artifact_refs: envelope.artifact_refs,
            ...kristal,
            request_fingerprint: ikRequestFingerprint(envelope),
          },
          ...(version ? { workflow_version_id: version.id } : {}),
        }, tx);
        return ikReceipt({
          interactionId: envelope.id,
          organizationId: ctx.organizationId,
          correlationId: envelope.correlation_id,
          status: 'accepted',
          externalReference: `orgo:signal:${signal.id}`,
          data: {
            signal_id: signal.id,
            build_ref: data.build_ref,
            stage: data.stage,
            workflow_version_id: version?.id ?? null,
            request_fingerprint: ikRequestFingerprint(envelope),
          },
        });
      });
    } catch (error) {
      if (error instanceof DomainError && error.code === 'IDEMPOTENCY_CONFLICT')
        throw new DomainError('IK_IDEMPOTENCY_CONFLICT', error.message, 409, error.details);
      throw error;
    }
  }

  async decisionReceipt(ctx: ExecutionContext, signalId: string, acceptanceId: string) {
    requirePermission(ctx, 'signals:read');
    requirePermission(ctx, 'work:read');
    const id = parse(uuid, signalId);
    const originalId = parse(uuid, acceptanceId);
    const key = ctx.idempotencyKey;
    if (!key || key.length > 200)
      throw new DomainError('IK_INVALID_ENVELOPE', 'Original Idempotency-Key required', 400);
    return this.db.$transaction(async (tx) => {
      const organization_id = ctx.organizationId;
      const signal = await this.intake.get(ctx, id, tx);
      const command = await tx.idempotencyRecord.findUnique({
        where: { organization_id_operation_key: {
          organization_id, operation: 'ik.governance.decision.execute', key,
        } },
      });
      const saved = z.object({
        specversion: z.literal('ik/1.1'), record_type: z.literal('receipt'),
        status: z.literal('accepted'), id: uuid, interaction_id: z.string(),
        correlation_id: z.string(), external_reference: z.string(),
        source: z.object({ system: z.literal('orgo'), organization: z.string() }),
        data: z.object({ signal_id: uuid, workflow_version_id: uuid, request_fingerprint: z.string() }),
      }).safeParse(command?.response);
      const payload = z.object({
        source: z.object({ system: z.literal('konnaxion') }),
        target: z.object({ system: z.literal('orgo'), organization: z.string(), world: z.string().optional() }),
        interaction_id: z.string(), request_fingerprint: z.string(),
      }).safeParse(signal.payload);
      if (!saved.success || !payload.success || saved.data.id !== originalId
          || saved.data.data.signal_id !== id || saved.data.external_reference !== `orgo:signal:${id}`
          || signal.source !== 'api' || signal.idempotency_key !== key
          || saved.data.source.organization !== organization_id
          || saved.data.correlation_id !== signal.correlation_id
          || saved.data.interaction_id !== payload.data.interaction_id
          || saved.data.data.request_fingerprint !== payload.data.request_fingerprint
          || payload.data.target.organization !== organization_id
          || (payload.data.target.world || 'main') !== (ctx.worldKey || 'main'))
        throw new DomainError('IK_TARGET_NOT_FOUND', 'Decision receipt unavailable', 404);
      const accepted = saved.data;
      if (signal.status !== 'PROCESSED') return command!.response;
      const scope = { organization_id, signal_id: id };
      const workflows = await tx.workflowInstance.findMany({ where: scope, take: 2 });
      if (workflows.length !== 1) return command!.response;
      const links = await tx.signalTask.findMany({ where: scope, take: 101 });
      if (!links.length || links.length > 100) return command!.response;
      // Keep Work's access checks for every linked entity, including restricted cases.
      const items = [];
      for (const link of links) items.push(await this.work.getTask(ctx, link.task_id, tx));
      const parent = signal.case_id ? await this.work.getCase(ctx, signal.case_id, tx) : null;
      const count = parent ? await tx.task.count({ where: { organization_id, case_id: parent.id } }) : 0;
      const instance = workflows[0];
      let impact;
      if (parent && Array.isArray(instance.resolved_actions)
          && instance.resolved_actions.length === 3
          && z.object({ action: z.object({ type: z.literal('REQUEST_INTEGRATION') }) })
            .safeParse(instance.resolved_actions[2]).success) {
        const operations = await tx.integrationOperation.findMany({
          where: {
            organization_id, correlation_id: accepted.correlation_id,
            subject_type: 'case', subject_id: parent.id,
            provider: 'konnaxion', operation: 'publish_impact',
          },
          take: 2,
        });
        if (operations.length === 1) {
          impact = { organization: organization_id, correlation: accepted.correlation_id, operation: operations[0] };
        }
      }
      const status = localExecutionOutcome(instance, accepted.data.workflow_version_id, items, parent, count, impact);
      if (!status || items.some(item => !item.closed_at)) return command!.response;
      const completed = Math.max(parent?.updated_at.getTime() ?? 0,
        impact?.operation.completed_at?.getTime() ?? 0,
        ...items.map(item => item.closed_at!.getTime()));
      // A stable projection of irreversible Work transitions, never a second command.
      return {
        ...ikReceipt({
          interactionId: accepted.interaction_id, organizationId: organization_id,
          correlationId: accepted.correlation_id, externalReference: accepted.external_reference,
          status, code: status === 'failed' ? 'IK_EXECUTION_FAILED' : null,
          data: { ...accepted.data, acceptance_id: accepted.id },
        }),
        id: 'final-' + ikSha256([accepted.id, id, status]),
        time: new Date(completed).toISOString(),
      };
    }, { isolationLevel: 'RepeatableRead' });
  }

  async receive(original: ExecutionContext, raw: unknown) {
    const envelope = parse(interactionEnvelope, raw);
    if (envelope.profile.id === 'governance.decision.execute' && envelope.profile.version === '1.0.0')
      return this.receiveDecision(original, envelope);
    if (envelope.profile.id === 'kristal.artifact.ready' && envelope.profile.version === '2.0.0')
      return this.receiveKristalArtifact(original, envelope);
    if (envelope.profile.id === 'orgo.work.status.submit' && envelope.profile.version === '1.1.0')
      return this.receiveKorWorkStatus(original, envelope);
    throw new DomainError(
      'IK_UNKNOWN_PROFILE',
      'Accepted profiles: governance.decision.execute/1.0.0, kristal.artifact.ready/2.0.0, orgo.work.status.submit/1.1.0',
      422,
    );
  }
}
