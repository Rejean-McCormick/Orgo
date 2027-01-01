import { InteractionKernelHttpBridge } from '../interaction-kernel/http-bridge';
import { konnaxionImpactEnvelope } from '../interaction-kernel/outbound';
import { DeliveryError, type IntegrationRequest } from '../port';
import { KSM_OPERATION, ksmRoutes, validateKsmRequest } from './ksm-routes';
import { checkReconsiderationReceipt, RECONSIDERATION_OPERATION, reconsiderationEnvelope } from './reconsideration';

export class KonnaxionAdapter extends InteractionKernelHttpBridge {
  private readonly scoped = new Map<string,InteractionKernelHttpBridge>();
  private readonly reconsideration = new InteractionKernelHttpBridge(
    process.env.KONNAXION_IK_URL, process.env.KONNAXION_IK_TOKEN,
    reconsiderationEnvelope, fetch, false, checkReconsiderationReceipt,
  );
  constructor() {
    super(process.env.KONNAXION_IK_URL,process.env.KONNAXION_IK_TOKEN,konnaxionImpactEnvelope);
  }
  async execute(request:IntegrationRequest) {
    // Legacy behavior is unchanged for every non-KSM operation.
    if(request.operation!==KSM_OPERATION) {
      const input=request.input as {demo_id?:unknown}|null;
      if(input?.demo_id==='koali-scenario-mosaic') throw new DeliveryError('KSM_OPERATION_REQUIRED',false);
      const routes=ksmRoutesSafe();
      if(routes.some(r=>r.organization_id===request.organization_id)) throw new DeliveryError('KSM_OPERATION_REQUIRED',false);
      if (request.operation === RECONSIDERATION_OPERATION) return this.reconsideration.execute(request);
      return super.execute(request);
    }
    const r=ksmRoutes().find(x=>x.organization_id===request.organization_id);
    if(!r) throw new DeliveryError('KSM_ROUTE_NOT_CONFIGURED',false);
    validateKsmRequest(r,request);
    const cacheKey=r.organization_id+':'+r.token+':'+r.endpoint+':'+r.release_id;
    let bridge=this.scoped.get(cacheKey);
    if(!bridge){
      bridge=new InteractionKernelHttpBridge(r.endpoint,r.token,req=>{
        const input=validateKsmRequest(r,req);
        const env=konnaxionImpactEnvelope({...req,input});
        // Explicit participant scope; never take the target world from process.env.
        return {...env,source:{system:'orgo',organization:r.organization_id,world:r.world_key},
          target:{system:'konnaxion',organization:r.organization_id,world:r.world_key,release:String(r.release)}};
      },fetch,true);
      this.scoped.set(cacheKey,bridge);
    }
    const receipt=await bridge.execute(request);
    const input=validateKsmRequest(r,request);
    if(receipt.status!=='succeeded'||receipt.external_reference!==input.external_reference||
       (typeof receipt.data.impact_publication_id!=='number'&&typeof receipt.data.impact_publication_id!=='string'))
      throw new DeliveryError('KSM_RECEIPT_MISMATCH',false);
    return receipt;
  }
}
function ksmRoutesSafe(){try{return ksmRoutes()}catch{return []}}
