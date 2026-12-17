import { randomUUID } from 'node:crypto';
import { request } from 'node:https';
import { readFileSync } from 'node:fs';
import { checkServerIdentity } from 'node:tls';
import { DomainError, ExecutionContext } from '../../platform/contracts';

const denied=()=>new DomainError('EDUCATION_SCOPE_UNAVAILABLE','Education scope denied or unavailable',403);
const env=(key:string)=>{const v=process.env[key];if(!v)throw denied();return v;};
export async function worldScope(ctx:ExecutionContext, scope:{world_id:string;release_id:string}, teacher:boolean, participantIds:string[]=[]):Promise<void>{
  if(process.env.ORGO_EDUCATION_RUNTIME!=='local-qualification'||ctx.actorType!=='user'||!ctx.actorUserId)throw denied();
  const nonce=randomUUID(), port=Number(env('ORGO_EDU_PEER_PORT'));
  try{
    const fingerprint=env('ORGO_EDU_SERVER_FINGERPRINT').toUpperCase();
    if(!Number.isInteger(port)||port<1024||port>65535||!/^([0-9A-F]{2}:){31}[0-9A-F]{2}$/.test(fingerprint))throw denied();
    const body=JSON.stringify({organizationId:ctx.organizationId,actorUserId:ctx.actorUserId,worldId:scope.world_id,releaseId:scope.release_id,teacher,participantIds,nonce});
    await new Promise<void>((resolve,reject)=>{
      const req=request({hostname:'127.0.0.1',port,path:'/education/scope',method:'POST',agent:false,
        key:readFileSync(env('ORGO_EDU_CLIENT_KEY')),cert:readFileSync(env('ORGO_EDU_CLIENT_CERT')),ca:readFileSync(env('ORGO_EDU_CLIENT_CA')),
        minVersion:'TLSv1.3',rejectUnauthorized:true,checkServerIdentity:(host,cert)=>checkServerIdentity(host,cert)||(cert.fingerprint256!==fingerprint?Error('Peer pin mismatch'):undefined),
        headers:{'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)}},res=>{
        let size=0;const chunks:Buffer[]=[];
        res.on('data',c=>{size+=c.length;if(size>8192){req.destroy(denied());return;}chunks.push(Buffer.from(c));});
        res.on('error',reject);
        res.on('end',()=>{try{
          const result=JSON.parse(Buffer.concat(chunks).toString('utf8'));
          if(res.statusCode!==200||result.ok!==true||result.nonce!==nonce||result.organizationId!==ctx.organizationId||result.worldId!==scope.world_id||result.releaseId!==scope.release_id)throw denied();
          resolve();
        }catch{reject(denied());}});
      });
      const deadline=setTimeout(()=>req.destroy(denied()),3500);
      req.on('close',()=>clearTimeout(deadline));req.on('error',reject);req.end(body);
    });
  }catch{throw denied();}
}
