// Cooperative bounded drain for the protected PostgreSQL fixture only.
// No production enable, no external effects, no assertion about arbitrary SQL.
import { AsyncLocalStorage } from 'node:async_hooks';
import { performance } from 'node:perf_hooks';
import { setTimeout as sleep } from 'node:timers/promises';
export type DrainState='OPEN'|'DRAINING'|'UNCERTAIN';
type Ticket={done:boolean};
type Notice=(event:string,details:Record<string,unknown>)=>void;
export class DrainClosing extends Error {constructor(){super('Admission closed for drain');this.name='DrainClosing';}}
export class DrainTracker {
  private storage=new AsyncLocalStorage<Ticket>();
  private tickets=new Set<Ticket>();
  private _enabled=false;
  private _state:DrainState='OPEN';
  private purpose:'api'|'worker'|undefined;
  private deadline=Infinity;
  private receipted=false;
  private notify:Notice;private now:()=>number;private budget:number;
  constructor(notify:Notice=()=>{},now=()=>performance.now(),budget=25000){this.notify=notify;this.now=now;this.budget=budget;}
  get enabled(){return this._enabled;}
  get state(){return this._state;}
  get active(){return this.tickets.size;}
  arm(purpose:'api'|'worker'){if(this._enabled)throw new Error('drain already armed');this.purpose=purpose;this._enabled=true;}
  isOpen(){return this._state==='OPEN';}
  hasPermit(){const t=this.storage.getStore();return !!t&&!t.done&&this.tickets.has(t);}
  enter():Ticket{
    if(!this._enabled||!this.isOpen())throw new DrainClosing();
    const t={done:false};this.tickets.add(t);return t;
  }
  scope<T>(ticket:Ticket,fn:()=>T):T{
    if(ticket.done||!this.tickets.has(ticket))throw new DrainClosing();
    return this.storage.run(ticket,fn);
  }
  leave(ticket:Ticket,uncertain=false){
    if(ticket.done||!this.tickets.delete(ticket))return;
    ticket.done=true;
    if(uncertain)this.fail();
  }
  begin(){
    if(this._state!=='OPEN')return;
    this._state='DRAINING';this.deadline=this.now()+this.budget;
    this.notify('orgo.drain.closed',{purpose:this.purpose,active:this.active});
  }
  fail(){
    if(this._state==='UNCERTAIN')return;
    this._state='UNCERTAIN';this.notify('orgo.drain.uncertain',{purpose:this.purpose,active:this.active});
  }
  outcome():boolean|undefined{
    if(this.state==='DRAINING'&&this.now()>=this.deadline)this.fail();
    if(this.state==='UNCERTAIN')return false;
    if(this.state==='DRAINING'&&this.active===0)return true;
    return undefined;
  }
  receipt(ok:boolean){
    if(this.receipted)throw new Error('duplicate drain receipt');
    this.receipted=true;
    const clean=ok&&this.outcome()===true;
    if(!clean)this.fail();
    this.notify(clean?'orgo.drain.local_drained':'orgo.drain.local_incomplete',{purpose:this.purpose,active:this.active});
    return clean;
  }
}
export const drain=new DrainTracker((event,details)=>console.log(JSON.stringify({event,...details})));
export async function monitorDrain(observe:()=>Promise<unknown>,tracker=drain):Promise<boolean>{
  for(;;){
    try{await observe();}catch{tracker.fail();}
    const outcome=tracker.outcome();if(outcome!==undefined)return outcome;
    await sleep(250);
  }
}
export async function runUnit<T>(authorize:()=>Promise<void>,work:()=>Promise<T>,tracker=drain):Promise<T>{
  await authorize();
  if(!tracker.enabled)return work();
  const t=tracker.enter();
  try{return await tracker.scope(t,work);}
  catch(e){tracker.leave(t,true);throw e;}
  finally{tracker.leave(t);}
}
