// Keep the inherited Job Object preload out of the tsx loader process.
const {spawn}=require('node:child_process');const path=require('node:path');
const [mode,uri,source,cwd]=process.argv.slice(2);
if(process.argv.length!==6||process.env.NODE_OPTIONS||!['test','seed'].includes(mode)||!uri.startsWith('file:')||!path.isAbsolute(source)||!path.isAbsolute(cwd)||!((mode==='test'&&/[\\/]test[\\/](unit|integration)[\\/][a-zA-Z0-9_.-]+\.test\.ts$/.test(source))||(mode==='seed'&&/[\\/]prisma[\\/]seed\.ts$/.test(source)))){process.exitCode=92;}
else{
 const args=[...process.execArgv.filter(x=>x==='--experimental-require-module'),...(mode==='test'?['--test-reporter=tap']:[]),'--import',uri,source];
 const child=spawn(process.execPath,args,{cwd,shell:false,windowsHide:true,stdio:['ignore','inherit','inherit']});
 child.once('error',()=>{console.error('OPS4B3_DRIVER_ERROR');});
 child.once('close',(code,signal)=>{const n=Number.isInteger(code)&&!signal?code:1;console.log('OPS4B3_DRIVER_EXIT '+n);process.exitCode=n;});
}
