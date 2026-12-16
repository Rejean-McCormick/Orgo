import { createPublicKey, randomUUID, verify } from 'node:crypto';

export type Purpose = 'api' | 'worker';
export class AdmissionDenied extends Error {
  constructor() { super('Protected admission unavailable'); this.name = 'AdmissionDenied'; }
}
function demand(ok: unknown): asserts ok { if (!ok) throw new AdmissionDenied(); }
export function profile(env: NodeJS.ProcessEnv = process.env): boolean {
  const mode = env.ORGO_ADMISSION_PROFILE;
  const configured = Object.keys(env).some(k => k.startsWith('ORGO_ADMISSION_') && k !== 'ORGO_ADMISSION_PROFILE');
  if (mode === undefined && !configured) return false;
  demand(mode === 'fixture-10b2');
  return true;
}
export type Binding = { instance: string; generation: number; epoch: number; purpose: Purpose; role: string; database: string; cluster: string; marker: string };
export type Challenge = Binding & { nonce: string; pid: number };
export type Decision = Challenge & { issued: number; expires: number; state: string; anchored: boolean; pending: boolean; predecessorFenced: boolean; approvalConsumed: boolean; sqlGranted: boolean };
export function binding(purpose: Purpose, env: NodeJS.ProcessEnv = process.env): Binding {
  demand(profile(env));
  const instance = env.ORGO_ADMISSION_INSTANCE ?? '', marker = env.ORGO_ADMISSION_MARKER ?? '', cluster = env.ORGO_ADMISSION_CLUSTER ?? '';
  const generation = Number(env.ORGO_ADMISSION_GENERATION), epoch = Number(env.ORGO_ADMISSION_EPOCH);
  demand(/^fixture-[a-f0-9]{32}$/.test(instance) && /^ops09-[a-f0-9]{32}$/.test(marker) && /^\d{10,24}$/.test(cluster));
  demand(Number.isSafeInteger(generation) && generation > 0 && Number.isSafeInteger(epoch) && epoch > 0);
  return { instance, generation, epoch, purpose, role: 'fixture_' + purpose, database: 'fixture_source', cluster, marker };
}
export function checkDecision(raw: unknown, request: Challenge, key: string, now: number): void {
  demand(raw && typeof raw === 'object');
  const e = raw as Record<string, unknown>;
  demand(Object.keys(e).sort().join(',') === 'body,signature' && typeof e.body === 'string' && typeof e.signature === 'string');
  demand(e.body.length <= 12000 && /^[A-Za-z0-9_-]+$/.test(e.body) && /^[A-Za-z0-9_-]{86}$/.test(e.signature));
  const bytes = Buffer.from(e.body, 'base64url');
  const pub = createPublicKey(key);
  demand(pub.asymmetricKeyType === 'ed25519' && verify(null, bytes, pub, Buffer.from(e.signature, 'base64url')));
  const d = JSON.parse(bytes.toString('utf8')) as Decision;
  demand(d && typeof d === 'object');
  const keys = [...Object.keys(request), 'issued','expires','state','anchored','pending','predecessorFenced','approvalConsumed','sqlGranted'].sort().join(',');
  demand(Object.keys(d).sort().join(',') === keys);
  for (const k of Object.keys(request) as (keyof Challenge)[]) demand(d[k] === request[k]);
  demand(Number.isSafeInteger(d.issued) && Number.isSafeInteger(d.expires) && d.issued <= now && now < d.expires && d.expires - d.issued <= 4000 && now - d.issued <= 4000);
  demand(d.state === 'ACTIVE' && d.anchored === true && d.pending === false && d.predecessorFenced === true && d.approvalConsumed === true && d.sqlGranted === true);
}
export class Gate {
  private closed = false;
  constructor(readonly expected: Binding, private readonly key: string, private readonly ask: (r: Challenge) => Promise<unknown>, private readonly now = Date.now) {}
  async check(): Promise<void> {
    try {
      demand(!this.closed);
      const r = { ...this.expected, nonce: randomUUID(), pid: process.pid };
      checkDecision(await this.ask(r), r, this.key, this.now());
      demand(!this.closed);
    } catch { this.closed = true; throw new AdmissionDenied(); }
  }
  close(): void { this.closed = true; }
}
export function fixtureGate(purpose: Purpose): Gate {
  const b = binding(purpose);
  const url = new URL(process.env.ORGO_ADMISSION_URL ?? '');
  demand(url.protocol === 'http:' && url.hostname === '127.0.0.1' && url.port && url.pathname === '/decision' && !url.username && !url.password && !url.search && !url.hash);
  const key = Buffer.from(process.env.ORGO_ADMISSION_PUBLIC_KEY ?? '', 'base64').toString('utf8');
  demand(createPublicKey(key).asymmetricKeyType === 'ed25519');
  return new Gate(b, key, async request => {
    const response = await fetch(url, { method: 'POST', headers: {'content-type':'application/json'}, body: JSON.stringify(request), redirect: 'error', signal: AbortSignal.timeout(1500) });
    demand(response.status === 200);
    const text = await response.text(); demand(text.length <= 16000);
    return JSON.parse(text);
  });
}
