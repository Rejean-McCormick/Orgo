"""10C-3 isolated PostgreSQL fencing fixture. No installation, no configured DB URLs."""
from __future__ import annotations
import ast, argparse, shutil, concurrent.futures as cf, hashlib, importlib.util, json, re, sys, tempfile, time, uuid, zipfile, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('base10c2',HERE/'base10c2/qualify.py')
b=importlib.util.module_from_spec(spec);sys.modules[spec.name]=b;spec.loader.exec_module(b)
q=b.q
from codec import require
from pg_fixture import utc
ROLES=('fixture_api','fixture_worker')
for node in ast.walk(ast.parse(Path(__file__).read_text(encoding='utf8'))):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
        i={'require':1,'ValueError':0}.get(node.func.id)
        if i is not None and len(node.args)>i and isinstance(node.args[i],ast.Constant) and isinstance(node.args[i].value,str):q.SAFE_MESSAGES.add(node.args[i].value)

def pack():
    pins=json.loads((HERE/'pack_pins.json').read_text())
    actual={p.relative_to(HERE).as_posix() for p in HERE.rglob('*') if p.is_file() and p.name!='pack_pins.json' and '__pycache__' not in p.parts and p.parts[-1]!='.DS_Store'}
    # Nested baseline manifest is explicitly included, only exclude the root manifest.
    actual.add('base10c2/pack_pins.json')
    require(actual==set(pins),'pack inventory mismatch')
    require(all(b.safe(HERE/k) and b.sha(HERE/k)==v for k,v in pins.items()),'pack drift')
    return len(pins)

def literal(s):
    if not isinstance(s,str) or len(s)>160 or not re.fullmatch(r'[a-zA-Z0-9_ -]+',s):raise ValueError('invalid test literal')
    return "'"+s+"'"

def call(instance,generation,role,request,action):
    # Harness only: typed values, no arbitrary SQL accepted from users.
    if type(generation) is not int or not -(2**31)<=generation<2**31:raise ValueError('invalid generation')
    return f"SELECT fence_guard.step('{uuid.UUID(str(instance))}'::uuid,{generation},{literal(role)},'{uuid.UUID(str(request))}'::uuid,{literal(action)});"

FENCE_REASONS = (
    'fence scope denied','fence authority denied','fence topology invalid',
    'fence authority expired','fence closure not effective','fence closure not committed',
    'fence closure lost','fence stats visibility missing','fence foreign session',
    'fence session bound exceeded','fence backend type unavailable or unexpected',
    'fence termination incomplete','fence sessions remain',
)
def fence_error_facts(stderr):
    text=stderr.decode('utf8','replace')
    states=sorted(set(re.findall(r'(?m)^(?:psql:[^\r\n]*?:\s+)?(?:ERROR|FATAL):\s+([0-9A-Z]{5}):',text)))
    matches=[reason for reason in FENCE_REASONS if re.search(r'(?m)^(?:psql:[^\r\n]*?:\s+)?ERROR:\s+[0-9A-Z]{5}:\s+'+re.escape(reason)+r'\s*$',text)]
    return {'sqlstates':states,'fence_reason':matches[0] if len(matches)==1 else 'unclassified'}

def checks_harness():
    x=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_fence'],cwd=HERE,env=q.clean_env(),capture_output=True,encoding='utf8',errors='replace',timeout=90)
    m=re.search(r'Ran (\d+) tests? in ',x.stderr+x.stdout)
    require(x.returncode==0 and m and int(m.group(1))==18,'harness failure');return 18

class Fixture:
    def __init__(self,pg):
        self.pg=pg;self.instance=uuid.uuid4();self.requests={r:uuid.uuid4() for r in ROLES};self.pool=None;self.jobs={}
    def admin(self,sql,db='fixture_source'):return self.pg.sql(db,sql).strip()
    def role(self,r,sql,db='fixture_source'):return self.pg.val(r,sql,db)
    def statement(self,r,action,**kw):return call(kw.get('instance',self.instance),kw.get('generation',1),kw.get('subject',r),kw.get('request',self.requests[r]),action)
    def step(self,r,action,**kw):
        result=self.pg.role_sql('fixture_control',self.statement(r,action,**kw),ok=False)
        if result.returncode:
            raise q.ProbeFailure('fence_step_failed',role=r,action=action,**fence_error_facts(result.stderr))
        return result.stdout.decode('utf8').strip()
    def denied(self,r,sql,states=('42501',),db='fixture_source'):return self.pg.deny(r,sql,db,states)
    def phase(self,r):return self.admin(f"SELECT phase FROM fence_guard.approvals WHERE subject='{r}'")
    def state(self,r):return self.admin(f"SELECT rolcanlogin::text||','||has_database_privilege(oid,'fixture_source','CONNECT')::text FROM pg_roles WHERE rolname='{r}'")
    def count(self,r):return int(self.admin(f"SELECT count(*) FROM pg_stat_activity WHERE usename='{r}'"))
    def setup(self):
        self.pg.provision();self.pg.scram_verifiers()
        self.admin("CREATE TABLE public.fence_probe(id int PRIMARY KEY, value int NOT NULL); INSERT INTO public.fence_probe VALUES(1,10),(2,20),(3,30); GRANT USAGE ON SCHEMA public TO fixture_api,fixture_worker,fixture_backup; GRANT SELECT,UPDATE ON public.fence_probe TO fixture_api,fixture_worker; GRANT SELECT ON public.fence_probe TO fixture_backup;")
        self.admin((HERE/'fence.sql').read_text())
        for r in ROLES:
            self.admin(f"INSERT INTO fence_guard.approvals(subject,instance_id,generation,cluster_id,database_oid,role_oid,request_id,expires_at) SELECT '{r}','{self.instance}',1,system_identifier,(SELECT oid FROM pg_database WHERE datname=current_database()),(SELECT oid FROM pg_roles WHERE rolname='{r}'),'{self.requests[r]}',clock_timestamp()+interval '10 minutes' FROM pg_control_system();")
        # Foreign database is an unrelated synthetic sentinel, not an activated restored Orgo target.
        self.pg.exec('createdb','-U','fixture','fixture_restore')
        self.admin('REVOKE ALL ON DATABASE fixture_restore FROM PUBLIC; GRANT CONNECT ON DATABASE fixture_restore TO fixture_target_api;','fixture_restore')
        self.pg.open('fixture_api','fixture_worker','fixture_control','fixture_backup','fixture_target_api')
        for r in ROLES:require(self.state(r)=='true,true','positive role not open');require(self.role(r,'SELECT current_user')==r,'positive role identity missing')
        require(self.role('fixture_control','SELECT current_user')=='fixture_control','control identity missing')
        require(self.role('fixture_target_api','SELECT current_database()','fixture_restore')=='fixture_restore','foreign identity missing')
        return {'synthetic_rows':3,'managed_roles':2,'generation':1,'foreign_database':True}
    def permissions(self):
        require(self.admin("SELECT NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls) AND NOT pg_has_role(oid,'fixture_fence_owner','MEMBER') AND NOT pg_has_role(oid,'pg_signal_backend','MEMBER') AND NOT pg_has_role(oid,'pg_read_all_stats','MEMBER') FROM pg_roles WHERE rolname='fixture_control'")=='t','control privilege leak')
        require(self.admin("SELECT NOT rolcanlogin AND NOT rolsuper AND rolcreaterole AND NOT rolcreatedb FROM pg_roles WHERE rolname='fixture_fence_owner'")=='t','executor attributes mismatch')
        require(self.admin("SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member WHERE r.rolname='fixture_fence_owner'")=='4','executor memberships mismatch')
        require(self.admin("SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member JOIN pg_roles t ON t.oid=m.roleid WHERE r.rolname='fixture_fence_owner' AND t.rolname IN ('fixture_api','fixture_worker') AND admin_option AND NOT inherit_option AND NOT set_option")=='2','executor admin scope mismatch')
        require(self.admin("SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member JOIN pg_roles t ON t.oid=m.roleid WHERE r.rolname='fixture_fence_owner' AND t.rolname IN ('pg_signal_backend','pg_read_all_stats') AND NOT admin_option AND inherit_option AND NOT set_option")=='2','executor predefined membership mismatch')
        require(self.admin("SELECT pg_has_role('fixture_fence_owner','pg_read_all_stats','USAGE') AND NOT pg_has_role('fixture_control','pg_read_all_stats','USAGE')")=='t','stats privilege boundary mismatch')
        require(self.admin("SELECT NOT has_table_privilege('fixture_fence_owner','public.fence_probe','SELECT,UPDATE,INSERT,DELETE')")=='t','executor data privilege leak')
        require(self.admin("SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.roleid WHERE r.rolname='fixture_fence_owner'")=='0','executor reachable by membership')
        require(self.admin("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='fence_guard' AND p.prosecdef AND pg_get_userbyid(p.proowner)='fixture_fence_owner'")=='1','function ownership mismatch')
        require(self.admin("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE n.nspname='fence_guard' AND a.grantee=0")=='0','PUBLIC execute leak')
        facts={}
        for key,sql in {'alter':'ALTER ROLE fixture_api NOLOGIN','reopen':'ALTER ROLE fixture_api LOGIN','create':'CREATE ROLE forbidden_10c3','set_role':'SET ROLE fixture_fence_owner','read':'SELECT * FROM fence_guard.approvals','publish':"UPDATE fence_guard.approvals SET generation=2",'audit':"DELETE FROM fence_guard.audit",'schema':'CREATE FUNCTION fence_guard.forbidden() RETURNS int LANGUAGE sql AS $$SELECT 1$$','data':'UPDATE public.fence_probe SET value=0'}.items():facts[key]=self.denied('fixture_control',sql)
        for r in ('fixture_api','fixture_worker','fixture_backup'):facts[r]=self.denied(r,self.statement('fixture_api','close'))
        self.denied('fixture_target_api',self.statement('fixture_api','close'),('3F000','42501','42883'),'fixture_restore')
        self.pg.deny_connect('fixture_api','fixture_restore')
        return {'refusals':facts,'foreign_database_refused':True}
    def authority_refusals(self):
        facts={}
        for key,kw in [('foreign_instance',{'instance':uuid.uuid4()}),('old_generation',{'generation':0}),('foreign_role',{'subject':'fixture_backup'}),('admin_role',{'subject':'fixture'}),('unknown_request',{'request':uuid.uuid4()})]:facts[key]=self.denied('fixture_control',self.statement('fixture_api','close',**kw))
        facts['injected_subject']=self.denied('fixture_control',f"SELECT fence_guard.step('{self.instance}',1,$name$fixture_api; ALTER ROLE fixture_worker LOGIN;$name$,'{self.requests['fixture_api']}','close');")
        facts['open_action']=self.denied('fixture_control',self.statement('fixture_api','open'))
        facts['finish_before_close']=self.denied('fixture_control',self.statement('fixture_api','finish'),('55000',))
        self.admin("UPDATE fence_guard.approvals SET expires_at=clock_timestamp()-interval '1 second' WHERE subject='fixture_api'")
        facts['expired']=self.denied('fixture_control',self.statement('fixture_api','close'))
        self.admin("UPDATE fence_guard.approvals SET expires_at=clock_timestamp()+interval '10 minutes' WHERE subject='fixture_api'")
        self.admin('GRANT fixture_api TO fixture_backup WITH INHERIT FALSE, SET FALSE;')
        try:facts['unexpected_membership']=self.denied('fixture_control',self.statement('fixture_api','close'),('55000',))
        finally:self.admin('REVOKE fixture_api FROM fixture_backup;')
        require(all(self.phase(r)=='OPEN' and self.state(r)=='true,true' for r in ROLES),'negative altered role')
        require(self.admin('SELECT count(*) FROM fence_guard.audit')=='0','negative created audit')
        return facts
    def held(self):
        self.pool=cf.ThreadPoolExecutor(max_workers=3)
        for i,r in enumerate(ROLES,1):self.jobs[r]=self.pool.submit(self.pg.role_sql,r,f'BEGIN; UPDATE public.fence_probe SET value=999 WHERE id={i}; SELECT pg_sleep(120); COMMIT;',ok=False)
        self.jobs['fixture_target_api']=self.pool.submit(self.pg.role_sql,'fixture_target_api','SELECT pg_sleep(120);','fixture_restore',ok=False)
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            if self.admin("SELECT count(*) FROM pg_stat_activity WHERE usename IN ('fixture_api','fixture_worker','fixture_target_api') AND wait_event='PgSleep'")=='3':return {'held_sessions':3,'uncommitted_writes':2}
            require(not any(j.done() for j in self.jobs.values()),'held process exited early');time.sleep(.15)
        raise ValueError('held sessions not observed')
    def stats_visibility(self):
        predicate=" WHERE usename IN ('fixture_api','fixture_worker')"
        expr="SELECT count(*)::text||','||count(*) FILTER (WHERE backend_type='client backend')::text||','||count(*) FILTER (WHERE backend_type IS NULL)::text FROM pg_stat_activity"+predicate
        require(self.admin(expr)=='2,2,0','admin session visibility mismatch')
        require(self.role('fixture_control',expr)=='2,0,2','control session visibility mismatch')
        require(self.admin('SET ROLE fixture_fence_owner; '+expr+'; RESET ROLE;')=='2,2,0','executor session visibility mismatch')
        return {'admin_visible_types':2,'controller_masked_types':2,'executor_visible_types':2}
    def missing_stats_refused(self):
        self.admin("REVOKE pg_read_all_stats FROM fixture_fence_owner")
        try:
            result=self.pg.role_sql('fixture_control',self.statement('fixture_api','finish'),ok=False)
            facts=fence_error_facts(result.stderr)
            require(result.returncode!=0 and facts['sqlstates']==['55000'] and facts['fence_reason']=='fence stats visibility missing','missing stats refusal not causal')
            require(self.phase('fixture_api')=='CLOSING' and self.count('fixture_api')==1,'missing stats changed state')
            return facts
        finally:
            self.admin("GRANT pg_read_all_stats TO fixture_fence_owner WITH INHERIT TRUE, SET FALSE, ADMIN FALSE")
    def rollback_test(self):
        s=self.statement('fixture_api','close');f=self.statement('fixture_api','finish')
        self.denied('fixture_control','BEGIN;'+s+f+'COMMIT;',('55000',))
        require(self.phase('fixture_api')=='OPEN' and self.state('fixture_api')=='true,true' and self.count('fixture_api')==1,'uncommitted fence changed state')
        self.role('fixture_control','BEGIN;'+s+'ROLLBACK;')
        require(self.phase('fixture_api')=='OPEN' and self.state('fixture_api')=='true,true' and self.count('fixture_api')==1,'rollback changed state')
        return {'same_transaction_finish_refused':True,'rollback_preserved_session':True}
    def close_role(self,r):
        require(self.step(r,'close')=='CLOSING','closing not returned');require(self.phase(r)=='CLOSING' and self.state(r)=='false,false','durable closure absent');self.pg.deny_connect(r)
        require(self.count(r)==1,'expected pre-existing session absent')
        return {'phase':'CLOSING','new_connections_refused':True,'old_session_remains':True}
    def finish_role(self,r):
        # Each call is a fresh psql process/transaction; no supervisor transaction survives interruption.
        require(self.step(r,'finish')=='FENCED','fenced not returned');require(self.phase(r)=='FENCED' and self.state(r)=='false,false' and self.count(r)==0,'fence proof absent');self.pg.deny_connect(r)
        try:res=self.jobs[r].result(timeout=15)
        except RuntimeError: # inherited role_sql raises filtered error on backend termination; require native result below instead
            raise ValueError('held termination result not captured')
        require(res.returncode!=0 and b'terminating connection due to administrator command' in res.stderr.lower(),'held termination not causal')
        return {'phase':'FENCED','remaining_sessions':0,'held_session_terminated':True}
    def cleanup(self):
        if self.pool:
            # Exact fixture roles only, cleanup of this disposable cluster; not counted as scoped fencing proof.
            try:self.admin("SELECT pg_terminate_backend(pid,5000) FROM pg_stat_activity WHERE usename IN ('fixture_api','fixture_worker','fixture_target_api') AND pid<>pg_backend_pid()")
            finally:self.pool.shutdown(wait=True)
            require(all(j.done() for j in self.jobs.values()),'fixture client cleanup incomplete')
        return True
    def audit(self):
        require(self.admin("SELECT count(*) FROM fence_guard.audit WHERE actor='fixture_control'")=='4','audit count mismatch')
        require(self.admin("SELECT count(*) FROM fence_guard.audit a JOIN fence_guard.approvals p USING(request_id,subject) WHERE a.phase IN ('CLOSING','FENCED')")=='4','audit linkage mismatch')
        require(self.admin("SELECT count(*) FROM fence_guard.approvals WHERE phase='FENCED'")=='2','final state mismatch')
        require(self.admin('SELECT count(*) FROM pg_prepared_xacts')=='0','prepared transactions remain')
        return {'events':4,'subjects':2,'prepared_transactions':0,'no_reactivation':True}

def run_native(r,work):
    with b.ProvisionPG(work) as pg:
        r['postgres']=pg.versions
        q.check(r,'scram_configuration',pg.auth_configuration)
        f=Fixture(pg)
        try:
            q.check(r,'setup',f.setup);q.check(r,'effective_privileges',f.permissions);q.check(r,'authority_refusals',f.authority_refusals)
            q.check(r,'held_sessions',f.held)
            q.check(r,'stats_visibility',f.stats_visibility)
            # Real PID obtained only from admin view, requester cannot supply a PID to step().
            pid=f.admin("SELECT pid FROM pg_stat_activity WHERE usename='fixture_target_api'")
            q.check(r,'raw_signal_refused',lambda:f.denied('fixture_control',f'SELECT pg_terminate_backend({int(pid)},5000)'))
            q.check(r,'rollback_and_uncommitted_finish',f.rollback_test)
            q.check(r,'api_close_committed',lambda:f.close_role('fixture_api'))
            q.check(r,'interruption_state',lambda:require(f.phase('fixture_api')=='CLOSING' and f.count('fixture_api')==1,'interrupted state not observed'))
            q.check(r,'missing_stats_refused',f.missing_stats_refused)
            q.check(r,'api_finish',lambda:f.finish_role('fixture_api'))
            q.check(r,'api_rollback_and_worker_live',lambda:require(f.admin('SELECT value FROM public.fence_probe WHERE id=1')=='10' and f.count('fixture_worker')==1 and f.count('fixture_target_api')==1 and f.role('fixture_worker','UPDATE public.fence_probe SET value=31 WHERE id=3 RETURNING value')=='31','selective fencing failed'))
            q.check(r,'worker_close_committed',lambda:f.close_role('fixture_worker'))
            # Expiry does not undo a committed closure or prevent completing emergency termination.
            f.admin("UPDATE fence_guard.approvals SET expires_at=clock_timestamp()-interval '1 second' WHERE subject='fixture_worker'")
            q.check(r,'worker_finish_after_expiry',lambda:f.finish_role('fixture_worker'))
            q.check(r,'worker_rollback_and_commit_preserved',lambda:require(f.admin('SELECT string_agg(value::text,\',\' ORDER BY id) FROM public.fence_probe')=='10,20,31','data outcome differs'))
            q.check(r,'idempotent_retry',lambda:require(all(f.step(x,'close')=='FENCED' and f.step(x,'finish')=='FENCED' for x in ROLES),'retry failed'))
            q.check(r,'stale_retry_refused',lambda:f.denied('fixture_control',f.statement('fixture_api','finish',request=uuid.uuid4())))
            q.check(r,'foreign_session_preserved',lambda:require(f.count('fixture_target_api')==1 and f.role('fixture_target_api','SELECT 1','fixture_restore')=='1','foreign role affected'))
            q.check(r,'audit_and_final_state',f.audit)
        finally:q.check(r,'fixture_client_cleanup',f.cleanup)
    q.check(r,'container_removed',lambda:require(pg.cid is None,'container cleanup incomplete'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10c3/1','revision':'R2','status':'BLOCKED_OR_INCOMPLETE','started_at':utc(),'checks':{},'full_gates':{f'R10C-{i:02d}':'NOT_RUN' for i in range(1,13)},'limits':['synthetic SQL fixture, no real API/Worker/Prisma services in this lot','administrator is trusted publisher; real witness, signed authority, anti-rollback and physical isolation not implemented','NOLOGIN is cluster-wide; dedicated identities required; no absolute race-free fencing or drain claim','SECURITY DEFINER owner trusted; underlying CREATEROLE, pg_signal_backend and pg_read_all_stats are broader capabilities','audit transactional and local; requester can withhold commit; no autonomous enforcement or durable external journal','10C2 R2B PASS supplied as console transcript only; detailed native ZIP not available']};start=time.monotonic();verified=False
    try:
        q.check(r,'pack_integrity',pack);q.check(r,'base10c2_integrity',b.pack);q.check(r,'owner_pins_before',lambda:b.owners(a.workspace));verified=True
        q.check(r,'base_harness',b.harness);q.check(r,'harness_tests',checks_harness)
        if a.preflight:r['status']='SCOPED_FENCING_PREFLIGHT_PASS_NATIVE_NOT_RUN'
        else:
            q.check(r,'docker_cli',lambda:require(shutil.which('docker'),'Docker CLI absent'))
            with tempfile.TemporaryDirectory(prefix='koa-10c3-') as tmp:run_native(r,Path(tmp))
            r['status']='SCOPED_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except Exception as e:r['status']='BLOCKED_OR_INCOMPLETE';r['error']=q.error_facts(e)
    finally:
        if verified:
            try:q.check(r,'owner_pins_after',lambda:b.owners(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        if any(x['verdict']=='FAIL' for x in r['checks'].values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=a.out/('Kristal_Operations_Lot10C3_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return 0 if r['status']!='BLOCKED_OR_INCOMPLETE' else 1

if __name__=='__main__':raise SystemExit(main())
