import { fixtureStage, requireAdmission } from './orgo/platform/runtime-admission';
import { createApp } from './bootstrap';
async function main() {
  fixtureStage('api_create');
  const app = await createApp();
  fixtureStage('api_created');
  try {
    await requireAdmission();
    fixtureStage('api_listen');
    await app.listen(Number(process.env.PORT ?? 21111), process.env.ORGO_BIND_HOST ?? '0.0.0.0');
  } catch (error) { await app.close(); throw error; }
  fixtureStage('api_listening');
  console.log(
    JSON.stringify({
      event: 'orgo.api.ready',
      port: process.env.ORGO_ADMISSION_PROFILE === 'fixture-10b2' || process.env.ORGO_ADMISSION_PROFILE === 'protected-postgres-fixture'
        ? app.getHttpServer().address().port : Number(process.env.PORT ?? 21111),
    }),
  );
}
main().catch((error) => {
  fixtureStage('api_failure',error);
  console.error('Orgo API startup failed');
  process.exitCode = 1;
});
