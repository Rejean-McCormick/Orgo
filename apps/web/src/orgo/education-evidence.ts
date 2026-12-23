/** Split one reviewed snapshot for offline readers capped at 400,000 UTF-8 bytes.
 * Preserve the original envelope for an ordinary single-file download.
 */
export type ReviewedEvidence = {
  format: 'orgo.education-reviewed-evidence/1';
  session_id: string;
  mission_id: string;
  source_version: string;
  course_id: string | null;
  revision: number;
  automatic_grade: false;
  items: {review: 'teacher_accepted'; step_id: string}[];
};

const MAX_BYTES = 400_000;
const encode = (data: unknown) => new Blob([JSON.stringify(data)], {type: 'application/json'});

export function evidenceFiles(data: ReviewedEvidence, sessionId: string, revision: number): Blob[] {
  if (!data || data.format !== 'orgo.education-reviewed-evidence/1' ||
      data.session_id !== sessionId || data.revision !== revision) {
    throw Error('Séance ou révision modifiée. Actualisez la séance avant tout export.');
  }
  if (data.automatic_grade !== false || !Array.isArray(data.items) || data.items.length > 80 ||
      data.items.some(item => item.review !== 'teacher_accepted')) {
    throw Error('Export des observations invalide.');
  }
  const single = encode(data);
  if (single.size <= MAX_BYTES) return [single];

  // One item cannot be split. Use the largest possible ordinal and batch
  // count for a conservative bound, then verify the final encoded sizes.
  const total = data.items.length;
  const envelope = encode({...data, items: [], batch: {number: total, count: total, total_items: total}}).size;
  const parts: ReviewedEvidence['items'][] = [];
  let group: ReviewedEvidence['items'] = [];
  let size = envelope;
  for (const item of data.items) {
    const bytes = encode(item).size;
    if (envelope + bytes > MAX_BYTES) throw Error('Une observation dépasse la limite de 400 Ko.');
    if (size + bytes + (group.length ? 1 : 0) > MAX_BYTES) {
      parts.push(group);
      group = [];
      size = envelope;
    }
    size += bytes + (group.length ? 1 : 0);
    group.push(item);
  }
  if (group.length) parts.push(group);
  if (parts.length < 2) throw Error('Taille de l’export incohérente.');
  return parts.map((items, index) => {
    const file = encode({...data, items, batch: {number: index + 1, count: parts.length, total_items: total}});
    if (file.size > MAX_BYTES) throw Error('Lot trop volumineux.');
    return file;
  });
}
