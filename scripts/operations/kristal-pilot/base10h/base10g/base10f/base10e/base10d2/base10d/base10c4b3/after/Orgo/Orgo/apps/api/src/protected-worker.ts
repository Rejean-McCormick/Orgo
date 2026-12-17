import { initializeProtected, protectedEvent } from './orgo/platform/protected-runtime';
async function launch() {
 await initializeProtected('worker');
 protectedEvent('orgo.protected.launch','worker');
 await import('./worker');
}
launch().catch(()=>{protectedEvent('orgo.protected.denied','launch');process.exitCode=1;});
