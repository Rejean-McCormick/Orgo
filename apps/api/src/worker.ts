import { drain, DrainClosing, monitorDrain, runUnit } from './orgo/platform/drain';
import { protectedRequested, protectedObserve } from './orgo/platform/protected-runtime';
import { fixtureStage, startAdmission, requireWorker, AdmissionDenied } from './orgo/platform/runtime-admission';
import { ProcessManager } from './orgo/modules/orchestration/process-manager.service';
import { Commands, Database } from './orgo/platform/database';
import { OperationsService } from './orgo/modules/integrations/operations.service';
import { publishKsmTaskEvents } from './orgo/modules/integrations/ksm-impact.service';
import { failureFacts } from './orgo/platform/failure-facts';
import { randomUUID } from 'node:crypto';
import 'reflect-metadata';
import { NestFactory } from '@nestjs/core';
import { setTimeout } from 'node:timers/promises';
import { RuntimeModule } from './orgo/runtime.module';
import { OutboxWorker } from './orgo/platform/outbox/worker.service';
import { EscalationService } from './orgo/modules/orchestration/escalation.service';
async function main() {
  await startAdmission('worker');
  fixtureStage('worker_context');
  const app = await NestFactory.createApplicationContext(RuntimeModule, {
    logger: ['error', 'warn'],
  });
  fixtureStage('worker_context_ready');
  const worker = app.get(OutboxWorker),
    escalation = app.get(EscalationService);
  const processes = app.get(ProcessManager),
    db = app.get(Database),
    workerId = randomUUID(),
    startedAt = new Date();
  let lastKsm = 0;
  let lastProcess = 0,
    lastCleanup = 0;
  let stop = false,
    lastEscalation = 0;
  process.once('SIGTERM', () => {
    stop = true;
  });
  process.once('SIGINT', () => {
    stop = true;
  });
  let monitor:Promise<boolean>|undefined;
  if(protectedRequested()){drain.arm('worker');monitor=monitorDrain(protectedObserve);}
  let finished=false;
  try {
  while (!stop && (!drain.enabled||drain.isOpen())) {
    let stage = 'heartbeat';
    try {
      if (Date.now() - lastProcess >= 5000) {
        await runUnit(requireWorker,async()=>{await db.workerHeartbeat.upsert({
          where: { id: workerId },
          create: {
            id: workerId,
            last_seen_at: new Date(),
            started_at: startedAt,
          },
          update: { last_seen_at: new Date() },
        });});
        stage = 'processes';
        await runUnit(requireWorker,()=>processes.tick());
        if (Date.now() - lastCleanup > 3600000) {
          stage = 'cleanup';
          const before = new Date(Date.now() - 86400000);
          await runUnit(requireWorker,async()=>{
            await db.rateLimitBucket.deleteMany({where:{window_start:{lt:before}}});
            await requireWorker();
            await db.oidcAttempt.deleteMany({where:{expires_at:{lt:before}}});
            await requireWorker();
            await db.workerHeartbeat.deleteMany({where:{last_seen_at:{lt:new Date(Date.now()-7*86400000)}}});
          });
          lastCleanup = Date.now();
        }
        lastProcess = Date.now();
      }
      if (Date.now() - lastEscalation >= 30000) {
        stage = 'escalation';
        await runUnit(requireWorker,()=>escalation.tick());
        lastEscalation = Date.now();
      }
      // KSM is an optional admitted unit; preserve native drain semantics.
      if (process.env.KSM_IK_ROUTES_FILE && Date.now() - lastKsm >= 30000) {
        stage = 'ksm-impact';
        lastKsm = Date.now();
        try {
          await runUnit(requireWorker, () =>
            publishKsmTaskEvents(db, app.get(Commands), app.get(OperationsService)));
        } catch (error) {
          if (error instanceof DrainClosing || error instanceof AdmissionDenied ||
              (drain.enabled && drain.state === 'UNCERTAIN')) throw error;
          console.error(JSON.stringify({ event: 'orgo.ksm.impact_scan_failed' }));
        }
      }
      stage = 'outbox';
      if (!(await runUnit(requireWorker,()=>worker.tick()))) await setTimeout(1000);
    } catch (error) {
      if(error instanceof DrainClosing&&drain.state==='DRAINING')break;
      if(drain.enabled&&drain.state==='UNCERTAIN')throw error;
      if (error instanceof AdmissionDenied) throw error;
      console.error(JSON.stringify({ event: 'orgo.worker.tick_failed',
        ...(process.env.ORGO_KOALI_FAILURE_DIAGNOSTICS === '1' ? { stage, ...failureFacts(error) } : {}),
      }));
      await setTimeout(2000);
    }
  }
  if(monitor){
    if(stop&&drain.state==='OPEN')drain.fail();
    finished=await monitor;
  }
  } finally {
    if(drain.enabled&&!finished)drain.fail();
    if(monitor)await monitor;
    await app.close();
    if(drain.enabled){
      if(finished){try{finished=(await protectedObserve())==='DRAINING';}catch{finished=false;}}
      if(!drain.receipt(finished))process.exitCode=1;
    }
  }
}
main().catch((error) => {
  fixtureStage('worker_failure',error);
  console.error('Orgo worker startup failed');
  process.exitCode = 1;
});
