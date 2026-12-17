// Dedicated confined child for two isolated Prisma format copies, no generation.
const {spawn}=require('node:child_process'); const path=require('node:path');
const args=process.argv.slice(2);
const valid=args.length===4 && path.isAbsolute(args[0]) && /[\\/]prisma[\\/]build[\\/]index\.js$/.test(args[0]) && args[1]==='format' && args[2]==='--schema' && path.isAbsolute(args[3]) && ['owner.prisma','generated.prisma'].includes(path.basename(args[3])) && path.basename(path.dirname(args[3]))==='prisma-pair';
if(process.env.NODE_OPTIONS || !valid){console.error('LOT12_FORMAT_INVALID');process.exitCode=92;}
else {
  const p=spawn(process.execPath,args,{shell:false,windowsHide:true,stdio:['ignore','inherit','inherit']});
  p.once('error',()=>{console.error('LOT12_FORMAT_ERROR');});
  p.once('close',(code,signal)=>{const result=Number.isInteger(code)&&!signal?code:1;console.log('OPS10C2_DRIVER_EXIT '+result);process.exitCode=result;});
}
