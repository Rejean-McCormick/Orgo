import { z } from 'zod';
import { DeliveryError, type IntegrationRequest } from '../port';
import { ikCanonicalize, interactionEnvelope, type InteractionEnvelope } from '../interaction-kernel/contracts';

export const RECONSIDERATION_OPERATION = 'recommend_reconsideration';

const boundedText = (max: number) => z.string().trim().min(1).max(max).refine(value => !value.includes('\0'));
const identifier = boundedText(500);
const scope = z.object({
  world: boundedText(200).optional(),
  release: boundedText(200).optional(),
});
export const recommendation = z.object({
  reason_codes: z.array(boundedText(160)).min(1).max(100),
  summary: boundedText(5000).optional(),
}).strict();

export const decisionOrigin = z.object({
  decision_id: identifier,
  interaction_id: identifier,
  correlation_id: identifier,
  request_fingerprint: z.string().regex(/^sha256:[a-f0-9]{64}$/),
  source: scope.extend({ system: z.literal('konnaxion'), organization: identifier.optional() }),
  target: scope.extend({ system: z.literal('orgo'), organization: identifier }),
});

const eventInput = z.object({ recommendation, origin: decisionOrigin }).strict();

export function reconsiderationEnvelope(request: IntegrationRequest): InteractionEnvelope {
  const parsed = eventInput.safeParse(request.input);
  if (!parsed.success || request.operation !== RECONSIDERATION_OPERATION || request.subject.type !== 'case')
    throw new DeliveryError('INVALID_RECONSIDERATION', false);
  const { origin, recommendation } = parsed.data;
  if (origin.target.organization !== request.organization_id || origin.correlation_id !== request.correlation_id ||
      (origin.source.organization && origin.source.organization !== request.organization_id) ||
      (process.env.KONNAXION_IK_WORLD && origin.source.world !== process.env.KONNAXION_IK_WORLD))
    throw new DeliveryError('RECONSIDERATION_SCOPE_MISMATCH', false);
  const event = interactionEnvelope.safeParse({
    specversion: 'ik/1.1',
    class: 'event',
    id: request.operation_id,
    time: new Date().toISOString(),
    profile: { id: 'operational.reconsideration.recommended', version: '1.0.0' },
    source: origin.target,
    target: { ...origin.source, organization: request.organization_id },
    subject: { type: 'decision', id: origin.decision_id },
    causation_id: origin.interaction_id,
    correlation_id: origin.correlation_id,
    idempotency_key: request.idempotency_key,
    data: { ...recommendation, authority_effect: 'none' },
    artifact_refs: [],
    response: { acceptance_receipt: true, final_receipt: false },
  });
  if (!event.success) throw new DeliveryError('INVALID_RECONSIDERATION', false);
  try {
    ikCanonicalize(event.data);
  } catch {
    throw new DeliveryError('INVALID_RECONSIDERATION', false);
  }
  return event.data;
}

export function checkReconsiderationReceipt(event: InteractionEnvelope, value: unknown) {
  const result = z.object({
    specversion: z.literal('ik/1.1'),
    record_type: z.literal('receipt'),
    id: z.string().min(8).max(200),
    time: z.string().datetime({ offset: true }),
    status: z.literal('accepted'),
    interaction_id: z.literal(event.id),
    correlation_id: z.literal(event.correlation_id!),
    external_reference: z.literal('orgo:reconsideration:' + event.id),
    source: z.object({ system: z.literal('konnaxion'), organization: identifier }).merge(scope).strict(),
    target: z.object({ system: z.literal('orgo'), organization: identifier }).merge(scope).strict(),
    retryable: z.literal(false),
    code: z.null(),
    data: z.object({ authority_effect: z.literal('none') }),
  }).safeParse(value);
  if (!result.success || ikCanonicalize(result.data.target) !== ikCanonicalize(event.source) ||
      ikCanonicalize(result.data.source) !== ikCanonicalize(event.target))
    throw new DeliveryError('RECONSIDERATION_RECEIPT_MISMATCH', false);
  return result.data.id;
}
