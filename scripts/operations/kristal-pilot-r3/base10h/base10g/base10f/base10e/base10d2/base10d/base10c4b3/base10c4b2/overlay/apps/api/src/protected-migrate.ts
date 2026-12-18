import { initializeProtected, consumeMaintenance, protectedEvent } from './orgo/platform/protected-runtime';
import { spawn } from 'node:child_process';
import { resolve,dirname } from 'node:path';
async function launch(){
 await initializeProtected('migrate');await consumeMaintenance('migrate');
 const cli=resolve(dirname(require.resolve('prisma/package.json')),'build/index.js');
 const schema=resolve(__dirname,'../prisma/schema.prisma');
 const env={...process.env};delete env.ORGO_PROTECTED_CONFIG;delete env.ORGO_ADMISSION_PROFILE;
 const child=spawn(process.execPath,[cli,'migrate','deploy','--schema',schema],{env,stdio:['ignore','inherit','inherit'],windowsHide:true,shell:false});
 const code=await new Promise<number>((done,reject)=>{child.once('error',reject);child.once('exit',(c)=>done(c??1));});
 if(code!==0)throw Error('migration failed');
 protectedEvent('orgo.protected.maintenance_complete','migrate');
}
launch().catch(()=>{protectedEvent('orgo.protected.denied','maintenance');process.exitCode=1;});
