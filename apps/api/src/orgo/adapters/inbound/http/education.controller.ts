import { Body, Controller, Get, Inject, Param, Post, Header } from '@nestjs/common';
import { ExecutionContext, parse, uuid } from '../../../platform/contracts';
import { EducationService } from '../../../modules/education/education.service';
import { Ctx } from './boundary';
@Controller('education/sessions')
export class EducationController {
  constructor(@Inject(EducationService) private readonly education:EducationService){}
  @Post() @Header('Cache-Control','no-store') create(@Ctx() ctx:ExecutionContext,@Body() body:unknown){return this.education.create(ctx,body);}
  @Get(':id/evidence') @Header('Cache-Control','no-store') evidence(@Ctx() ctx:ExecutionContext,@Param('id') id:string){return this.education.evidence(ctx,parse(uuid,id));}
  @Get(':id') @Header('Cache-Control','no-store') get(@Ctx() ctx:ExecutionContext,@Param('id') id:string){return this.education.get(ctx,parse(uuid,id));}
  @Post(':id/actions') @Header('Cache-Control','no-store') act(@Ctx() ctx:ExecutionContext,@Param('id') id:string,@Body() body:unknown){return this.education.act(ctx,parse(uuid,id),body);}
}
