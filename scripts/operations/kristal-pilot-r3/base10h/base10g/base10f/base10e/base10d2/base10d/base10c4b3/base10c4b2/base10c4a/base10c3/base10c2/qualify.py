"""10C2: isolated PostgreSQL provisioning/Prisma ACL qualification. Never installs."""
from __future__ import annotations
import argparse,ast,hashlib,json,os,re,shutil,subprocess,sys,time,uuid,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'r11'))
import importlib.util
_spec=importlib.util.spec_from_file_location("r11_qualify",HERE/"r11/qualify.py")
q=importlib.util.module_from_spec(_spec);sys.modules[_spec.name]=q;_spec.loader.exec_module(q)
from role_fixture_10a import RolePG
from pg_fixture import PG,utc
from lot09 import parse_evidence
from native_helpers import read,sha,safe
from codec import require
# Retain only literal diagnostic messages authored in this pinned module.
for call in ast.walk(ast.parse(Path(__file__).read_text(encoding='utf8'))):
    if isinstance(call,ast.Call) and isinstance(call.func,ast.Name):
        if call.func.id=='require' and len(call.args)==2 and isinstance(call.args[1],ast.Constant) and isinstance(call.args[1].value,str):q.SAFE_MESSAGES.add(call.args[1].value)
        if call.func.id=='ValueError' and len(call.args)==1 and isinstance(call.args[0],ast.Constant) and isinstance(call.args[0].value,str):q.SAFE_MESSAGES.add(call.args[0].value)
PINS=read(HERE/'pins.json');CAT=read(HERE/'catalog.json')
ROLES=('fixture_api','fixture_worker','fixture_migrate','fixture_seed','fixture_backup','fixture_restore_owner','fixture_target_owner','fixture_target_api','fixture_target_worker','fixture_control')
WRITERS=('fixture_api','fixture_worker','fixture_seed')
DBS=('fixture_source','fixture_restore')
CHECKS={'api':{'prisma_identity','owner_identity_tenant_boundary','owner_idempotent_concurrency','owner_rollback','owner_outbox_requests'},'worker':{'prisma_identity','owner_skip_locked','owner_mock_delivery'}}
HISTORY='public._prisma_migrations'

def ident(s):
    require(isinstance(s,str) and re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)?',s),'invalid identifier')
    return '.'.join('"'+p+'"' for p in s.split('.'))

def owners(root):
    require(len(PINS)==532,'owner inventory count');bad=[p for p,h in PINS.items() if not safe(root/p) or sha(root/p)!=h]
    if bad:raise q.ProbeFailure('owner_pins_divergent',paths=bad)
    api=root/'Orgo/Orgo/apps/api';actual={p.relative_to(root).as_posix() for p in (api/'src').rglob('*') if p.is_file()}
    require(actual=={p for p in PINS if p.startswith('Orgo/Orgo/apps/api/src/')},'owner runtime inventory changed')
    actual={p.relative_to(root).as_posix() for p in (api/'prisma/migrations').rglob('*') if p.is_file()}
    require(actual=={p for p in PINS if p.startswith('Orgo/Orgo/apps/api/prisma/migrations/')},'owner migration inventory changed')
    return len(PINS)

def pack():
    d=read(HERE/'pack_pins.json');require(all(safe(HERE/k) and sha(HERE/k)==v for k,v in d.items()),'pack drift');return len(d)

def catalog_from_sql(paths):
    s='\n'.join(p.read_text(encoding='utf-8-sig') for p in paths)
    t=['.'.join(x) for x in re.findall(r'CREATE TABLE "(\w+)"\."(\w+)"',s)]
    e=['.'.join(x) for x in re.findall(r'CREATE TYPE "(\w+)"\."(\w+)"',s)]
    seq=[]
    for schema,table,body in re.findall(r'CREATE TABLE "(\w+)"\."(\w+)"\s*\((.*?)\n\);',s,re.S):
        for col in re.findall(r'^\s*"(\w+)"\s+(?:BIGSERIAL|SERIAL|SMALLSERIAL)\b',body,re.M):seq.append(f'{schema}.{table}_{col}_seq')
    f=['public.'+x.split('.')[-1] for x in re.findall(r'^CREATE FUNCTION ([\w.]+)\(\)',s,re.M)]
    return {k:sorted(v) for k,v in [('tables',t),('types',e),('sequences',seq),('functions',f)]}

def stage(root,dest):
    for rel,h in PINS.items():
        if not rel.startswith('Orgo/Orgo/'):continue
        p=rel.removeprefix('Orgo/Orgo/')
        if p.startswith(('apps/api/src/','apps/api/prisma/')) or p in ('apps/api/package.json','apps/api/tsconfig.json','package.json','scripts/operations/backup.sh'):
            target=dest/p;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/rel,target);require(sha(target)==h,'stage mismatch')
    paths=sorted((dest/'apps/api/prisma/migrations').glob('*/migration.sql'));require(len(paths)==2 and catalog_from_sql(paths)==CAT,'migration catalog differs')
    shutil.copyfile(HERE/'resolve.mjs',dest/'apps/api/resolve.mjs')
    return {'migrations':2,**{k:len(v) for k,v in CAT.items()}}

def run_owned(n,args,env,timeout=180,driver=False):
    p,log=n.spawn(args,env);primary=None
    try:p.wait(timeout)
    except Exception as e:primary=e
    errors=[]
    try:n.stop(p)
    except Exception as e:errors.append(q.error_facts(e))
    try:log.finish()
    except Exception as e:errors.append(q.error_facts(e))
    if primary or errors:raise q.ProbeFailure('owned_process_failed',primary=q.error_facts(primary) if primary else None,cleanup=errors,child=q.log_facts(log))
    text=log.read_text()
    if driver and re.findall(r'^OPS10C2_DRIVER_EXIT (\d+)\s*$',text,re.M)!=[str(p.returncode)]:raise q.ProbeFailure('driver_proof_missing',exit_code=p.returncode,child=q.log_facts(log))
    return p.returncode,text

def must(n,args,env,timeout=180,driver=False):
    code,text=run_owned(n,args,env,timeout,driver)
    if code:raise q.ProbeFailure('native_cli_failed',exit_code=code,child=q.log_facts(text.encode()))
    return text

def defaults(owner):
    return f'ALTER DEFAULT PRIVILEGES FOR ROLE {ident(owner)} REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC; ALTER DEFAULT PRIVILEGES FOR ROLE {ident(owner)} REVOKE USAGE ON TYPES FROM PUBLIC;'

def grants(writers,backup=None):
    require(all(r in ROLES for r in writers) and (backup is None or backup in ROLES),'invalid grant role')
    r=','.join(map(ident,writers));alls=r+(','+ident(backup) if backup else '')
    sql=['REVOKE ALL ON SCHEMA public,insights FROM PUBLIC;',f'GRANT USAGE ON SCHEMA public,insights TO {alls};']
    tables=','.join(map(ident,CAT['tables']));seq=','.join(map(ident,CAT['sequences']));types=','.join(map(ident,CAT['types']));func=','.join(ident(x)+'()' for x in CAT['functions'])
    sql += [f'REVOKE ALL ON TABLE {tables},{HISTORY} FROM PUBLIC;',f'REVOKE ALL ON SEQUENCE {seq} FROM PUBLIC;',f'REVOKE ALL ON TYPE {types} FROM PUBLIC;',f'REVOKE ALL ON FUNCTION {func} FROM PUBLIC;',f'GRANT SELECT,INSERT,UPDATE,DELETE ON TABLE {tables} TO {r};',f'GRANT USAGE,SELECT ON SEQUENCE {seq} TO {r};',f'GRANT USAGE ON TYPE {types} TO {alls};',f'GRANT EXECUTE ON FUNCTION {func} TO {r};']
    if backup:sql += [f'GRANT SELECT ON TABLE {tables},{HISTORY} TO {ident(backup)};',f'GRANT SELECT ON SEQUENCE {seq} TO {ident(backup)};']
    return '\n'.join(sql)

AUTH_ROLES=('fixture_api','fixture_worker','fixture_backup','fixture_control')
AUTH_INIT='POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=scram-sha-256'

def hardened_run_args(args):
    # Only the inherited, isolated LocalPG Docker run is changed; inherited files stay pinned.
    require(args[:2]==('run','-d') and args.count('POSTGRES_HOST_AUTH_METHOD=scram-sha-256')==1,'unexpected fixture launch')
    require(not any(str(a).startswith('POSTGRES_INITDB_ARGS=') for a in args),'duplicate initdb arguments')
    i=args.index('POSTGRES_HOST_AUTH_METHOD=scram-sha-256')+1
    return (*args[:i],'--env',AUTH_INIT,*args[i:],'-c','password_encryption=scram-sha-256','-c','lc_messages=C')

def auth_category(result):
    # psql may omit SQLSTATE during connection startup. Only specific libpq/server reasons count.
    if result.returncode==0:return 'accepted'
    text=result.stderr.decode('utf8','replace').lower()
    if 'password authentication failed for user' in text:return 'password_rejected'
    if 'no password supplied' in text:return 'password_missing'
    return 'other_failure'

def validate_hba(rows):
    require(isinstance(rows,list) and rows and all(isinstance(row,list) and len(row)==3 for row in rows),'invalid HBA evidence')
    require(all(t in ('local','host','hostssl','hostnossl','hostgssenc','hostnogssenc') and m=='scram-sha-256' and e is None for t,m,e in rows),'non SCRAM or invalid HBA rule')
    local=sum(t=='local' for t,_,_ in rows);host=len(rows)-local
    require(local>0 and host>0,'missing local or host HBA rules')
    return {'local_scram_rules':local,'host_scram_rules':host,'other_rules':0,'parse_errors':0}

class ProvisionPG(RolePG):
    def __init__(self,root):
        super().__init__('postgres:16',root);self.passwords={r:uuid.uuid4().hex+uuid.uuid4().hex for r in ROLES};self.provisioned=False;self.opened=set();self.closed=set()
    def cmd(self,*args,**kw):
        if args and args[0]=='run':args=hardened_run_args(args)
        return super().cmd(*args,**kw)
    def exec(self,*args,**kw):
        # Administrative socket commands now authenticate too. Role commands set their own password.
        if args and args[0] in ('psql','pg_dump','createdb','pg_isready'):
            args=('env','PGPASSWORD='+self.password,'PGPASSFILE=/dev/null',*args)
        return super().exec(*args,**kw)
    def auth_configuration(self):
        rows=json.loads(self.sql('fixture_source',"SELECT coalesce(json_agg(json_build_array(type,auth_method,error) ORDER BY rule_number),'[]'::json)::text FROM pg_hba_file_rules"))
        facts=validate_hba(rows)
        require(self.sql('fixture_source','SHOW password_encryption').strip()=='scram-sha-256','password encryption not SCRAM')
        facts['password_encryption']='scram-sha-256'
        return facts
    def scram_verifiers(self):
        # Export only counts, never the actual verifiers.
        roles=','.join("'"+r+"'" for r in (*ROLES,'fixture'))
        count=self.sql('fixture_source',f"SELECT count(*) FROM pg_authid WHERE rolname IN ({roles}) AND rolpassword LIKE 'SCRAM-SHA-256$%'").strip()
        require(count==str(len(ROLES)+1),'SCRAM verifier inventory mismatch')
        require(len(set(self.passwords.values())|{self.password})==len(ROLES)+1,'duplicate fixture secrets')
        return {'scram_verifiers':int(count),'distinct_generated_secrets':len(ROLES)+1}
    def sql(self,db,sql):
        require(db in DBS,'invalid database scope')
        x=self.exec('psql','-X','-qAt','-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose','-U','fixture','-d',db,data=sql.encode('utf8'),ok=False)
        if x.returncode:raise q.ProbeFailure('admin_sql_failed',database=db,sqlstates=sorted(set(re.findall(r'\b(?:42501|28000|28P01|55000|0A000|42P01|42704|42601|23503|23505|XX000)\b',x.stderr.decode('utf8','replace')))))
        return x.stdout.decode('utf8')
    def role_cmd(self,role,db,tool,*args,data=None,ok=True):
        require(role in ROLES and db in DBS and tool in ('psql','pg_dump','pg_restore','bash'),'invalid fixture command')
        x=self.exec('env','PGPASSWORD='+self.passwords[role],'PGHOST=127.0.0.1','PGPORT=5432','PGUSER='+role,'PGDATABASE='+db,tool,*args,data=data,ok=False,timeout=180)
        if ok and x.returncode:raise q.ProbeFailure('fixture_sql_failed',role=role,tool=tool,sqlstates=sorted(set(re.findall(r'\b(?:42501|28000|28P01|55000|0A000|42P01|23503|23505|XX000)\b',x.stderr.decode('utf8','replace')))))
        return x
    def url_role(self,role,db='fixture_source'):
        require(role in ROLES and db in DBS,'invalid fixture URL')
        return f'postgresql://{role}:{self.passwords[role]}@127.0.0.1:{self.port}/{db}?connection_limit=4&connect_timeout=5'
    def env(self,role,st):return {**q.clean_env(),'DATABASE_URL':self.url_role(role),'TSX_TSCONFIG_PATH':str(st/'apps/api/tsconfig.json'),'TSX_DISABLE_CACHE':'1','PRISMA_HIDE_UPDATE_MESSAGE':'1','CHECKPOINT_DISABLE':'1'}
    def provision(self):
        require(not self.provisioned,'reprovision refused')
        require(self.sql('fixture_source','SHOW max_prepared_transactions').strip()=='0','2PC enabled')
        require(self.sql('fixture_source','SELECT count(*) FROM pg_prepared_xacts').strip()=='0','prepared xacts exist')
        require(self.sql('fixture_source',"SELECT count(*) FROM pg_roles WHERE rolname IN ("+','.join("'"+r+"'" for r in ROLES)+")").strip()=='0','existing role scope')
        sql=['BEGIN;','REVOKE CONNECT,TEMPORARY ON DATABASE fixture_source,postgres,template1 FROM PUBLIC;']
        for r,pw in self.passwords.items():sql.append(f"CREATE ROLE {ident(r)} NOLOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;")
        sql+=['ALTER DATABASE fixture_source OWNER TO fixture_migrate;','REVOKE ALL ON SCHEMA public FROM PUBLIC;',defaults('fixture_migrate'),'GRANT CONNECT ON DATABASE fixture_source TO fixture_api,fixture_worker,fixture_backup,fixture_seed,fixture_control;','COMMIT;']
        x=self.exec('psql','-X','-q','-v','ON_ERROR_STOP=1','-U','fixture','-d','fixture_source',data='\n'.join(sql).encode(),ok=False);require(x.returncode==0,'provision failed')
        self.provisioned=True
        for r in ROLES:self.deny_connect(r)
        try:self.provision()
        except ValueError:pass
        else:raise ValueError('reprovision accepted')
        return {'roles':len(ROLES),'initial_nologin':len(ROLES),'2pc':0,'repeat_refused':True,'cluster_identifier_present':bool(self.sql('fixture_source','SELECT system_identifier FROM pg_control_system()').strip())}
    def open(self,*rs):
        require(self.provisioned and all(r in ROLES and r not in self.opened and r not in self.closed for r in rs),'fixture role scope or reuse');self.sql('fixture_source',' '.join(f'ALTER ROLE {ident(r)} LOGIN;' for r in rs));self.opened.update(rs)
    def fence(self,*rs):
        require(all(r in ROLES for r in rs),'fixture role scope')
        for r in rs:
            self.sql('fixture_source',f"ALTER ROLE {ident(r)} NOLOGIN; REVOKE CONNECT ON DATABASE fixture_source FROM {ident(r)}; SELECT pg_terminate_backend(pid,5000) FROM pg_stat_activity WHERE usename='{r}' AND pid<>pg_backend_pid();")
            require(self.sql('fixture_source',f"SELECT count(*) FROM pg_stat_activity WHERE usename='{r}'").strip()=='0','role sessions remain');self.deny_connect(r)
        self.closed.update(rs)
        return len(rs)
    def history(self,db='fixture_source'):
        return [json.loads(s) for s in self.sql(db,"SELECT json_build_array(migration_name,checksum,finished_at IS NOT NULL,rolled_back_at IS NULL,applied_steps_count)::text FROM public._prisma_migrations ORDER BY migration_name").splitlines()]
    def history_expected(self,st):
        h=self.history();paths=sorted((st/'apps/api/prisma/migrations').glob('*/migration.sql'));expected=[[p.parent.name,sha(p)] for p in paths]
        require(len(h)==2 and [r[:2] for r in h]==expected and all(r[2] is True and r[3] is True and r[4]>=1 for r in h),'actual migration history mismatch');return h
    def catalog(self,db,owner):
        queries={'tables':"SELECT n.nspname||'.'||c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p')",'sequences':"SELECT schemaname||'.'||sequencename FROM pg_sequences WHERE schemaname IN ('public','insights')",'types':"SELECT n.nspname||'.'||t.typname FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname IN ('public','insights') AND t.typtype='e'",'functions':"SELECT n.nspname||'.'||p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('public','insights')"}
        for k,s in queries.items():require(sorted(self.sql(db,s).splitlines())==sorted(CAT[k]+([HISTORY] if k=='tables' else [])),'catalog mismatch '+k)
        require(self.sql(db,f"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p','S') AND pg_get_userbyid(c.relowner)<>'{owner}'").strip()=='0','relation owner mismatch')
        return {**{k:len(v) for k,v in CAT.items()},'prisma_history':1}
    def policy(self,db,writers,backup=None):
        self.sql(db,grants(writers,backup))
        for role in writers:
            for privilege in ('SELECT','INSERT','UPDATE','DELETE'):
                require(self.sql(db,f"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND c.relname<>'_prisma_migrations' AND has_table_privilege('{role}',c.oid,'{privilege}')").strip()=='78','writer ACL missing')
            require(self.sql(db,f"SELECT has_table_privilege('{role}','{HISTORY}','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_schema_privilege('{role}','public','CREATE') OR has_schema_privilege('{role}','insights','CREATE')").strip()=='f','unexpected writer ACL')
            require(self.sql(db,f"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND (has_table_privilege('{role}',c.oid,'TRUNCATE,REFERENCES,TRIGGER') OR has_table_privilege('{role}',c.oid,'SELECT WITH GRANT OPTION,INSERT WITH GRANT OPTION,UPDATE WITH GRANT OPTION,DELETE WITH GRANT OPTION'))").strip()=='0','excess table privilege')
        for role in writers:
            for seq in CAT['sequences']:
                require(self.sql(db,f"SELECT has_sequence_privilege('{role}','{seq}','USAGE') AND has_sequence_privilege('{role}','{seq}','SELECT') AND NOT has_sequence_privilege('{role}','{seq}','UPDATE,USAGE WITH GRANT OPTION,SELECT WITH GRANT OPTION')").strip()=='t','sequence ACL mismatch')
            require(self.sql(db,f"SELECT has_database_privilege('{role}',current_database(),'CONNECT') AND NOT has_database_privilege('{role}',current_database(),'CREATE,TEMPORARY,CONNECT WITH GRANT OPTION')").strip()=='t','database ACL mismatch')
            for schema in ('public','insights'):
                require(self.sql(db,f"SELECT has_schema_privilege('{role}','{schema}','USAGE') AND NOT has_schema_privilege('{role}','{schema}','CREATE,USAGE WITH GRANT OPTION')").strip()=='t','schema ACL mismatch')
            require(self.sql(db,f"SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname IN ('public','insights') AND t.typtype='e' AND has_type_privilege('{role}',t.oid,'USAGE') AND NOT has_type_privilege('{role}',t.oid,'USAGE WITH GRANT OPTION')").strip()=='40','enum ACL mismatch')
            require(self.sql(db,f"SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('public','insights') AND has_function_privilege('{role}',p.oid,'EXECUTE') AND NOT has_function_privilege('{role}',p.oid,'EXECUTE WITH GRANT OPTION')").strip()=='5','routine ACL mismatch')
        require(self.sql(db,"SELECT count(*) FROM pg_namespace n CROSS JOIN LATERAL aclexplode(COALESCE(n.nspacl,acldefault('n',n.nspowner))) a WHERE n.nspname IN ('public','insights') AND a.grantee=0").strip()=='0','PUBLIC schema privilege remains')
        require(self.sql(db,"SELECT count(*) FROM pg_database d CROSS JOIN LATERAL aclexplode(COALESCE(d.datacl,acldefault('d',d.datdba))) a WHERE d.datname=current_database() AND a.grantee=0").strip()=='0','PUBLIC database privilege remains')
        # PUBLIC ACL checked via grantee zero in the actual object ACL; NULL ACL is evaluated using acldefault.
        for sql in ("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl,acldefault(CASE WHEN c.relkind='S' THEN 's' ELSE 'r' END::\"char\",c.relowner))) a WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p','S') AND a.grantee=0", "SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE n.nspname IN ('public','insights') AND a.grantee=0", "SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace CROSS JOIN LATERAL aclexplode(COALESCE(t.typacl,acldefault('T',t.typowner))) a WHERE n.nspname IN ('public','insights') AND t.typtype='e' AND a.grantee=0"):
            require(self.sql(db,sql).strip()=='0','PUBLIC object privilege remains')
        if backup:
            require(self.sql(db,f"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND has_table_privilege('{backup}',c.oid,'SELECT') AND NOT has_table_privilege('{backup}',c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,SELECT WITH GRANT OPTION')").strip()=='79','backup ACL mismatch')
        if backup:
            for seq in CAT['sequences']:
                require(self.sql(db,f"SELECT has_sequence_privilege('{backup}','{seq}','SELECT') AND NOT has_sequence_privilege('{backup}','{seq}','USAGE,UPDATE,SELECT WITH GRANT OPTION')").strip()=='t','backup sequence ACL mismatch')
        require(self.sql(db,"SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member WHERE r.rolname IN ("+','.join("'"+r+"'" for r in ROLES)+")").strip()=='0','role membership unexpected')
        require(self.sql(db,"SELECT count(*) FROM pg_roles WHERE rolname IN ("+','.join("'"+r+"'" for r in ROLES)+") AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)").strip()=='0','role attributes unexpected')
        return {'writers':list(writers),'backup':backup,'history_writer_access':False,'memberships':0}
    def new_objects_closed(self):
        self.role_sql('fixture_migrate',"CREATE TABLE public.fixture_pending(id int); CREATE SEQUENCE public.fixture_pending_seq; CREATE TYPE public.fixture_pending_type AS ENUM ('x'); CREATE FUNCTION public.fixture_pending_fn() RETURNS int LANGUAGE sql AS 'SELECT 1';")
        for role in (*WRITERS,'fixture_backup'):
            require(self.sql('fixture_source',f"SELECT has_table_privilege('{role}','public.fixture_pending','SELECT,INSERT,UPDATE,DELETE') OR has_sequence_privilege('{role}','public.fixture_pending_seq','USAGE,SELECT,UPDATE') OR has_type_privilege('{role}','public.fixture_pending_type','USAGE') OR has_function_privilege('{role}','public.fixture_pending_fn()','EXECUTE')").strip()=='f','future object unexpectedly open')
        self.role_sql('fixture_migrate','DROP FUNCTION public.fixture_pending_fn(); DROP TYPE public.fixture_pending_type; DROP SEQUENCE public.fixture_pending_seq; DROP TABLE public.fixture_pending;')
        return {'new_objects_closed':4,'roles_checked':4}
    def negative(self,roles,others=False):
        facts={}
        for role in roles:
            for label,sql in {'history_read':'SELECT * FROM public._prisma_migrations','history_write':'UPDATE public._prisma_migrations SET checksum=checksum WHERE false','create':'CREATE TABLE public.fixture_forbidden(id int)','alter':'ALTER TABLE public.organizations ADD COLUMN fixture_forbidden int','truncate':'TRUNCATE public.organizations','set_role':'SET ROLE fixture_migrate','role_change':'ALTER ROLE fixture_worker NOLOGIN','file_read':"SELECT pg_read_file('/fixture_not_read')",'setval':"SELECT setval('insights.fact_tasks_id_seq',1)",'2pc':"BEGIN; UPDATE public.organizations SET display_name=display_name WHERE slug='fixture-a'; PREPARE TRANSACTION 'fixture-forbidden';"}.items():
                facts[role+'_'+label]=self.deny(role,sql,states=('55000','0A000') if label=='2pc' else ('42501',))
        if not others:return facts
        for label,sql in {'write':'UPDATE public.organizations SET display_name=display_name WHERE false','nextval':"SELECT nextval('insights.fact_tasks_id_seq')",'ddl':'CREATE TABLE public.fixture_forbidden(id int)'}.items():facts['backup_'+label]=self.deny('fixture_backup',sql)
        for label,sql in {'write':'UPDATE public.organizations SET display_name=display_name WHERE false','role':'ALTER ROLE fixture_api NOLOGIN','set_role':'SET ROLE fixture_migrate'}.items():
            facts['control_'+label]=self.deny('fixture_control',sql)
        return facts
    def auth_probe(self,role,password,transport,expected,label):
        require(role in AUTH_ROLES and transport in ('tcp','socket'),'invalid auth probe scope')
        host='127.0.0.1' if transport=='tcp' else '/var/run/postgresql'
        result=self.exec('env','LC_ALL=C','PGPASSWORD='+password,'PGPASSFILE=/dev/null','PGCONNECT_TIMEOUT=5',
                         'psql','-X','-w','-qAt','-h',host,'-p','5432','-U',role,'-d','fixture_source',
                         '-c',"SELECT session_user=current_user AND current_user='"+role+"' AND current_database()='fixture_source' AND (inet_client_addr() IS "+('NOT NULL' if transport=='tcp' else 'NULL')+")",ok=False,timeout=15)
        category=auth_category(result)
        if category!=expected or (expected=='accepted' and result.stdout.strip()!=b't'):
            raise q.ProbeFailure('credential_probe_failed',role=role,transport=transport,probe=label,expected=expected,observed=category,exit_code=result.returncode,identity_verified=result.stdout.strip()==b't')
        return category
    def credential_separation(self):
        facts={}
        for transport in ('tcp','socket'):
            positive=cross=wrong=missing=0
            for role in AUTH_ROLES:
                self.auth_probe(role,self.passwords[role],transport,'accepted','own');positive+=1
                for other in AUTH_ROLES:
                    if other==role:continue
                    self.auth_probe(role,self.passwords[other],transport,'password_rejected','cross_'+other);cross+=1
                invalid='invalid-'+uuid.uuid4().hex
                self.auth_probe(role,invalid,transport,'password_rejected','incorrect');wrong+=1
                self.auth_probe(role,'',transport,'password_missing','missing');missing+=1
            facts[transport]={'verified_session_identities':positive,'cross_secret_refusals':cross,'wrong_secret_refusals':wrong,'missing_secret_refusals':missing}
        return facts
    def seed_fixture(self,st):
        pg=self
        class Adapter:
            def sql(self,db,sql):return pg.role_sql('fixture_seed',sql,db)
        require(PG.setup(Adapter(),st/'no-migrations-for-fixture-seed')==[],'fixture seed unexpected migration');return 2
    def restore_target(self):
        # Source role CONNECT is denied by target's database ACL. No operational target role is opened.
        self.exec('createdb','-U','fixture','-O','fixture_restore_owner','fixture_restore')
        self.sql('fixture_restore','REVOKE CONNECT,TEMPORARY ON DATABASE fixture_restore FROM PUBLIC; REVOKE ALL ON SCHEMA public FROM PUBLIC;'+defaults('fixture_restore_owner'))
        require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p','v','m','S','f')").strip()=='0','target not empty')
        self.open('fixture_restore_owner');require(self.val('fixture_restore_owner','SELECT current_user','fixture_restore')=='fixture_restore_owner','target identity mismatch')
        self.deny_connect('fixture_restore_owner','fixture_source')
        self.role_cmd('fixture_restore_owner','fixture_restore','pg_restore','--no-owner','--no-acl','--single-transaction','--exit-on-error','--dbname=fixture_restore','/tmp/10a.dump')
        self.catalog('fixture_restore','fixture_restore_owner')
        require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND (has_table_privilege('fixture_api',c.oid,'SELECT') OR has_table_privilege('fixture_worker',c.oid,'SELECT') OR has_table_privilege('fixture_backup',c.oid,'SELECT'))").strip()=='0','source ACL imported')
        self.sql('fixture_restore','REASSIGN OWNED BY fixture_restore_owner TO fixture_target_owner; ALTER DATABASE fixture_restore OWNER TO fixture_target_owner; GRANT CONNECT ON DATABASE fixture_restore TO fixture_target_api,fixture_target_worker;'+defaults('fixture_target_owner'))
        self.catalog('fixture_restore','fixture_target_owner');self.policy('fixture_restore',('fixture_target_api','fixture_target_worker'))
        self.fence('fixture_restore_owner');self.deny_connect('fixture_restore_owner','fixture_restore')
        require(self.sql('fixture_restore',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_api','fixture_worker','fixture_migrate','fixture_seed','fixture_backup','fixture_control','fixture_restore_owner') AND has_database_privilege(rolname,'fixture_restore','CONNECT')").strip()=='0','source or restore role retains target CONNECT')
        require(self.sql('fixture_source',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_target_api','fixture_target_worker','fixture_target_owner') AND has_database_privilege(rolname,'fixture_source','CONNECT')").strip()=='0','target retains source CONNECT')
        self.deny_connect('fixture_backup','fixture_restore')
        for r in ('fixture_target_api','fixture_target_worker'):self.deny_connect(r,'fixture_restore');self.deny_connect(r,'fixture_source')
        return {'target_business_tables':78,'target_history':1,'source_acl_imported':False,'target_generation_closed':True}

# Report full gates separately, never infer a full owner/deployment PASS.
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10c2/1','revision':'R2B','status':'BLOCKED_OR_INCOMPLETE','started_at':utc(),'checks':{},'full_gates':{f'R10C-{i:02d}':'NOT_RUN' for i in range(1,13)},'limits':['fixture only; wide DML not minimum ACL; no full protected admission, witness or scoped executor','no production secrets isolation, Compose or real provider tests','seed entrypoint not fenced by broad DML alone; no claim that direct seed with API role is denied','no graceful drain, no actual HTTP/worker startup, no Kristal roundtrip; restore remains closed']};start=time.monotonic();verified=False
    try:
        q.check(r,'pack_integrity',pack);q.check(r,'owner_pins_before',lambda:owners(a.workspace));verified=True
        q.check(r,'harness_tests',lambda:harness());r['node_runtime']=q.node_runtime_facts()
        with q.stage_directory(r) as w:
            st=w/'staged';q.check(r,'stage',lambda:stage(a.workspace,st))
            if a.preflight:r['status']='PROVISIONING_PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                with q.dependency_links(a.workspace/'Orgo/Orgo',st,r):
                    n=q.Native.__new__(q.Native);n.children=[];n.child_logs=[];n.counter=0
                    try:
                        q.check(r,'prisma_reviewed_pair',lambda:prisma_check(n,a.workspace/'Orgo/Orgo'))
                        paths=resolve(n,st);q.check(r,'installed_cli',lambda:{'prisma':'5.14.0','tsx_resolved':True})
                        with ProvisionPG(w) as pg:
                            r['postgres']=pg.versions
                            q.check(r,'auth_configuration',pg.auth_configuration)
                            q.check(r,'provision_closed',pg.provision);q.check(r,'scram_verifiers',pg.scram_verifiers);pg.open('fixture_migrate')
                            args=[q.node(),str(HERE/'driver.cjs'),paths['cli'],'migrate','deploy','--schema',str(st/'apps/api/prisma/schema.prisma')]
                            q.check(r,'prisma_migrate_deploy',lambda:bool(must(n,args,pg.env('fixture_migrate',st),180,True) is not None))
                            history_before=q.check(r,'migration_history',lambda:pg.history_expected(st));q.check(r,'migrate_rerun',lambda:bool(must(n,args,pg.env('fixture_migrate',st),180,True) is not None));q.check(r,'history_unchanged',lambda:require(pg.history()==history_before,'history changed'))
                            q.check(r,'source_catalog',lambda:pg.catalog('fixture_source','fixture_migrate'));q.check(r,'source_acl',lambda:pg.policy('fixture_source',WRITERS,'fixture_backup'));q.check(r,'future_objects_closed',pg.new_objects_closed);q.check(r,'migration_fenced',lambda:pg.fence('fixture_migrate'))
                            pg.open('fixture_seed');q.check(r,'seed_fixture',lambda:pg.seed_fixture(st));q.check(r,'seed_permission_refusals',lambda:pg.negative(('fixture_seed',))); 
                            # Real owner seed, once, with dedicated credential and fixture tenant already present.
                            seedenv={**pg.env('fixture_seed',st),'ORGO_ADMIN_PASSWORD':'fixture-'+uuid.uuid4().hex,'ORGO_ORGANIZATION':'fixture-a','ORGO_ADMIN_EMAIL':'seed-owner@example.test','ORGO_ORGANIZATION_NAME':'Fixture A'}
                            q.check(r,'owner_seed',lambda:bool(must(n,[q.node(),str(HERE/'driver.cjs'),'--import',paths['tsx'],str(st/'apps/api/prisma/seed.ts')],seedenv,90,True) is not None));q.check(r,'seed_persisted',lambda:require(pg.sql('fixture_source',"SELECT count(*) FROM user_accounts WHERE email='seed-owner@example.test'").strip()=='1','seed absent'));q.check(r,'seed_fenced',lambda:pg.fence('fixture_seed'))
                            pg.open('fixture_backup','fixture_control','fixture_api','fixture_worker');q.check(r,'permission_refusals',lambda:pg.negative(('fixture_api','fixture_worker'),True));q.check(r,'credential_separation',pg.credential_separation);q.check(r,'direct_migrate_refused',lambda:direct_migrate_refusal(n,args,pg.env('fixture_api',st)));pg.mark('fixture_source')
                            # Reuse 10A actual service assertions with the adopted source, not old runtime.
                            def service(phase):
                                role='fixture_'+phase
                                text=must(n,[q.node(),str(HERE/'driver.cjs'),'--import',paths['tsx'],str(HERE/'role_probe.mjs'),str(st),phase,pg.marker],pg.env(role,st),180,True)
                                return parse_evidence(text,CHECKS[phase])
                            q.check(r,'api_services',lambda:service('api'));q.check(r,'api_fenced',lambda:pg.fence('fixture_api'));q.check(r,'worker_services_after_api_fence',lambda:service('worker'));q.check(r,'worker_fenced',lambda:pg.fence('fixture_worker','fixture_control'));pg.unmark('fixture_source');q.check(r,'source_no_other_clients',lambda:pg.no_other_clients('fixture_source'));q.check(r,'history_still_unchanged',lambda:require(pg.history()==history_before,'history changed'));q.check(r,'no_prepared_transactions',lambda:require(pg.sql('fixture_source','SELECT count(*) FROM pg_prepared_xacts').strip()=='0','prepared transactions remain'))
                            before=q.check(r,'source_snapshot',lambda:pg.snapshot('fixture_source'));q.check(r,'read_only_dump',lambda:pg.backup(st));q.check(r,'restore_target_closed',pg.restore_target);q.check(r,'restore_equal',lambda:require(pg.snapshot('fixture_restore')==before,'restored inventory differs'));q.check(r,'source_unchanged',lambda:require(pg.snapshot('fixture_source')==before,'source changed'));q.check(r,'backup_fenced',lambda:pg.fence('fixture_backup'))
                        q.check(r,'container_removed',lambda:require(pg.cid is None,'container cleanup incomplete'))
                    finally:q.check(r,'child_cleanup',n.close)
                r['status']='PROVISIONING_PRISMA_ACL_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except Exception as e:r['status']='BLOCKED_OR_INCOMPLETE';r['error']=q.error_facts(e)
    finally:
        if verified:
            try:q.check(r,'owner_pins_after',lambda:owners(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        if any(x.get('verdict')=='FAIL' for x in r['checks'].values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=a.out/('Kristal_Operations_Lot10C2_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return 0 if r['status']!='BLOCKED_OR_INCOMPLETE' else 1

def direct_migrate_refusal(n,args,env):
    code,text=run_owned(n,args,env,120,True)
    if not code or not re.search(r'permission denied|access denied|denied access|P1010',text,re.I):raise q.ProbeFailure('direct_migration_refusal_not_proven',exit_code=code,child=q.log_facts(text.encode()))
    return {'permission_refusal':True,'exit_code':code}

def prisma_check(n,root):
    text=must(n,[q.node(),str(HERE/'prisma_check.mjs'),str(root)],q.clean_env(),60)
    rows=[x.removeprefix('OPS09_PRISMA_CHECK ') for x in text.splitlines() if x.startswith('OPS09_PRISMA_CHECK ')]
    require(len(rows)==1,'Prisma proof absent');d=json.loads(rows[0]);require(d.get('mode') in ('exact_normalized','horizontal_spacing_only','reviewed_prisma_514_pair'),'Prisma schema mismatch');return {k:v for k,v in d.items() if k=='mode' or isinstance(v,str) and re.fullmatch(r'[a-f0-9]{64}',v)}

def resolve(n,st):
    # No raw paths in report: return them to caller via closure, report only facts below.
    text=must(n,[q.node(),str(st/'apps/api/resolve.mjs')],q.clean_env(),30)
    d=json.loads(text.strip());require(Path(d['cli']).is_file() and d['tsx'].startswith('file:'),'installed CLI/tsx missing');return d

def harness():
    x=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_10c2'],cwd=HERE,env=q.clean_env(),capture_output=True,encoding='utf8',errors='replace',timeout=90)
    m=re.search(r'Ran (\d+) tests? in ',x.stderr+x.stdout);require(x.returncode==0 and m and int(m.group(1))==24 and not re.search(r'\bskipped=',x.stderr+x.stdout),'harness failure');return 24
if __name__=='__main__':raise SystemExit(main())
