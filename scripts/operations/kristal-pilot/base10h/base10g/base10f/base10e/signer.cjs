// Fixture signer. Ephemeral Ed25519 key; no production key-management claim.
const {createServer}=require('node:http');
const {generateKeyPairSync,randomUUID,sign}=require('node:crypto');
const {readFileSync,writeFileSync}=require('node:fs');
const cfg=JSON.parse(readFileSync(process.argv[2],'utf8'));
const {privateKey,publicKey}=generateKeyPairSync('ed25519');
const keyId=randomUUID().replaceAll('-','');
function response(res,status,body){if(!res.destroyed){res.writeHead(status,{'content-type':'application/json'});res.end(JSON.stringify(body));}}
const server=createServer(async(req,res)=>{
 try{
  if(req.method!=='POST'||req.url!=='/decision'||!/^Bearer [a-f0-9]{64}$/.test(req.headers.authorization||''))return response(res,403,{});
  let size=0;const chunks=[];for await(const ch of req){size+=ch.length;if(size>8192)return response(res,403,{});chunks.push(ch);}
  const r=await fetch(cfg.authorityUrl,{method:'POST',headers:{'content-type':'application/json','authorization':req.headers.authorization,'X-Fixture-Bridge':cfg.bridge},body:Buffer.concat(chunks),redirect:'error',signal:AbortSignal.timeout(1400)});
  if(r.status!==200)return response(res,403,{});
  const raw=await r.text();if(raw.length>12000)return response(res,403,{});
  const d=JSON.parse(raw);if(d.anchored!==true||d.pending!==false||d.expires<=Date.now()||d.issued>Date.now())return response(res,403,{});
  const bytes=Buffer.from(JSON.stringify({...d,keyId}));response(res,200,{body:bytes.toString('base64url'),signature:sign(null,bytes,privateKey).toString('base64url')});
 }catch{response(res,403,{});}
});server.requestTimeout=2000;server.headersTimeout=2000;
server.listen(0,'127.0.0.1',()=>writeFileSync(cfg.ready,JSON.stringify({port:server.address().port,keyId,publicKey:publicKey.export({type:'spki',format:'pem'})}),{flag:'wx'}));
