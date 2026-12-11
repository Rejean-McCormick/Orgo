// Orgo-owned local PGlite socket only. Match scripts/test-pglite.mjs.
export function localPgliteUrl(port) {
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('Invalid local PGlite port');
  }
  return `postgresql://postgres:postgres@127.0.0.1:${port}/postgres?connection_limit=1&pgbouncer=true`;
}
