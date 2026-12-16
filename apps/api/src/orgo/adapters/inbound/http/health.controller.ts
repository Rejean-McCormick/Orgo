import { requireAdmission, verifyIdentity } from '../../../platform/runtime-admission';
import { Inject } from '@nestjs/common';
import { Controller, Get, ServiceUnavailableException } from '@nestjs/common';
import { Database } from '../../../platform/database';
import { failureFacts } from '../../../platform/failure-facts';
import { Public } from './boundary';
@Public()
@Controller('health')
export class HealthController {
  constructor(@Inject(Database) private readonly db: Database) {}
  @Get('live') live() {
    return { status: 'alive' };
  }
  @Get('ready') async ready() {
    try {
      await requireAdmission();
      await this.db.$queryRaw`SELECT 1`;
      await verifyIdentity(this.db);
      return { status: 'ready' };
    } catch (error) {
      if (process.env.ORGO_KOALI_FAILURE_DIAGNOSTICS === '1') {
        console.error(JSON.stringify({ event: 'orgo.health.database_failed', ...failureFacts(error) }));
      }
      throw new ServiceUnavailableException('Database unavailable');
    }
  }
  @Get('dependencies') dependencies() {
    return {
      required: ['postgres'],
      optional: ['spaces', 'kristal', 'konnaxion', 'architect', 'koa', 'smtp'],
    };
  }
}
