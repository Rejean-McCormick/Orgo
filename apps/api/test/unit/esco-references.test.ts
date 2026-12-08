import { test } from 'node:test';
import assert from 'node:assert/strict';
import { taskSemanticRefs, roleSemanticRefs, roleSemanticPatch, normalizeTaskMetadata } from '../../src/orgo/platform/esco-references';
const occupation = 'http://data.europa.eu/esco/occupation/4910419f-b4af-4f59-b544-9dbebc8a74f0';
const skill = 'http://data.europa.eu/esco/skill/8efb6150-2c43-4109-b3cd-41c3451698ea';
const knowledge = 'http://data.europa.eu/esco/skill/97902800-f9e0-4a73-8826-6cc42f874a18';
const block = { esco_release: '1.2.1', occupation_refs: [occupation], skill_refs: [skill], knowledge_refs: [knowledge] };
test('ESCO annotation is normalized as unverified and metadata preserved', () => {
  const value = { site: 'A', semantic_refs: block };
  assert.deepEqual(normalizeTaskMetadata(value), { site: 'A', semantic_refs: { ...block, resolution_status: 'unverified' } });
  assert.deepEqual(value, { site: 'A', semantic_refs: block });
  assert.deepEqual(normalizeTaskMetadata({ site: 'A' }), { site: 'A' });
  assert.deepEqual(normalizeTaskMetadata({ semantic_refs: null }), { semantic_refs: null });
});
test('ESCO annotation rejects forged verification, malformed URI, release and duplicate refs', () => {
  for (const bad of [
    { ...block, esco_release: '2.0.0' },
    { ...block, resolution_status: 'verified' },
    { ...block, skill_refs: [occupation] },
    { ...block, skill_refs: [skill + '\n'] },
    { ...block, skill_refs: [skill.replace('http:', 'https:')] },
    { ...block, skill_refs: ['https://example.test/skill/a'] },
    { ...block, skill_refs: [skill, skill] },
    { ...block, knowledge_refs: [skill] },
    { ...block, world_id: 'forged' },
    { ...block, skill_refs: Array(65).fill(skill) },
  ]) assert.equal(taskSemanticRefs.safeParse(bad).success, false, JSON.stringify(bad));
});
test('roles classify occupations only; role mutation uses expected revision and explicit clear', () => {
  assert.equal(roleSemanticRefs.safeParse(block).success, false);
  const role = { ...block, skill_refs: [], knowledge_refs: [] };
  assert.equal(roleSemanticPatch.safeParse({ semantic_revision: 0, semantic_refs: role }).success, true);
  assert.equal(roleSemanticPatch.safeParse({ semantic_revision: 1, semantic_refs: null }).success, true);
  assert.equal(roleSemanticPatch.safeParse({ semantic_refs: role }).success, false);
  assert.equal(roleSemanticPatch.safeParse({ semantic_revision: -1, semantic_refs: role }).success, false);
});
