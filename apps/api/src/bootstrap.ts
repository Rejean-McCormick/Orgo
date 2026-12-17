import { drain, DrainClosing } from './orgo/platform/drain';
import { fixtureStage, startAdmission, requireAdmission, profile } from './orgo/platform/runtime-admission';
import type { Request, Response, NextFunction } from 'express';
import { requestTelemetry } from './orgo/platform/telemetry';
import { validateTandemSso } from './orgo/modules/identity/tandem-sso-policy';
import 'reflect-metadata';
import { NestFactory } from '@nestjs/core';
import { json } from 'express';
import { AppModule } from './app.module';
import { Errors } from './orgo/adapters/inbound/http/boundary';
export async function createApp() {
  await startAdmission('api');
  validateTandemSso();
  fixtureStage('nest_create');
  const app = await NestFactory.create(AppModule, {
    bodyParser: false,
    logger: ['error', 'warn'],
  });
  if (profile()) app.use((req: Request, res: Response, next: NextFunction) => {
    if (req.method === 'GET' && req.originalUrl === '/health/live') { next(); return; }
    const refuse = () => { if(!res.destroyed&&!res.writableEnded)res.status(503).json({ok:false,data:null,error:{code:'ADMISSION_UNAVAILABLE',message:'Admission unavailable',details:{}}}); };
    void requireAdmission().then(() => {
      if(res.destroyed||res.writableEnded)return;
      if(!drain.enabled){next();return;}
      // The synchronous ticket acquisition is the application cutoff; pending
      // admission checks cannot enter once DRAINING has been observed.
      try {
        const ticket=drain.enter();
        res.once('finish',()=>drain.leave(ticket,res.statusCode>=500));
        res.once('close',()=>{if(!res.writableFinished)drain.leave(ticket,true);});
        try{drain.scope(ticket,()=>next());}catch(e){drain.leave(ticket,true);next(e);}
      } catch(e){ if(e instanceof DrainClosing)refuse();else next(e); }
    },refuse);
  });
  app.use(requestTelemetry);
  app.use('/api/v3/ingress/email', json({ limit: '1600kb' }));
  app.use('/api/v3/work', json({ limit: '1500kb' }));
  app.use(json({ limit: '256kb' }));
  app.setGlobalPrefix('api/v3', {
    exclude: ['health/live', 'health/ready', 'health/dependencies'],
  });
  app.useGlobalFilters(new Errors());
  app.use(
    (
      _req: unknown,
      res: { setHeader(k: string, v: string): void },
      next: () => void,
    ) => {
      res.setHeader('X-Content-Type-Options', 'nosniff');
      res.setHeader('Cache-Control', 'no-store');
      next();
    },
  );
  if (process.env.CORS_ORIGIN)
    app.enableCors({
      origin: process.env.CORS_ORIGIN.split(','),
      allowedHeaders: [
        'Content-Type',
        'Authorization',
        'Idempotency-Key',
        'X-Correlation-ID',
        'X-Organization-ID',
      ],
    });
  app.enableShutdownHooks();
  fixtureStage('nest_init');
  await app.init();
  fixtureStage('nest_initialized');
  return app;
}
