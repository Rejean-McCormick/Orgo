import { initializeProtected, protectedEvent } from './orgo/platform/protected-runtime';
async function launch() {
 await initializeProtected('api');
 protectedEvent('orgo.protected.launch','api');
 await import('./main');
}
launch().catch(()=>{protectedEvent('orgo.protected.denied','launch');process.exitCode=1;});
