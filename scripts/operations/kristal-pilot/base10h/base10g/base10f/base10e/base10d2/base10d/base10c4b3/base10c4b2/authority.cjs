// Test authority only; exact launch registry maintained by disposable harness.
// No sign key exported except public half; no durable witness or TLS.
const {createServer}=require('node:http');
const {generateKeyPairSync,randomUUID,sign,timingSafeEqual}=require('node:crypto');
const {readFileSync,writeFileSync}=require('node:fs');
const [registry,ready]=process.argv.slice(2);
const {privateKey,publicKey}=generateKeyPairSync('ed25519');
const keyId=randomUUID().replaceAll('-','');
const history=new Map(),operations=new Set();
const equal=(a,b)=>typeof a==='string'&&typeof b==='string'&&Buffer.byteLength(a)===Buffer.byteLength(b)&&timingSafeEqual(Buffer.from(a),Buffer.from(b));
const send=(res,status,body)=>{res.writeHead(status,{'content-type':'application/json'});res.end(JSON.stringify(body));};
const server=createServer(async(req,res)=>{
 try{
  if(req.method!=='POST'||req.url!=='/decision')return send(res,404,{});
  let size=0;const chunks=[];for await(const chunk of req){size+=chunk.length;if(size>8192){res.destroy();return;}chunks.push(chunk);}
  const r=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  const snapshot=JSON.parse(readFileSync(registry,'utf8'));
  const item=snapshot.entries[r.launch];
  const maintenancePurpose=['migrate','seed'].includes(r.purpose);
  if(snapshot.phase!==(maintenancePurpose?'maintenance':'active'))return send(res,403,{});
  if(!item || !equal(req.headers.authorization,'Bearer '+item.token) || !['check','consume'].includes(r.phase) ||
      !/^[a-f0-9-]{36}$/.test(r.nonce) || Object.keys(r).sort().join(',')!==[...Object.keys(item.binding),'nonce','phase'].sort().join(',') ||
      !Object.keys(item.binding).every(k=>item.binding[k]===r[k]))return send(res,403,{});
  const m=item.mode;
  const h=history.get(r.launch)||{nonces:new Set(),n:0};
  if(h.nonces.has(r.nonce)||m==='closed')return send(res,403,{});
  h.nonces.add(r.nonce);h.n++;history.set(r.launch,h);
  const maintenance=['migrate','seed'].includes(r.purpose);
  if((maintenance&&operations.has(r.operation))||(!maintenance&&r.phase==='consume'))return send(res,403,{});
  if(m==='timeout'){setTimeout(()=>send(res,403,{}),2500);return;}
  if(m==='oversized'){res.writeHead(200);res.end('x'.repeat(20000));return;}
  if(m==='redirect'){res.writeHead(302,{location:'/other'});res.end();return;}
  if(m==='malformed') {res.writeHead(200);res.end('{');return;}
  if(m==='replay'&&h.previous)return send(res,200,h.previous);
  const now=Date.now();
  const adverse=m==='draining'||(m==='after_first'&&h.n>1)||(m==='before_runtime'&&h.n>2)||(m==='before_listen'&&h.n>4);
  const d={...r,keyId,issued:now-5,expires:now+3000,number:h.n,state:adverse?'DRAINING':maintenance?'MAINTENANCE':'ACTIVE',anchored:true,pending:m==='pending',predecessorFenced:m!=='unfenced',approvalConsumed:m!=='unconsumed',sqlGranted:true,quarantine:m==='quarantine',operationConsumed:r.phase==='consume'};
  if(m==='expired'){d.issued=now-5000;d.expires=now-1000;}
  if(m==='future'){d.issued=now+1000;d.expires=now+2000;}
  if(m==='wrong_generation')d.generation++;
  if(m==='wrong_key')d.keyId='0'.repeat(32);
  if(m==='wrong_policy')d.policy='0'.repeat(64);
  if(m==='wrong_launch')d.launch='0'.repeat(32);
  if(m==='wrong_purpose')d.purpose=r.purpose==='api'?'worker':'api';
  if(m==='stale_number')d.number=1;
  if(r.phase==='consume'&&m==='valid'&&maintenance) operations.add(r.operation);
  const bytes=Buffer.from(JSON.stringify(d));const signature=sign(null,bytes,privateKey);
  if(m==='forged')signature[0]^=1;
  const envelope={body:bytes.toString('base64url'),signature:signature.toString('base64url')};
  h.previous=envelope;send(res,200,envelope);
 }catch{if(!res.headersSent)send(res,400,{});else res.destroy();}
});
server.requestTimeout=5000;server.headersTimeout=5000;
server.listen(0,'127.0.0.1',()=>writeFileSync(ready,JSON.stringify({port:server.address().port,keyId,publicKey:publicKey.export({type:'spki',format:'pem'})}),{flag:'wx'}));
