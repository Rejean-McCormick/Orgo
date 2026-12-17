import { createHash } from 'node:crypto';
/** Opt-in only to the existing local qualification profile.
 * No shared sessions, no trusted client headers, no weakening of default policy.
 */
export function classroomAuthLimit(env:Record<string,string|undefined>=process.env):number {
  if(env.ORGO_EDUCATION_RUNTIME!=='local-qualification')return 10;
  const raw=env.ORGO_EDU_CLASSROOM_AUTH_LIMIT;
  if(!raw||!/^\d{2}$/.test(raw))return 10;
  const count=Number(raw);
  return count>=10&&count<=60?count:10;
}
export function classroomAccountBucket(ip:string,organization:string,email:string):string {
  return 'login-account:'+createHash('sha256').update(JSON.stringify([ip,organization,email.toLowerCase()])).digest('hex');
}
