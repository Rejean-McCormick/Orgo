import {PGlite} from '@electric-sql/pglite';
import {PGLiteSocketServer} from '@electric-sql/pglite-socket';
import {readFile,readdir,writeFile,access,unlink} from 'node:fs/promises';
import {createRequire} from 'node:module';
import path from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';
const [root,control,portArg,marker]=process.argv.slice(2);
const port=Number(portArg);
if(!path.isAbsolute(root)||!path.isAbsolute(control)||!Number.isInteger(port)||port<1||port>65535||!/^[a-f0-9]{32}$/.test(marker))throw Error('invalid fixture');
const api=path.join(root,'apps/api');
const url='postgresql://postgres:postgres@127.0.0.1:'+port+'/postgres?connection_limit=1&pgbouncer=true';
const exists=async f=>{try{await access(path.join(control,f));return true;}catch(e){if(e.code==='ENOENT')return false;throw e;}};
const write=async (f,data)=>writeFile(path.join(control,f),JSON.stringify(data),{flag:'wx'});
const db=await PGlite.create();
let server,client,ok=false;
try{
 const dir=path.join(api,'prisma/migrations');const migrations=(await readdir(dir)).filter(x=>/^\d/.test(x)).sort();
 if(migrations.length!==2)throw Error('migration mismatch');
 for(const m of migrations)await db.exec(await readFile(path.join(dir,m,'migration.sql'),'utf8'));
 await db.exec('CREATE TABLE public.ops10c4b3_probe (marker text NOT NULL)');
 await db.query('INSERT INTO public.ops10c4b3_probe(marker) VALUES ($1)',[marker]);
 server=new PGLiteSocketServer({db,host:'127.0.0.1',port,maxConnections:8});await server.start();
 const {PrismaClient}=createRequire(path.join(api,'package.json'))('@prisma/client');
 client=new PrismaClient({datasourceUrl:url});const seen=await client.$queryRaw`SELECT marker FROM public.ops10c4b3_probe`;
 if(seen.length!==1||seen[0].marker!==marker)throw Error('fixture identity mismatch');
 await client.$disconnect();client=undefined;
 await db.exec('DROP TABLE public.ops10c4b3_probe');
 await write('ready.json',{marker,migrations:2,prisma:true});
 console.log('OPS4B3_PGLITE_READY');
 while(!await exists('stop')){
   if(await exists('snapshot.request')){
     const heartbeat=await db.query('SELECT count(*)::int AS n FROM public.worker_heartbeats');
     const seed=await db.query("SELECT count(*)::int AS n FROM public.organizations o JOIN public.user_accounts u ON u.organization_id=o.id WHERE o.slug='fixture-legacy-adopt' AND u.email='fixture-seed@example.test'");
     await unlink(path.join(control,'snapshot.request'));
     await write('snapshot.json',{heartbeat:heartbeat.rows[0].n,seed:seed.rows[0].n});
   }
   await delay(100);
 }
 ok=true;
}finally{
 if(client)await client.$disconnect();
 if(server)await server.stop();
 await db.close();
 if(ok)console.log('OPS4B3_PGLITE_CLOSED');
}
