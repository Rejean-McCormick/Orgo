import { Body, Controller, Get, Header, Headers, Inject, Param, Post } from '@nestjs/common';
import type { ExecutionContext } from '../../../platform/contracts';
import { InteractionKernelService } from '../../../modules/interaction-kernel/interaction-kernel.service';
import { Ctx } from './boundary';

@Controller('ik')
export class InteractionKernelController {
  constructor(@Inject(InteractionKernelService) private readonly ik: InteractionKernelService) {}

  @Get('receipts/:signalId')
  @Header('Cache-Control', 'no-store')
  receipt(@Ctx() ctx: ExecutionContext, @Param('signalId') signalId: string,
          @Headers('x-ik-acceptance-id') acceptanceId: string) {
    return this.ik.decisionReceipt(ctx, signalId, acceptanceId);
  }

  @Post('interactions')
  receive(@Ctx() ctx: ExecutionContext, @Body() body: unknown) {
    return this.ik.receive(ctx, body);
  }
}
