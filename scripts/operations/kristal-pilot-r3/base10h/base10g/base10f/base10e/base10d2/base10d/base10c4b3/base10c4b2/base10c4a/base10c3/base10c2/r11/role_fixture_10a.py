"""10A: real owner Prisma role separation on disposable PostgreSQL, not deployment."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, uuid, zipfile
from pathlib import Path
from lot09 import LocalPG, runtime_pins, prisma_preflight, child_env, parse_evidence, failure_summary
from native_helpers import read, sha, safe
from pg_fixture import utc, PG
from codec import require
HERE=Path(__file__).resolve().parent
ROLES=('fixture_api','fixture_worker','fixture_migrate','fixture_backup','fixture_restore_owner')
DBS=('fixture_source','fixture_restore')
EXPECTED={'api':{'prisma_identity','owner_identity_tenant_boundary','owner_idempotent_concurrency','owner_rollback','owner_outbox_requests'},'worker':{'prisma_identity','owner_skip_locked','owner_mock_delivery'},'hold':{'prisma_identity','revoked_prisma_session'}}

def pins(root):
    expected=read(HERE/'pins_10a.json');require(len(expected)==517,'pin inventory count')
    mismatches=[]
    for rel,h in expected.items():
        p=root/rel
        if not safe(p) or sha(p)!=h:mismatches.append(rel)
    if mismatches:raise ValueError('source drift: '+', '.join(mismatches))
    runtime_pins(root/'Orgo/Orgo')
    migration_root=root/'Orgo/Orgo/apps/api/prisma/migrations'
    actual={p.relative_to(root/'Orgo/Orgo').as_posix() for p in migration_root.rglob('migration.sql')}
    require(actual=={k for k in read(HERE/'orgo-pins.json') if k.endswith('/migration.sql')},'migration inventory changed')
    return {'verified':len(expected),'runtime_inventory':len(read(HERE/'runtime-pins.json')),'migrations':len(actual)}

def pack_pins():
    expected=read(HERE/'pack_pins.json')
    for rel,h in expected.items():require(safe(HERE/rel) and sha(HERE/rel)==h,'pack drift: '+rel)
    return len(expected)

def check(r,label,fn):
    print(label,flush=True)
    try:
        evidence=fn();r['checks'][label]={'verdict':'PASS','evidence':evidence};return evidence
    except Exception as e:
        r['checks'][label]={'verdict':'FAIL','error':type(e).__name__};raise

def harness_tests():
    env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','TMPDIR','HOME','USERPROFILE','LOCALAPPDATA','APPDATA','SYSTEMDRIVE','HOMEDRIVE','HOMEPATH','LANG','LC_ALL')}
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',NO_PROXY='*')
    py=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_harness','test_roles'],cwd=HERE,env=env,capture_output=True,encoding='utf-8',errors='replace',timeout=90)
    log=py.stdout+'\n'+py.stderr
    count=re.search(r'Ran (\d+) tests? in ',log);require(py.returncode==0 and count and int(count.group(1))==29 and not re.search(r'\bskipped=',log),'Python harness failed or incomplete')
    node=shutil.which('node');require(node,'node absent')
    js=subprocess.run([node,'--test','test_prisma_check.mjs'],cwd=HERE,env=env,capture_output=True,encoding='utf-8',errors='replace',timeout=90)
    require(js.returncode==0 and re.search(r'^# tests 20$',js.stdout,re.M) and re.search(r'^# pass 20$',js.stdout,re.M) and re.search(r'^# fail 0$',js.stdout,re.M),'Node harness failed or incomplete')
    return {'python':29,'node':20}

def stage(root,dest):
    refs=read(HERE/'pins_10a.json'); paths=[]
    for rel in read(HERE/'orgo-pins.json'):
        if rel.endswith('/migration.sql') or rel=='scripts/operations/backup.sh':
            p=root/'Orgo/Orgo'/rel;q=dest/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
            require(sha(q)==refs['Orgo/Orgo/'+rel],'staged source drift');paths.append(q)
    require(len(paths)==3,'staged inventory mismatch');return paths

class RolePG(LocalPG):
    def __init__(self,image,root):
        super().__init__(image,root);self.passwords={x:uuid.uuid4().hex+uuid.uuid4().hex for x in ROLES}
    def role_cmd(self,role,db,tool,*args,data=None,ok=True):
        require(role in ROLES and db in DBS and tool in ('psql','pg_dump','pg_restore','bash'),'invalid fixture role invocation')
        # Host auth (SCRAM), no inherited or production connection settings. Secrets remain inside fixture.
        env=['env','PGPASSWORD='+self.passwords[role],'PGHOST=127.0.0.1','PGPORT=5432','PGUSER='+role,'PGDATABASE='+db]
        x=self.exec(*env,tool,*args,data=data,ok=False,timeout=180)
        if ok and x.returncode:
            states=sorted(set(re.findall(r'\b(?:42501|28000|28P01|55000|0A000|42P01|23503|23505|XX000)\b',x.stderr.decode('utf-8','replace'))));raise RuntimeError('fixture '+tool+' failed: '+role+' '+str(states))
        return x
    def role_sql(self,role,sql,db='fixture_source',ok=True):
        return self.role_cmd(role,db,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose',data=sql.encode(),ok=ok)
    def val(self,role,sql,db='fixture_source'):
        return self.role_sql(role,sql,db).stdout.decode().strip()
    def deny(self,role,sql,db='fixture_source',states=('42501',)):
        x=self.role_sql(role,sql,db,ok=False);s=x.stderr.decode('utf-8','replace');require(x.returncode!=0 and any(re.search(r'\b'+v+r'\b',s) for v in states),'expected SQL refusal absent: '+role);return {'sqlstate':next(v for v in states if re.search(r'\b'+v+r'\b',s))}
    def deny_connect(self,role,db='fixture_source'):
        # psql startup errors do not reliably include SQLSTATE, match specific server reason, never accept generic connection failure.
        x=self.role_sql(role,'SELECT 1',db,ok=False);s=x.stderr.decode('utf-8','replace').lower();require(x.returncode!=0 and ('not permitted to log in' in s or 'permission denied for database' in s),'expected connection refusal absent: '+role);return True
    def provision(self):
        require(self.sql('fixture_source','SHOW max_prepared_transactions').strip()=='0','2PC enabled')
        sql=["REVOKE CONNECT,TEMPORARY ON DATABASE fixture_source,postgres,template1 FROM PUBLIC;"]
        for role,pw in self.passwords.items():sql.append(f"CREATE ROLE {role} LOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;")
        sql+=['ALTER DATABASE fixture_source OWNER TO fixture_migrate;','GRANT CONNECT ON DATABASE fixture_source TO fixture_api,fixture_worker,fixture_backup;','REVOKE CREATE ON SCHEMA public FROM PUBLIC;']
        # No output containing credential-bearing SQL allowed on failure.
        x=self.exec('psql','-X','-q','-v','ON_ERROR_STOP=1','-U','fixture','-d','fixture_source',data='\n'.join(sql).encode(),ok=False);require(x.returncode==0,'role provisioning failed')
        for role in ROLES[:-1]:require(self.val(role,'SELECT current_user')==role,'role identity mismatch')
        self.deny_connect('fixture_restore_owner');return {'roles':len(ROLES),'2pc':0}
    def migrate(self,st):
        paths=sorted((st/'apps/api/prisma/migrations').glob('*/migration.sql'));require(len(paths)==2,'migration count')
        for p in paths:self.role_cmd('fixture_migrate','fixture_source','psql','-X','-q','-1','-v','ON_ERROR_STOP=1',data=p.read_bytes())
        require(self.sql('fixture_source',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND pg_get_userbyid(c.relowner)='fixture_migrate'").strip()=='78','table ownership mismatch')
        # PG.setup's exact seed is reused, with an empty migration directory because SQL was already applied under migrator.
        require(PG.setup(self,st/'seed-only-no-migrations')==[],'unexpected seed migrations')
        self.sql('fixture_source',"GRANT USAGE ON SCHEMA public,insights TO fixture_api,fixture_worker,fixture_backup; GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public,insights TO fixture_api,fixture_worker; GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public,insights TO fixture_api,fixture_worker; GRANT SELECT ON ALL TABLES IN SCHEMA public,insights TO fixture_backup; GRANT SELECT ON ALL SEQUENCES IN SCHEMA public,insights TO fixture_backup; ALTER ROLE fixture_migrate NOLOGIN;")
        self.deny_connect('fixture_migrate');return {'migrations':2,'migration_owned_tables':78,'seed':'09A fixture'}
    def acl(self):
        result={}
        for role in ('fixture_api','fixture_worker'):
            for name,sql in {'ddl':'CREATE TABLE public.fixture_forbidden(id int)','alter':'ALTER TABLE public.organizations ADD COLUMN fixture_forbidden int','truncate':'TRUNCATE public.organizations','role_switch':'SET ROLE fixture_migrate','role_control':'ALTER ROLE fixture_worker NOLOGIN'}.items():result[role+'_'+name]=self.deny(role,sql)
        for name,sql in {'update':'UPDATE public.organizations SET display_name=display_name WHERE false','insert':'INSERT INTO public.organizations SELECT * FROM public.organizations WHERE false','delete':'DELETE FROM public.organizations WHERE false','ddl':'CREATE TABLE public.fixture_forbidden(id int)','role_switch':'SET ROLE fixture_api'}.items():result['backup_'+name]=self.deny('fixture_backup',sql)
        seq=self.sql('fixture_source',"SELECT quote_ident(schemaname)||'.'||quote_ident(sequencename) FROM pg_sequences WHERE schemaname IN ('public','insights') ORDER BY 1").splitlines();require(len(seq)==3,'sequence inventory')
        for name in seq:
            require(re.fullmatch(r'[a-z_][a-z_0-9]*\.[a-z_][a-z_0-9]*',name),'unexpected sequence name')
            for role in ('fixture_api','fixture_worker'):require(re.fullmatch(r'-?\d+',self.val(role,f"SELECT nextval('{name}')")),'writer sequence usage')
            require(bool(self.val('fixture_backup',f'SELECT last_value,is_called FROM {name}')),'backup sequence read')
            result['backup_nextval_'+name]=self.deny('fixture_backup',f"SELECT nextval('{name}')")
            result['api_setval_'+name]=self.deny('fixture_api',f"SELECT setval('{name}',1)")
        return result
    def service_args(self,root,phase,*args):
        role='fixture_worker' if phase=='worker' else 'fixture_api';env=child_env(self,'fixture_source',root)
        env['DATABASE_URL']=f'postgresql://{role}:{self.passwords[role]}@127.0.0.1:{self.port}/fixture_source?connection_limit=4&connect_timeout=5'
        node=shutil.which('node');require(node,'node absent');return [node,'--import','tsx',str(HERE/'role_probe.mjs'),str(root),phase,self.marker,*map(str,args)],env
    def service(self,root,phase):
        args,env=self.service_args(root,phase);x=subprocess.run(args,cwd=root/'apps/api',env=env,capture_output=True,encoding='utf-8',errors='replace',timeout=240)
        return self.parse_phase(x.returncode,x.stdout,phase)
    def parse_phase(self,code,out,phase):
        if code:
            errors=[]
            for l in out.splitlines():
                if l.startswith('OPS10A_ERROR '):
                    try:errors.append(json.loads(l.removeprefix('OPS10A_ERROR ')))
                    except ValueError:pass
            raise RuntimeError('owner probe '+phase+' failed: '+json.dumps(errors)[:1000])
        return parse_evidence(out,EXPECTED[phase])
    def fence_api(self,root,w):
        ready=w/'api-ready';release=w/'api-release';log=w/'api-hold.log';args,env=self.service_args(root,'hold',ready,release)
        with log.open('w',encoding='utf-8') as f:
            p=subprocess.Popen(args,cwd=root/'apps/api',env=env,stdout=f,stderr=subprocess.STDOUT)
            try:
                deadline=time.monotonic()+60
                while not ready.exists() and p.poll() is None and time.monotonic()<deadline:time.sleep(.15)
                require(ready.exists() and p.poll() is None,'Prisma holder not ready')
                self.sql('fixture_source','ALTER ROLE fixture_api NOLOGIN;');self.deny_connect('fixture_api')
                # A preexisting Prisma connection remains present after NOLOGIN.
                q="SELECT count(*) FROM pg_stat_activity WHERE datname='fixture_source' AND usename='fixture_api'"
                count=int(self.sql('fixture_source',q));require(count>0,'existing API session absent')
                self.sql('fixture_source',"SELECT pg_terminate_backend(pid,5000) FROM pg_stat_activity WHERE datname='fixture_source' AND usename='fixture_api'")
                require(self.sql('fixture_source',q).strip()=='0','API session remained');release.write_text('go');p.wait(timeout=45)
            finally:
                if p.poll() is None:p.kill();p.wait(timeout=15)
        result=self.parse_phase(p.returncode,log.read_text(encoding='utf-8',errors='replace'),'hold');return {'prior_sessions':count,'facts':result,'new_login_refused':True}
    def fence_worker(self):
        self.sql('fixture_source','ALTER ROLE fixture_worker NOLOGIN;');self.deny_connect('fixture_worker');self.deny_connect('fixture_api');self.no_other_clients('fixture_source');return True
    def snapshot(self,db):
        inv=self.inventory(db);schema=self.exec('pg_dump','-U','fixture','-d',db,'--schema-only','--no-owner','--no-acl').stdout.decode();schema='\n'.join(l for l in schema.splitlines() if not l.startswith(('\\restrict ','\\unrestrict ')))
        inv['schema_sha256']=hashlib.sha256(schema.encode()).hexdigest();return inv
    def backup(self,st):
        script=(st/'scripts/operations/backup.sh').read_bytes().replace(b'\r\n',b'\n')
        # URI contains no password; libpq reads PGPASSWORD from role_cmd's fixture environment.
        x=self.role_cmd('fixture_backup','fixture_source','bash','-s','--','/tmp/10a.dump',data=b'export DATABASE_URL=postgresql://fixture_backup@127.0.0.1:5432/fixture_source\n'+script)
        b=self.exec('cat','/tmp/10a.dump').stdout;require(b.startswith(b'PGDMP'),'invalid dump');return {'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
    def restore(self):
        self.exec('createdb','-U','fixture','-O','fixture_restore_owner','fixture_restore');self.sql('fixture_restore','REVOKE CONNECT,TEMPORARY ON DATABASE fixture_restore FROM PUBLIC; REVOKE CREATE ON SCHEMA public FROM PUBLIC;')
        require(self.val('fixture_restore_owner','SELECT current_user','fixture_restore')=='fixture_restore_owner','restore role mismatch')
        require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p','S')").strip()=='0','target not empty')
        self.deny_connect('fixture_backup','fixture_restore')
        require(self.sql('fixture_restore',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_api','fixture_worker','fixture_backup','fixture_migrate') AND has_database_privilege(rolname,'fixture_restore','CONNECT')").strip()=='0','target admission grants present')
        self.role_cmd('fixture_restore_owner','fixture_restore','pg_restore','--no-owner','--no-acl','--single-transaction','--exit-on-error','--dbname=fixture_restore','/tmp/10a.dump')
        require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND pg_get_userbyid(c.relowner)='fixture_restore_owner'").strip()=='78','restore table owner mismatch')
        require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND (has_table_privilege('fixture_api',c.oid,'SELECT') OR has_table_privilege('fixture_worker',c.oid,'SELECT') OR has_table_privilege('fixture_backup',c.oid,'SELECT'))").strip()=='0','source ACL copied')
        self.sql('fixture_restore','ALTER ROLE fixture_restore_owner NOLOGIN;');self.deny_connect('fixture_restore_owner','fixture_restore');return {'tables_owned_by_restore':78,'source_acl_reused':False,'target_login_disabled':True}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));ap.add_argument('--out',type=Path,default=Path.home()/'Downloads');ap.add_argument('--preflight',action='store_true');a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10a-role-fixture/1','status':'BLOCKED_OR_INCOMPLETE','started_at':utc(),'checks':{},'limits':['fixture only; broad DML grants not least privilege; admin control not qualified','no HTTP startup, actual worker loop or complete writer inventory; no real external calls','loopback Docker port, no host mounts; host Node not OS egress sandbox','NOLOGIN then terminate is emergency revocation, not graceful drain','migration SQL only, no Prisma migration history','restore --no-acl candidate, no real activation or Kristal roundtrip in this lot']};start=time.monotonic();verified=False
    try:
        check(r,'pack_pins',pack_pins);check(r,'harness_tests',harness_tests);check(r,'owner_pins_before',lambda:pins(a.workspace));verified=True
        root=a.workspace/'Orgo/Orgo'
        with tempfile.TemporaryDirectory(prefix='ops10a-') as td:
            w=Path(td);st=w/'staged';check(r,'stage_migrations_backup',lambda:len(stage(a.workspace,st)))
            check(r,'prisma_514_preflight',lambda:prisma_preflight(root))
            if a.preflight:r['status']='PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                with RolePG('postgres:16',w) as pg:
                    r['postgres']=pg.versions;r['docker']={'image_id':pg.image_id,'bind':'127.0.0.1:ephemeral','tmpfs':True,'host_mounts':0};check(r,'provision_roles',pg.provision);check(r,'migrations_seed',lambda:pg.migrate(st));check(r,'acl_and_sequences',pg.acl);pg.mark('fixture_source')
                    check(r,'api_owner_services',lambda:pg.service(root,'api'));check(r,'api_fence',lambda:pg.fence_api(root,w));check(r,'worker_owner_services_after_api_fence',lambda:pg.service(root,'worker'));check(r,'worker_fence',pg.fence_worker);pg.unmark('fixture_source')
                    before=check(r,'source_snapshot',lambda:pg.snapshot('fixture_source'));check(r,'read_only_backup',lambda:pg.backup(st));check(r,'isolated_restore',pg.restore)
                    after=pg.snapshot('fixture_restore');check(r,'restore_equality',lambda:require(before==after,'restored logical inventory differs'));check(r,'source_unchanged',lambda:require(pg.snapshot('fixture_source')==before,'source changed'))
                check(r,'container_removed',lambda:require(pg.cid is None,'container cleanup incomplete'));r['status']='ROLE_SEPARATION_PRISMA_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except Exception as e:
        r['status']='BLOCKED_OR_INCOMPLETE';# don't export raw subprocess output/URLs; permit safe authored failure details
        detail=str(e)[:1600] if isinstance(e,(ValueError,RuntimeError)) and str(e).startswith(('source drift:', 'owner probe ', 'fixture ', 'pack drift:', 'Prisma schema mismatch:')) else (str(e) if isinstance(e,ValueError) and re.fullmatch(r'[A-Za-z0-9_ .:-]{1,180}',str(e)) else type(e).__name__)
        r['error']={'kind':type(e).__name__,'detail':detail}
    finally:
        if verified:
            try:check(r,'owner_pins_after',lambda:pins(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=a.out/('Kristal_Operations_Lot10A_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return 0 if r['status'] in ('ROLE_SEPARATION_PRISMA_FIXTURE_PASS_PRODUCTION_BLOCKED','PREFLIGHT_PASS_NATIVE_NOT_RUN') else 1
if __name__=='__main__':raise SystemExit(main())
