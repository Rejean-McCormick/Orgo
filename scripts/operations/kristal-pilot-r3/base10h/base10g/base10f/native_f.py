"""Native runtime drain tests, separate graceful/emergency projects, no owner deployment."""
from __future__ import annotations
import concurrent.futures as cf,json,re,time,uuid
import conservation as cons
import reconcile as rec
import native_bridge as bridge
from pg_fixture import ATTACHMENTS
from pathlib import Path
# All callbacks supplied by qualify (shared pinned fixture modules).
TASK='00000000-0000-4000-8000-000100000002'
ORG='00000000-0000-4000-8000-000100000001'
ROLES=('fixture_api','fixture_worker')

def events(log):
    out=[]
    for line in log.read_text().splitlines():
        try:d=json.loads(line)
        except ValueError:continue
        if not isinstance(d,dict) or d.get('event') not in ('orgo.drain.closed','orgo.drain.uncertain','orgo.drain.local_drained','orgo.drain.local_incomplete'):continue
        if d.get('purpose') in ('api','worker') and type(d.get('active')) is int and d['active']>=0:out.append({k:d[k] for k in ('event','purpose','active')})
    return out

def checkpoint(facts):
    # Fail closed. Local receipt, committed SQL fence and unresolved-work inventory
    # must ALL be present. This authorizes ONLY the isolated fixture dump.
    fields=('api_receipt','worker_receipt','processes_exited','no_uncertainty','fence_audit','no_sessions','no_prepared','no_processing','no_running_integration','history_unchanged')
    return set(facts)==set(fields) and all(facts[k] is True for k in fields)

class Held:
    def __init__(self,pg,x,q,require):
        self.pg=pg;self.x=x;self.q=q;self.require=require;self.tag='ops10d_'+uuid.uuid4().hex
        self.pool=cf.ThreadPoolExecutor(max_workers=2);self.lock_job=None;self.http_job=None
        self.nid=str(uuid.uuid4());self.mid=str(uuid.uuid4());self.n2=str(uuid.uuid4());self.m2=str(uuid.uuid4())
    def sql(self,s):return self.pg.sql('fixture_source',s).strip()
    def insert(self,n,m):
        self.sql(f"INSERT INTO notifications(id,organization_id,channel,payload,status,queued_at,updated_at) VALUES ('{n}','{ORG}','in_app','{{}}','queued',now(),now()); INSERT INTO outbox_messages(id,organization_id,type,aggregate_id,payload,status,correlation_id) VALUES ('{m}','{ORG}','notification','{n}','{{}}','PENDING','fixture-10d');")
    def start(self):
        self.old=self.sql(f"SELECT title FROM tasks WHERE id='{TASK}'")
        code,body=self.q.http(self.x.port,'GET','/api/v3/tasks/'+TASK,token=self.x.tokens[0]);self.require(code==200,'task read failed')
        self.rev=body['data']['revision']
        # Create notification first but do not publish its outbox until locks held.
        self.sql(f"INSERT INTO notifications(id,organization_id,channel,payload,status,queued_at,updated_at) VALUES ('{self.nid}','{ORG}','in_app','{{}}','queued',now(),now());")
        sql=f"SET application_name='{self.tag}'; BEGIN; SELECT id FROM public.tasks WHERE id='{TASK}' FOR UPDATE; SELECT id FROM public.notifications WHERE id='{self.nid}' FOR UPDATE; SELECT pg_sleep(90); ROLLBACK;"
        self.lock_job=self.pool.submit(self.pg.exec,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','fixture','-d','fixture_source',data=sql.encode(),ok=False,timeout=110)
        self.q.wait_for(lambda:self.sql(f"SELECT count(*) FROM pg_stat_activity WHERE application_name='{self.tag}' AND usename='fixture' AND wait_event='PgSleep'")=='1',15)
        self.sql(f"INSERT INTO outbox_messages(id,organization_id,type,aggregate_id,payload,status,correlation_id) VALUES ('{self.mid}','{ORG}','notification','{self.nid}','{{}}','PENDING','fixture-10d-held');")
        self.http_job=self.pool.submit(self.q.http,self.x.port,'PATCH','/api/v3/tasks/'+TASK,{'title':'Fixture 10D drained mutation','revision':self.rev},token=self.x.tokens[0],key='fixture-10d-held-patch')
        self.q.wait_for(self.both_blocked,8)
        self.require(not self.http_job.done(),'held HTTP completed prematurely')
        self.require(self.sql(f"SELECT status::text||','||attempts::text FROM outbox_messages WHERE id='{self.mid}'")=='PROCESSING,1','worker claim not persisted')
        self.insert(self.n2,self.m2)
        self.require(self.both_blocked(),'held work not concurrent')
        return {'api_blocked_by_exact_fixture_lock':True,'worker_blocked_by_exact_fixture_lock':True,'claimed_outbox':1,'queued_successor':1}
    def both_blocked(self):
        return self.sql(f"SELECT count(DISTINCT w.usename) FROM pg_stat_activity w WHERE w.usename IN ('fixture_api','fixture_worker') AND EXISTS (SELECT 1 FROM pg_stat_activity h WHERE h.application_name='{self.tag}' AND h.usename='fixture' AND h.pid=ANY(pg_blocking_pids(w.pid)))")=='2'
    def release(self):
        # Only the unique admin holder in this disposable container. Cancellation of
        # its read-only sleep rolls back row locks without changing business data.
        if self.lock_job and not self.lock_job.done():
            self.sql(f"SELECT pg_cancel_backend(pid) FROM pg_stat_activity WHERE application_name='{self.tag}' AND usename='fixture' AND datname=current_database()")
            result=self.lock_job.result(timeout=15)
            self.require(result.returncode!=0 and b'canceling statement due to user request' in result.stderr.lower(),'lock release not causal')
        self.require(self.sql(f"SELECT count(*) FROM pg_stat_activity WHERE application_name='{self.tag}'")=='0','fixture lock remains')
        return True
    def cleanup(self):
        try:
            if self.lock_job and not self.lock_job.done():
                self.sql(f"SELECT pg_terminate_backend(pid,5000) FROM pg_stat_activity WHERE application_name='{self.tag}' AND usename='fixture' AND datname=current_database()")
        finally:self.pool.shutdown(wait=True)
        return True
    def http_outcome(self,graceful):
        try:code,body=self.http_job.result(timeout=20)
        except Exception as e:
            if graceful:raise
            return {'http_response':False,'category':type(e).__name__}
        if graceful:
            self.require(code==200 and body['data']['revision']==self.rev+1,'held HTTP did not complete')
        else:self.require(not 200<=code<300,'emergency HTTP mutation reported success')
        return {'http_response':True,'status':code}
    def data(self,graceful):
        title=self.sql(f"SELECT title FROM tasks WHERE id='{TASK}'")
        first=self.sql(f"SELECT status::text||','||attempts::text||','||(lock_token IS NULL)::text FROM outbox_messages WHERE id='{self.mid}'")
        second=self.sql(f"SELECT status::text||','||attempts::text FROM outbox_messages WHERE id='{self.m2}'")
        ns=self.sql(f"SELECT status FROM notifications WHERE id='{self.nid}'")
        if graceful:self.require(title=='Fixture 10D drained mutation' and first=='SUCCEEDED,1,true' and ns=='sent','graceful admitted work differs')
        else:self.require(title==self.old and first=='PROCESSING,1,false' and ns=='queued','emergency rollback or unresolved claim differs')
        self.require(second=='PENDING,0','new outbox work was claimed')
        return {'admitted_http_committed':graceful,'first_outbox':first.split(',')[0],'first_attempts':1,'next_outbox':'PENDING','next_attempts':0,'notification':ns}

def fence_pair(pg,f,q,require):
    facts={}
    for role in ROLES:
        old=f.count(role)
        require(f.step(role,'close')=='CLOSING' and f.phase(role)=='CLOSING' and f.state(role)=='false,false','committed close missing')
        pg.deny_connect(role)
        require(f.step(role,'finish')=='FENCED' and f.phase(role)=='FENCED' and f.state(role)=='false,false' and f.count(role)==0,'scoped fence incomplete')
        pg.deny_connect(role);facts[role]={'sessions_before':old,'sessions_after':0,'connect_refused':True}
    facts['audit']=f.audit()
    return facts

def run_scenario(r,st,w,flags,paths,r2,graceful):
    a,b,c,q=r2.a,r2.b,r2.c,r2.q;require=r2.require
    ck=lambda k,fn:q.check(r,k,fn)
    w.mkdir()
    external=w/'external-source';external.mkdir()
    if graceful:
        for key,data in ATTACHMENTS.items():cons.put(external/key,data)
    with a.ComposePG(w,r) as pg:
        r['postgres']=pg.versions
        ck('auth_configuration',pg.auth_configuration);ck('provision_closed',pg.provision);ck('scram_verifiers',pg.scram_verifiers)
        pg.mark('fixture_source');pg.sql('fixture_source','REVOKE EXECUTE ON FUNCTION pg_catalog.pg_control_system() FROM PUBLIC; GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO fixture_migrate,fixture_seed,fixture_api,fixture_worker;')
        x=r2.Batch(pg,st,w,flags,paths)
        try:
            ck('authority',x.start_authority)
            ck('maintenance_writers_closed',lambda:r2.maintenance_scope(pg))
            pg.open('fixture_migrate');ck('protected_migrate',lambda:x.maintenance_success('migrate',uuid.uuid4().hex))
            hist=ck('migration_history',lambda:pg.history_expected(st));ck('catalog',lambda:pg.catalog('fixture_source','fixture_migrate'))
            ck('acl',lambda:pg.policy('fixture_source',b.WRITERS,'fixture_backup'));ck('future_objects_closed',pg.new_objects_closed)
            ck('migrate_fenced',lambda:pg.fence('fixture_migrate'))
            pg.open('fixture_seed');ck('seed_fixture',lambda:pg.seed_fixture(st));password=q.seed_http(pg)
            ck('protected_seed',lambda:x.maintenance_success('seed',uuid.uuid4().hex))
            ck('seed_fenced',lambda:pg.fence('fixture_seed'))
            if graceful:
                ck('identity_challenge_constraint',lambda:rec.challenge_catalog(pg))
                ck('reconciliation_identity_fixture',lambda:rec.seed(pg,q))
            x.phase='active';x.write_registry();f=c.Fixture(pg);f.instance=uuid.UUID(hex=x.instance)
            ck('scoped_fencer',lambda:a.install_fence(pg,f));pg.open('fixture_backup','fixture_control','fixture_api','fixture_worker')
            ck('control_boundary',lambda:a.boundary(pg,f));ck('credential_separation',pg.credential_separation)
            ck('actual_api',x.start_api);ck('real_http_and_tenant_isolation',lambda:x.owner_http(password));ck('actual_worker_and_outbox',x.start_worker)
            h=Held(pg,x,q,require)
            try:
                ck('held_real_work',h.start)
                start=time.monotonic()
                x.mode('draining' if graceful else 'closed')
                wanted='orgo.drain.closed' if graceful else 'orgo.drain.uncertain'
                def observed():
                    return all(any(e['event']==wanted and e['active']>=1 for e in events(log)) for log in (x.aplog,x.wlog))
                ck('both_cutoffs_with_inflight',lambda:q.wait_for(observed,8))
                elapsed=round(time.monotonic()-start,3)
                def no_receipts():
                    require(all(not any(e['event']=='orgo.drain.local_drained' for e in events(log)) for log in (x.aplog,x.wlog)),'premature local receipt')
                    return True
                ck('no_premature_receipt',no_receipts)
                if graceful:
                    def admission_closed():
                        status={path:q.http(x.port,'GET',path)[0] for path in ('/health/live','/health/ready')}
                        status['login']=q.http(x.port,'POST','/api/v3/auth/login',raw=b'{')[0]
                        require(status=={'/health/live':200,'/health/ready':503,'login':503},'new admission not closed')
                        require(h.both_blocked(),'work finished before cutoff proof')
                        return status
                    ck('new_http_refused_while_draining',admission_closed)
                    ck('release_read_only_lock',h.release)
                    ck('admitted_http_completed',lambda:h.http_outcome(True))
                    def drain_receipts():
                        q.wait_for(lambda:x.ap.poll() is not None and x.wp.poll() is not None,40)
                        for purpose,p,log in [('api',x.ap,x.aplog),('worker',x.wp,x.wlog)]:
                            x.stop(p);log.finish();ev=events(log)
                            require(p.returncode==0 and sum(e['event']=='orgo.drain.local_drained' and e['purpose']==purpose and e['active']==0 for e in ev)==1 and not any(e['event']=='orgo.drain.uncertain' for e in ev),'local drain receipt absent')
                        q.wait_for(lambda:x.writers()==0,15)
                        return {'api':events(x.aplog),'worker':events(x.wlog),'observed_cutoff_seconds':elapsed,'writer_sessions':0}
                    ck('both_local_drained',drain_receipts)
                    ck('admitted_work_terminal_successor_pending',lambda:h.data(True))
                    ck('raw_role_boundary_before_fence',lambda:require(pg.val('fixture_api','SELECT current_user')=='fixture_api','expected raw SQL boundary absent'))
                    ck('independent_committed_fence',lambda:fence_pair(pg,f,q,require))
                else:
                    # Critical: fence before releasing the lock. A local failure is not drain.
                    ck('emergency_committed_fence',lambda:fence_pair(pg,f,q,require))
                    ck('release_lock_after_fence',h.release)
                    ck('interrupted_http_not_success',lambda:h.http_outcome(False))
                    ck('unresolved_claim_not_rewritten',lambda:h.data(False))
                    def incomplete():
                        for p,log in ((x.ap,x.aplog),(x.wp,x.wlog)):
                            x.stop(p);log.finish()
                            require(not any(e['event']=='orgo.drain.local_drained' for e in events(log)),'false drain receipt')
                        return {'api':events(x.aplog),'worker':events(x.wlog),'observed_cutoff_seconds':elapsed}
                    ck('no_clean_receipt_emergency',incomplete)
                ck('restart_api_during_drain',lambda:x.negative('api',mode='draining',expected='logical'))
                ck('restart_worker_during_drain',lambda:x.negative('worker',mode='draining',expected='logical'))
                ck('control_fenced',lambda:pg.fence('fixture_control'))
                ck('other_sessions_absent',lambda:pg.no_other_clients('fixture_source'))
                def eligibility():
                    api=events(x.aplog);worker=events(x.wlog)
                    has=lambda es:any(e['event']=='orgo.drain.local_drained' and e['active']==0 for e in es)
                    facts={'api_receipt':has(api),'worker_receipt':has(worker),'processes_exited':x.ap.poll()==0 and x.wp.poll()==0,'no_uncertainty':not any(e['event']=='orgo.drain.uncertain' for e in api+worker),'fence_audit':all(f.phase(role)=='FENCED' and f.state(role)=='false,false' for role in ROLES),'no_sessions':x.writers()==0,'no_prepared':h.sql('SELECT count(*) FROM pg_prepared_xacts')=='0','no_processing':h.sql("SELECT count(*) FROM outbox_messages WHERE status='PROCESSING'")=='0','no_running_integration':h.sql("SELECT count(*) FROM integration_operations WHERE status='RUNNING'")=='0','history_unchanged':pg.history()==hist}
                    eligible=bridge.checkpoint(facts);require(eligible is graceful,'capture eligibility differs')
                    return {'fixture_capture_eligible':eligible,**facts}
                gate=ck('capture_gate',eligibility)
                if graceful:
                    require(gate['fixture_capture_eligible'],'capture denied')
                    before=ck('source_snapshot',lambda:a.business_snapshot(pg,'fixture_source'))
                    archive=ck('read_only_native_dump',lambda:a.scoped_backup(pg))
                    native=ck('kristal_roundtrip',lambda:bridge.capture(pg,x,w,external,before,archive))
                    plan=ck('restore_schema_plan',lambda:a.inspect_restore_archive(pg,archive))
                    ck('restore_target_closed',lambda:a.restore_scoped_target(pg,plan,r))
                    ck('restore_equal',lambda:require(a.business_snapshot(pg,'fixture_restore')==before,'restore differs'))
                    ck('source_unchanged',lambda:require(a.business_snapshot(pg,'fixture_source')==before,'source changed'))
                    ck('external_reconstruction',lambda:bridge.external_verified(w,external,before))
                    ck('target_identity_and_effect_reconciliation',lambda:rec.reconcile(pg,a,before,q))
                    ck('frozen_authority_retained',lambda:bridge.frozen_after(x,native))
                else:
                    ck('capture_refused_no_archive',lambda:require(not gate['fixture_capture_eligible'] and pg.exec('test','!','-e','/tmp/10a.dump',ok=False).returncode==0,'emergency archive exists'))
                    ck('no_emergency_kristal_or_reconciliation',lambda:require(not (w/'kristal').exists() and not (w/'external-target').exists(),'emergency recovery artifacts exist'))
                ck('backup_fenced',lambda:pg.fence('fixture_backup'))
            finally:ck('held_clients_cleanup',h.cleanup)
        finally:
            # Closed vocabulary diagnostics: no raw SQL, logs, URLs, or tokens.
            r['runtime_observations']={}
            for name,pname,lname in (('api','ap','aplog'),('worker','wp','wlog')):
                if hasattr(x,pname) and hasattr(x,lname):
                    proc=getattr(x,pname);log=getattr(x,lname)
                    r['runtime_observations'][name]={'exit_code_before_cleanup':proc.poll(),'drain_events':events(log),'child':q.log_facts(log)}
            ck('protected_children_cleanup',x.close)
    return {'graceful':graceful,'checks':len(r['checks'])}
