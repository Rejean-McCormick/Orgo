const path=require('node:path');
(async()=>{
 try{const a=require(path.join(process.argv[2],'orgo/platform/protected-runtime.js'));await a.initializeProtected(process.argv[3]);console.log('OPS4B_IDENTITY_OK');}
 catch{console.log('OPS4B_IDENTITY_DENIED');process.exitCode=1;}
})();
