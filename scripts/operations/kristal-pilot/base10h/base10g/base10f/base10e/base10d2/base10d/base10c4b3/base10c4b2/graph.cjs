const path=require('node:path');
try{
 const dist=process.argv[2];
 require(path.join(dist,'bootstrap.js'));require(path.join(dist,'orgo/runtime.module.js'));
 require(path.join(dist,'orgo/platform/protected-runtime.js'));
 console.log('OPS4B_GRAPH_OK');
}catch(e){console.error('OPS4B_GRAPH_FAILURE '+(typeof e?.code==='string'&&/^ERR_[A-Z_]+$/.test(e.code)?e.code:'other'));process.exitCode=1;}
