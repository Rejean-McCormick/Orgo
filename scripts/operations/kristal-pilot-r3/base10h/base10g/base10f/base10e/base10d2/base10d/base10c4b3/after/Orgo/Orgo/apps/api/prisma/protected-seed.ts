import { initializeProtected, consumeMaintenance, protectedEvent } from '../src/orgo/platform/protected-runtime';
async function launch(){
 await initializeProtected('seed'); await consumeMaintenance('seed');
 const {seed}=await import('./seed-core'); await seed();
 protectedEvent('orgo.protected.maintenance_complete','seed');
}
launch().catch(()=>{protectedEvent('orgo.protected.denied','maintenance');process.exitCode=1;});
