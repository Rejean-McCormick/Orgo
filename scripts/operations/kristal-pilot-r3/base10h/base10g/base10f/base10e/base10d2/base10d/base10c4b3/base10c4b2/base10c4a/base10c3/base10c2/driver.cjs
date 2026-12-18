// The confined parent is released before spawning the actual CLI/tsx loader.
// Only the caller's fixed, pinned argument shapes are supported.
const {spawn}=require('node:child_process'); const path=require('node:path');
const args=process.argv.slice(2);
const cli=args.length===5 && path.isAbsolute(args[0]) && /[\\/]prisma[\\/]build[\\/]index\.js$/.test(args[0]) && args[1]==='migrate' && args[2]==='deploy' && args[3]==='--schema' && path.isAbsolute(args[4]) && args[4].endsWith('schema.prisma');
const tsx=args.length>=3 && args[0]==='--import' && args[1].startsWith('file:') && path.isAbsolute(args[2]) && (args[2].endsWith('role_probe.mjs') || args[2].endsWith('seed.ts'));
if(process.env.NODE_OPTIONS || !(cli||tsx)) {console.error('OPS10C2_DRIVER_INVALID');process.exitCode=92;}
else { const p=spawn(process.execPath,args,{shell:false,windowsHide:true,stdio:['ignore','inherit','inherit']});p.once('error',()=>{console.error('OPS10C2_DRIVER_ERROR');});p.once('close',(code,signal)=>{const result=Number.isInteger(code)&&!signal?code:1;console.log('OPS10C2_DRIVER_EXIT '+result);process.exitCode=result;}); }
