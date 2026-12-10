/** Allowlisted diagnostic metadata only; never serialize exception messages or payloads. */
export function failureFacts(error: unknown): Record<string, string> {
  if (!error || typeof error !== 'object') return { failure_kind: 'unknown' };
  const item = error as Record<string, unknown>;
  const knownNames = ['PrismaClientKnownRequestError', 'PrismaClientUnknownRequestError',
    'PrismaClientInitializationError', 'PrismaClientRustPanicError',
    'PrismaClientValidationError', 'TypeError', 'Error', 'DomainError', 'ServiceUnavailableException'];
  const kind = typeof item.name === 'string' && knownNames.includes(item.name) ? item.name : 'unknown';
  const facts: Record<string, string> = { failure_kind: kind };
  const code = item.code ?? item.errorCode;
  if (typeof code === 'string' && /^P[0-9]{4}$/.test(code)) {
    facts.prisma_code = code;
    if (code === 'P2010' && item.meta && typeof item.meta === 'object') {
      const sqlstate = (item.meta as Record<string, unknown>).code;
      if (typeof sqlstate === 'string' && /^[0-9A-Z]{5}$/.test(sqlstate)) facts.sqlstate = sqlstate;
    }
  } else if (typeof code === 'string' && ['ECONNRESET', 'ECONNREFUSED', 'ETIMEDOUT', 'EPIPE'].includes(code)) {
    facts.transport_code = code;
  }
  return facts;
}
