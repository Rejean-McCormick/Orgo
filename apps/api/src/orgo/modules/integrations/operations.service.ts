import { Inject } from '@nestjs/common';
import { Injectable } from '@nestjs/common';
import { z } from 'zod';
import {
  Database,
  enqueue,
  json,
  lock,
  recordEvent,
  Tx,
} from '../../platform/database';
import {
  ExecutionContext,
  parse,
  requirePermission,
  text,
  uuid,
  DomainError,
  hash,
} from '../../platform/contracts';
import { WorkService } from '../work/public';
import { decisionOrigin, RECONSIDERATION_OPERATION, recommendation } from '../../integrations/konnaxion/reconsideration';

export const providers = ['kristal', 'konnaxion', 'architect', 'koa'] as const;
export const operationInput = z
  .object({
    provider: z.enum(providers),
    operation: text,
    subject_type: z.enum(['task', 'case']),
    subject_id: uuid,
    request: z.record(z.unknown()).default({}),
  })
  .strict();
@Injectable()
export class OperationsService {
  constructor(
    @Inject(Database) private readonly db: Database,
    @Inject(WorkService) private readonly work: WorkService,
  ) {}
  async request(ctx: ExecutionContext, raw: unknown, key: string, tx: Tx) {
    requirePermission(ctx, 'integrations:write');
    const input = parse(operationInput, raw);
    const reconsideration = input.provider === 'konnaxion' && input.operation === RECONSIDERATION_OPERATION;
    if (reconsideration && input.subject_type !== 'case')
      throw new DomainError('INVALID_RECONSIDERATION', 'A governed case is required', 422);
    const subject = input.subject_type === 'task'
      ? await this.work.getTask(ctx, input.subject_id, tx)
      : await this.work.getCase(ctx, input.subject_id, tx);
    let requestMetadata = input.request;
    let delivery = ctx;
    if (reconsideration) {
      const origin = await this.decisionForCase(ctx, input.subject_id, tx);
      requestMetadata = { origin, recommendation: parse(recommendation, input.request) };
      delivery = { ...ctx, correlationId: origin.correlation_id, causationId: origin.interaction_id };
    } else if (input.provider === 'kristal' && input.operation === 'build') {
      requestMetadata = this.kristalBuildRequest(ctx, input.subject_type, subject, input.request);
    }
    const operation = await tx.integrationOperation.create({
      data: {
        organization_id: ctx.organizationId,
        provider: input.provider,
        operation: input.operation,
        subject_type: input.subject_type,
        subject_id: input.subject_id,
        idempotency_key: key,
        correlation_id: delivery.correlationId,
        request_metadata: json(requestMetadata),
      },
    });
    await enqueue(tx, delivery, 'integration', operation.id, {});
    await recordEvent(
      tx,
      delivery,
      input.subject_type,
      input.subject_id,
      'IntegrationRequested',
      { operation_id: operation.id, provider: input.provider },
    );
    return operation;
  }

  private async decisionForCase(ctx: ExecutionContext, caseId: string, tx: Tx) {
    requirePermission(ctx, 'signals:read');
    const missing = () => new DomainError('RECONSIDERATION_SCOPE_MISMATCH', 'A single admitted decision is required', 409);
    const organization_id = ctx.organizationId;
    const signals = await tx.signal.findMany({
      where: { organization_id, case_id: caseId, status: 'PROCESSED', source: 'api',
        external_reference: { startsWith: 'konnaxion:decision:' } },
      take: 2,
    });
    const signal = signals[0];
    if (signals.length !== 1 || !signal.idempotency_key) throw missing();
    const parsed = decisionOrigin.safeParse(signal.payload);
    if (!parsed.success) throw missing();
    const origin = parsed.data;
    if (origin.target.organization !== organization_id || origin.correlation_id !== signal.correlation_id ||
        (origin.source.organization && origin.source.organization !== organization_id) ||
        (origin.target.world || 'main') !== (ctx.worldKey || 'main')) throw missing();
    const command = await tx.idempotencyRecord.findUnique({
      where: { organization_id_operation_key: {
        organization_id, operation: 'ik.governance.decision.execute', key: signal.idempotency_key,
      } },
    });
    const receipt = z.object({
      specversion: z.literal('ik/1.1'), record_type: z.literal('receipt'),
      status: z.literal('accepted'), interaction_id: z.literal(origin.interaction_id),
      correlation_id: z.literal(origin.correlation_id),
      source: z.object({ system: z.literal('orgo'), organization: z.literal(organization_id) }),
      external_reference: z.literal('orgo:signal:' + signal.id),
      data: z.object({ signal_id: z.literal(signal.id), request_fingerprint: z.literal(origin.request_fingerprint) }),
    }).safeParse(command?.response);
    if (!receipt.success) throw missing();
    return origin;
  }
  private kristalBuildRequest(
    ctx: ExecutionContext,
    subjectType: 'task' | 'case',
    subject: unknown,
    request: Record<string, unknown>,
  ) {
    const snapshot = JSON.parse(JSON.stringify(subject)) as Record<string, unknown>;
    const digest = hash(snapshot);
    const revision = typeof snapshot.revision === 'number' ? String(snapshot.revision) : null;
    const supplied = Array.isArray(request.artifact_refs) ? request.artifact_refs : [];
    return {
      ...request,
      artifact_refs: [
        {
          owner: { system: 'orgo', organization: ctx.organizationId },
          artifact_type: `orgo.${subjectType}_snapshot`,
          artifact_id: `orgo:${subjectType}:${String(snapshot.id)}:${revision ? `r${revision}:` : ''}sha256:${digest}`,
          ...(revision ? { version: revision } : {}),
          integrity: { algorithm: 'sha256', digest },
          content: snapshot,
          provenance: {
            source: 'orgo',
            capture: 'owner-transaction-snapshot-for-post-commit-delivery',
          },
        },
        ...supplied,
      ],
    };
  }

  async callback(ctx: ExecutionContext, id: string, raw: unknown, tx: Tx) {
    requirePermission(ctx, 'integrations:callback');
    const input = parse(
      z
        .object({
          status: z.enum(['succeeded', 'failed']),
          external_reference: z.string().max(1000).optional(),
          data: z.record(z.unknown()).default({}),
          error: z.string().max(1000).optional(),
        })
        .strict(),
      raw,
    );
    await lock(tx, `integration:${id}`);
    const op = await tx.integrationOperation.findFirst({
      where: { id, organization_id: ctx.organizationId },
    });
    if (!op) throw new DomainError('NOT_FOUND', 'Operation not found', 404);
    requirePermission(ctx, `${op.provider}:callback`);
    if (op.provider === 'konnaxion' && op.operation === RECONSIDERATION_OPERATION)
      throw new DomainError('FINAL_RECEIPT_FORBIDDEN', 'Reconsideration events have no final receipt', 409);
    if (['SUCCEEDED', 'FAILED'].includes(op.status)) {
      if (hash(op.receipt) !== hash(input))
        throw new DomainError(
          'RECEIPT_CONFLICT',
          'A different terminal receipt already exists',
          409,
        );
      return { id, status: op.status };
    }
    const row = await tx.integrationOperation.update({
      where: { id },
      data: {
        status: input.status === 'succeeded' ? 'SUCCEEDED' : 'FAILED',
        receipt: json(input),
        external_reference: input.external_reference,
        error:
          input.status === 'failed'
            ? (input.error ?? 'PROVIDER_REJECTED')
            : null,
        completed_at: new Date(),
      },
    });
    await recordEvent(
      tx,
      ctx,
      op.subject_type,
      op.subject_id,
      'IntegrationReceiptReceived',
      { operation_id: id, status: row.status },
    );
    return { id, status: row.status };
  }
  async get(ctx: ExecutionContext, id: string) {
    requirePermission(ctx, 'integrations:read');
    const op = await this.db.integrationOperation.findFirst({
      where: { organization_id: ctx.organizationId, id },
    });
    if (!op) throw new DomainError('NOT_FOUND', 'Operation not found', 404);
    if (op.subject_type === 'task') await this.work.getTask(ctx, op.subject_id);
    else await this.work.getCase(ctx, op.subject_id);
    return op;
  }
}
