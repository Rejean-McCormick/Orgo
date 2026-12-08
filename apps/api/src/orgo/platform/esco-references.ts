import { z } from 'zod';
import { parse } from './contracts';

// Syntax only. Orgo does not own ESCO or claim catalogue resolution.
const uri = (kind: 'occupation' | 'skill') =>
  z.string().length(`http://data.europa.eu/esco/${kind}/`.length + 36).regex(new RegExp(`^http://data\\.europa\\.eu/esco/${kind}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`));
const refs = (kind: 'occupation' | 'skill') =>
  z.array(uri(kind)).max(64).refine((values) => new Set(values).size === values.length, 'Duplicate ESCO reference');

const block = z.object({
  esco_release: z.literal('1.2.1'),
  occupation_refs: refs('occupation'),
  skill_refs: refs('skill'),
  knowledge_refs: refs('skill'),
  // A caller may echo an existing annotation, but cannot assert verification.
  resolution_status: z.literal('unverified').default('unverified'),
}).strict();

export const taskSemanticRefs = block.refine(
  (value) => !value.skill_refs.some((ref) => value.knowledge_refs.includes(ref)),
  'A concept cannot be annotated as both skill and knowledge in one block',
);
export const roleSemanticRefs = block.refine(
  (value) => value.skill_refs.length === 0 && value.knowledge_refs.length === 0,
  'Role annotations classify occupations; classify skills and knowledge on tasks',
);
export const roleSemanticPatch = z.object({
  semantic_revision: z.number().int().min(0).max(2147483646),
  semantic_refs: roleSemanticRefs.nullable(),
}).strict();

export function normalizeTaskMetadata(value: Record<string, unknown>) {
  if (!Object.prototype.hasOwnProperty.call(value, 'semantic_refs')) return value;
  return { ...value, semantic_refs: parse(taskSemanticRefs.nullable(), value.semantic_refs) };
}
