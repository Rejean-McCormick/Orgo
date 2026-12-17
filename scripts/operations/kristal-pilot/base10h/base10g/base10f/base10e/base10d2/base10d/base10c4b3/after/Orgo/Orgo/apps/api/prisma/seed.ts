import { requested } from '../src/orgo/platform/protected-protocol';
async function legacySeed(){
 if(requested()) { console.error('OPS10C4B_SEED_DIRECT_DENIED'); process.exitCode=1;return; }
 const {seed}=await import('./seed-core'); await seed();
}
legacySeed().catch(error=>{console.error(error.message);process.exitCode=1;});
