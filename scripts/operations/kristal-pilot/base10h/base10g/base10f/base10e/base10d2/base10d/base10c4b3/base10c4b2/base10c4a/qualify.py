"""10C4-A: isolated Compose database/maintenance integration, never install."""
from __future__ import annotations
import argparse, ast, concurrent.futures as cf, hashlib, importlib.util, json, os, re, shutil, subprocess, sys, time, uuid, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('previous_10c3', HERE/'base10c3/qualify.py')
c=importlib.util.module_from_spec(spec);sys.modules[spec.name]=c;spec.loader.exec_module(c)
b=c.b;q=c.q;require=c.require;utc=c.utc
BASE=b.HERE
SCHEMAS=('--schema=public','--schema=insights')
TEMPLATE=json.loads((HERE/'compose.fixture.json').read_text())
LABEL='koa.operations.fixture'
PROJECT_PREFIX='koa10c4a-'
# Only OS installation paths needed for Windows Docker CLI plugin discovery.
# No inherited DOCKER_*, COMPOSE_*, PG* or fixture secrets.
DOCKER_OS_KEYS=frozenset({'PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','PROGRAMDATA','ALLUSERSPROFILE'})
for node in ast.walk(ast.parse(Path(__file__).read_text(encoding='utf8'))):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
        i={'require':1,'ValueError':0}.get(node.func.id)
        if i is not None and len(node.args)>i and isinstance(node.args[i],ast.Constant) and isinstance(node.args[i].value,str):q.SAFE_MESSAGES.add(node.args[i].value)

def pack():
    pins=json.loads((HERE/'pack_pins.json').read_text())
    actual={p.relative_to(HERE).as_posix() for p in HERE.rglob('*') if p.is_file() and p!=HERE/'pack_pins.json' and '__pycache__' not in p.parts}
    require(actual==set(pins),'pack inventory mismatch')
    require(all(b.safe(HERE/k) and b.sha(HERE/k)==v for k,v in pins.items()),'pack drift')
    return len(pins)

def template_check(d):
    require(set(d)=={'services','networks'} and set(d['services'])=={'postgres'},'unexpected Compose services')
    s=d['services']['postgres']
    require(set(s)=={'image','pull_policy','environment','command','ports','tmpfs','restart','labels'},'unexpected Compose service options')
    require(s['image']=='${FIXTURE_IMAGE:?local image required}' and s['pull_policy']=='never','image policy mismatch')
    require(s['ports']==[{'target':5432,'published':'0','protocol':'tcp','host_ip':'127.0.0.1'}],'port policy mismatch')
    require(s['tmpfs']==['/var/lib/postgresql/data:rw,size=768m','/tmp:rw,size=256m'],'tmpfs policy mismatch')
    require(s['environment']=={'POSTGRES_DB':'fixture_source','POSTGRES_USER':'fixture','POSTGRES_PASSWORD':'${FIXTURE_BOOTSTRAP_PASSWORD:?fixture secret required}','POSTGRES_HOST_AUTH_METHOD':'scram-sha-256','POSTGRES_INITDB_ARGS':'--auth-host=scram-sha-256 --auth-local=scram-sha-256'},'environment policy mismatch')
    require(s['command']==['-c','listen_addresses=*','-c','timezone=UTC','-c','password_encryption=scram-sha-256','-c','lc_messages=C','-c','max_prepared_transactions=0'],'postgres command mismatch')
    require(s['restart']=='no' and s['labels']=={LABEL:'lot10c4a'} and d['networks']=={'default':{'driver':'bridge'}},'fixture topology mismatch')
    return {'services':['postgres'],'api_worker_defined':False,'host_mounts':0,'restart':'no','network':'project bridge','publish':'127.0.0.1:ephemeral'}

def resolved_check(d,project,image,password):
    require(d.get('name')==project and set(d.get('services',{}))=={'postgres'},'resolved project mismatch')
    s=d['services']['postgres']
    require(s.get('image')==image and s.get('pull_policy')=='never','resolved image mismatch')
    require(s.get('environment')=={**TEMPLATE['services']['postgres']['environment'],'POSTGRES_PASSWORD':password},'resolved environment mismatch')
    require(s.get('command')==TEMPLATE['services']['postgres']['command'],'resolved command mismatch')
    require(not any(s.get(k) for k in ('volumes','volumes_from','privileged','build','env_file','network_mode','secrets','configs','devices','cap_add','pid','ipc','extra_hosts','container_name')),'resolved isolation mismatch')
    ports=s.get('ports',[])
    require(len(ports)==1 and ports[0].get('target')==5432 and str(ports[0].get('published','0'))=='0' and ports[0].get('protocol')=='tcp' and ports[0].get('host_ip')=='127.0.0.1','resolved port mismatch')
    require(set(s.get('tmpfs',[]))==set(TEMPLATE['services']['postgres']['tmpfs']) and s.get('restart')=='no' and s.get('labels',{}).get(LABEL)=='lot10c4a','resolved storage or label mismatch')
    require(set(d.get('networks',{}))=={'default'} and d['networks']['default'].get('name')==project+'_default' and d['networks']['default'].get('driver')=='bridge' and not d['networks']['default'].get('external') and not d.get('volumes'),'resolved network mismatch')
    return True

def inspect_check(obj,project,image_id):
    h=obj['HostConfig'];labels=obj['Config']['Labels'];net=obj['NetworkSettings'];ports=net['Ports'];binding=ports.get('5432/tcp') or []
    require(labels.get('com.docker.compose.project')==project and labels.get('com.docker.compose.service')=='postgres' and labels.get(LABEL)=='lot10c4a' and obj['Image']==image_id,'container ownership mismatch')
    require(h['NetworkMode']==project+'_default' and set(net['Networks'])=={project+'_default'},'container network mismatch')
    require(set(ports)=={'5432/tcp'} and len(binding)==1 and binding[0]['HostIp']=='127.0.0.1','actual port mismatch')
    require(not h.get('Binds') and not h.get('Privileged') and not h.get('VolumesFrom') and not h.get('CapAdd') and not h.get('Devices') and not h.get('PidMode') and h.get('RestartPolicy',{}).get('Name') in ('','no'),'actual isolation mismatch')
    require(set(h.get('Tmpfs') or {})=={'/var/lib/postgresql/data','/tmp'} and all(m['Type']=='tmpfs' for m in obj['Mounts']),'actual mount mismatch')
    port=int(binding[0]['HostPort']);require(0<port<65536,'invalid fixture port')
    return port

def docker_env(source=None):
    source=os.environ if source is None else source
    allowed=q.ENV_KEYS|DOCKER_OS_KEYS
    return {k:v for k,v in source.items() if k.upper() in allowed}

def compose_version_facts(result):
    # No raw subprocess message, path or environment is exported.
    raw=(result.stdout+result.stderr).decode('utf8','replace')
    if result.returncode==0:
        version=result.stdout.decode('utf8','replace').strip()
        require(re.fullmatch(r'v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.+-]+)?',version),'Compose version invalid')
        return {'version':version}
    if re.search(r"(?i)(is not a docker command|unknown command|unknown shorthand flag|unknown flag)",raw):category='command_not_recognized'
    elif re.search(r"(?i)(plugin.*(?:invalid|failed|not found|unable)|failed.*plugin|no such file|cannot find the file)",raw):category='plugin_discovery_or_launch'
    elif re.search(r"(?i)(access is denied|permission denied)",raw):category='access_denied'
    else:category='unclassified'
    raise q.ProbeFailure('compose_version_failed',exit_code=result.returncode,category=category,stdout_bytes=len(result.stdout),stderr_bytes=len(result.stderr))

class ComposePG(b.ProvisionPG):
    def __init__(self,root,report):
        super().__init__(root);self.report=report;self.project=PROJECT_PREFIX+uuid.uuid4().hex;self.started=False
        self.compose_file=root/'compose.fixture.json';self.envfile=root/'empty.env'
        shutil.copyfile(HERE/'compose.fixture.json',self.compose_file);self.envfile.write_text('',encoding='utf8')
    def cmd(self,*args,data=None,timeout=120,ok=True):
        # Avoid inherited Docker selection and error text (which may include credentials).
        env=docker_env()
        x=subprocess.run([self.docker,*map(str,args)],input=data,capture_output=True,timeout=timeout,env=env,cwd=self.root)
        if ok and x.returncode:raise q.ProbeFailure('docker_command_failed',command=str(args[0]),exit_code=x.returncode)
        return x
    def compose(self,*args,timeout=120,ok=True):
        env=docker_env()
        env.update(FIXTURE_IMAGE=self.image_ref,FIXTURE_BOOTSTRAP_PASSWORD=self.password)
        x=subprocess.run([self.docker,'compose','--project-directory',str(self.root),'--env-file',str(self.envfile),'-f',str(self.compose_file),'-p',self.project,*args],capture_output=True,timeout=timeout,env=env,cwd=self.root)
        if ok and x.returncode:raise q.ProbeFailure('compose_command_failed',command=args[0],exit_code=x.returncode)
        return x
    def objects(self,kind):
        args={'container':('ps','-aq'),'network':('network','ls','-q'),'volume':('volume','ls','-q')}[kind]
        return self.cmd(*args,'--filter','label=com.docker.compose.project='+self.project).stdout.decode().split()
    def __enter__(self):
        def plugin_env():
            env=docker_env();upper={k.upper():v for k,v in env.items()}
            if os.name=='nt':require(bool(upper.get('PROGRAMFILES')) and Path(upper['PROGRAMFILES']).is_absolute() and Path(upper['PROGRAMFILES']).is_dir(),'Windows ProgramFiles unavailable')
            return {'windows_installation_variables':sorted(k for k in DOCKER_OS_KEYS if k in upper),'inherited_docker_or_compose_overrides':False}
        q.check(self.report,'docker_plugin_environment',plugin_env)
        ctx=json.loads(self.cmd('context','inspect').stdout)[0]['Endpoints']['docker']['Host'];require(ctx.startswith(('npipe://','unix://')),'remote Docker refused')
        obj=json.loads(self.cmd('image','inspect','postgres:16').stdout)[0];self.image_id=obj['Id']
        require(re.fullmatch(r'sha256:[a-f0-9]{64}',self.image_id) and obj.get('Os')=='linux','invalid local Linux image')
        # Local tag only, no pulling; inspect_check binds the launched container to the reviewed image ID.
        self.image_ref="postgres:16"
        q.check(self.report,'compose_cli',lambda:compose_version_facts(self.cmd('compose','version','--short',ok=False)))
        q.check(self.report,'project_initially_empty',lambda:require(all(not self.objects(k) for k in ('container','network','volume')),'project collision'))
        q.check(self.report,'compose_resolved',lambda:resolved_check(json.loads(self.compose('config','--format','json').stdout),self.project,self.image_ref,self.password))
        try:
            self.started=True;self.compose('up','-d','--pull','never','--no-build','--no-deps','postgres',timeout=120)
            ids=self.objects('container');require(len(ids)==1,'unexpected project container count')
            self.cid=json.loads(self.cmd('inspect',ids[0]).stdout)[0]['Id']
            require(re.fullmatch(r'[0-9a-f]{64}',self.cid),'invalid container id')
            obj=json.loads(self.cmd('inspect',self.cid).stdout)[0]
            self.port=q.check(self.report,'compose_actual_isolation',lambda:inspect_check(obj,self.project,self.image_id))
            require(len(self.objects('network'))==1 and not self.objects('volume'),'unexpected project resources')
            for _ in range(60):
                if self.exec('pg_isready','-U','fixture','-d','fixture_source',ok=False).returncode==0 and self.exec('sh','-c','test "$(cat /proc/1/comm)" = postgres',ok=False).returncode==0:break
                time.sleep(1)
            else:raise ValueError('PostgreSQL readiness timeout')
            require(int(self.sql('fixture_source','SHOW server_version_num'))//10000==16,'PostgreSQL major mismatch')
            self.versions={k:re.search(r'\b16\.\d+\b',self.exec(k,'--version').stdout.decode()).group() for k in ('pg_dump','pg_restore')};self.versions['server']=re.search(r'\b16\.\d+\b',self.sql('fixture_source','SHOW server_version')).group()
            return self
        except BaseException:
            try:q.check(self.report,'compose_cleanup',self.close)
            except Exception:pass # the separate cleanup failure remains in the report
            raise
    def close(self):
        if not self.started:return True
        # Never remove foreign containers; only exact fresh project with known service label.
        for cid in self.objects('container'):
            obj=json.loads(self.cmd('inspect',cid).stdout)[0]
            labels=obj['Config']['Labels']
            require(labels.get('com.docker.compose.project')==self.project and labels.get('com.docker.compose.service')=='postgres' and labels.get(LABEL)=='lot10c4a','cleanup foreign container refused')
        self.compose('down','--timeout','10','--volumes',timeout=90)
        require(all(not self.objects(k) for k in ('container','network','volume')),'project resources remain')
        self.cid=None;self.started=False
        return {'containers':0,'networks':0,'volumes':0}
    def __exit__(self,typ,exc,tb):
        try:q.check(self.report,'compose_cleanup',self.close)
        except Exception:
            if exc is None:raise

def install_fence(pg,f):
    f.admin((c.HERE/'fence.sql').read_text(encoding='utf8'))
    for r in c.ROLES:
        f.admin(f"INSERT INTO fence_guard.approvals(subject,instance_id,generation,cluster_id,database_oid,role_oid,request_id,expires_at) SELECT '{r}','{f.instance}',1,system_identifier,(SELECT oid FROM pg_database WHERE datname=current_database()),(SELECT oid FROM pg_roles WHERE rolname='{r}'),'{f.requests[r]}',clock_timestamp()+interval '10 minutes' FROM pg_control_system();")
    return {'subjects':2,'authority':'fixture administrator only'}

def boundary(pg,f):
    for r in ('fixture_api','fixture_worker','fixture_backup'):
        require(f.admin(f"SELECT NOT has_schema_privilege('{r}','fence_guard','USAGE')")=='t','control schema accessible')
        f.denied(r,f.statement('fixture_api','close'))
    require(f.admin("SELECT NOT has_table_privilege('fixture_fence_owner','public.organizations','SELECT,UPDATE,INSERT,DELETE')")=='t','executor data ACL leak')
    f.denied('fixture_control','SELECT * FROM fence_guard.approvals')
    f.denied('fixture_control','ALTER ROLE fixture_api NOLOGIN')
    f.denied('fixture_control','UPDATE public.organizations SET display_name=display_name WHERE false')
    f.denied('fixture_control',f.statement('fixture_api','close',generation=0))
    return {'application_roles_isolated':3,'control_no_direct_ddl_or_dml':True,'stale_generation_refused':True}

def hold(pg,f,r):
    if f.pool is None:f.pool=cf.ThreadPoolExecutor(max_workers=2)
    f.jobs[r]=f.pool.submit(pg.role_sql,r,"BEGIN; UPDATE public.organizations SET display_name='fixture_uncommitted' WHERE slug='fixture-a'; SELECT pg_sleep(120); COMMIT;",ok=False)
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        if f.admin(f"SELECT count(*) FROM pg_stat_activity WHERE usename='{r}' AND wait_event='PgSleep'")=='1':return True
        require(not f.jobs[r].done(),'held process exited early');time.sleep(.15)
    raise ValueError('held session not observed')

def business_snapshot(pg,db):
    inv=pg.inventory(db)
    schema=pg.exec('pg_dump','-U','fixture','-d',db,'--schema-only','--no-owner','--no-acl',*SCHEMAS).stdout.decode()
    schema='\n'.join(l for l in schema.splitlines() if not l.startswith(('\\restrict ','\\unrestrict ')))
    inv['schema_sha256']=hashlib.sha256(schema.encode()).hexdigest()
    require(len(inv['tables'])==79 and len(inv['sequences'])==3 and b.HISTORY in inv['tables'],'business inventory mismatch')
    return inv

def validate_toc(toc):
    require(not re.search(r'(?m)^[^;\n].*\bfence_guard\b',toc),'control schema present in archive')
    require('TABLE DATA public _prisma_migrations' in toc,'migration history absent in archive')
    count=len(re.findall(r'(?m)^\d+; \d+ \d+ TABLE DATA (?:public|insights) ',toc))
    require(count==79,'archive table inventory mismatch')
    return count

def scoped_backup(pg):
    pg.role_cmd('fixture_backup','fixture_source','pg_dump','--format=custom','--no-owner','--no-acl',*SCHEMAS,'--file=/tmp/10a.dump')
    data=pg.exec('cat','/tmp/10a.dump').stdout;require(data.startswith(b'PGDMP'),'invalid dump')
    toc=pg.exec('pg_restore','--list','/tmp/10a.dump').stdout.decode()
    return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'table_data_entries':validate_toc(toc),'control_schema_excluded':True}

def archive_schema_plan(sql):
    # Schema-only SQL rendered by pg_restore from our own just-written archive.
    # Recognize only a complete, uncommented CREATE SCHEMA statement; never execute the rendering.
    names=re.findall(r'(?m)^CREATE SCHEMA (?:"([a-z_]+)"|([a-z_]+));[ \t]*\r?$',sql)
    names=[a or b for a,b in names]
    require(names.count('insights')==1 and names.count('public')<=1 and set(names)<= {'public','insights'},'unexpected archive schema definitions')
    # Explicit public CREATE is expected for the selected-schema archive. The alternative is
    # allowed only when the archive describes a public SCHEMA entry but emits no creation.
    if 'public' not in names:
        require(bool(re.search(r'(?m)^-- Name: public; Type: SCHEMA; Schema: -; Owner:',sql)) and '-- *not* creating schema, since initdb creates it' in sql,'archive public schema plan unknown')
    return {'create_public':'public' in names,'create_insights':True}

def inspect_restore_archive(pg,backup):
    data=pg.exec('cat','/tmp/10a.dump').stdout
    require(hashlib.sha256(data).hexdigest()==backup['sha256'] and len(data)==backup['bytes'],'archive changed since capture')
    # Rendering only, no SQL applied; do not report the rendered SQL.
    sql=pg.exec('pg_restore','--schema-only','--no-owner','--no-acl','--file=-','/tmp/10a.dump').stdout.decode('utf8')
    return archive_schema_plan(sql)

def prepare_public_schema(pg,plan):
    require(type(plan.get('create_public')) is bool and plan.get('create_insights') is True,'invalid restore plan')
    # Fixed disposable target. No user-selected database names and never CASCADE.
    require(pg.sql('fixture_restore',"SELECT current_database()='fixture_restore' AND pg_get_userbyid(datdba)='fixture_restore_owner' FROM pg_database WHERE datname=current_database()").strip()=='t','target identity mismatch')
    require(pg.sql('fixture_restore',"SELECT count(*)=1 FROM pg_namespace WHERE nspname IN ('public','insights','fence_guard') AND nspname='public'").strip()=='t','target public schema absent')
    require(pg.sql('fixture_restore',"SELECT count(*) FROM pg_namespace WHERE nspname IN ('insights','fence_guard')").strip()=='0','target unexpectedly populated')
    require(pg.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'").strip()=='0','target public contains relations')
    require(pg.sql('fixture_restore',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_api','fixture_worker','fixture_migrate','fixture_seed','fixture_backup','fixture_control','fixture_target_api','fixture_target_worker') AND has_database_privilege(rolname,'fixture_restore','CONNECT')").strip()=='0','target admissions not closed')
    if plan['create_public']:
        pg.sql('fixture_restore','DROP SCHEMA public RESTRICT;')
        require(pg.sql('fixture_restore',"SELECT count(*) FROM pg_namespace WHERE nspname='public'").strip()=='0','target public schema drop ineffective')
        return {'action':'removed_empty_public_restrict','archive_creates_public':True}
    return {'action':'retained_empty_public','archive_creates_public':False}

def restore_error_facts(result):
    raw=result.stderr.decode('utf8','replace')
    # Fixed error categories only: no raw SQL, arguments, messages, secrets or paths.
    rules=[
        ('duplicate_public_schema',r'(?i)schema ["\']public["\'] already exists'),
        ('schema_already_exists',r'(?i)schema .* already exists'),
        ('missing_schema',r'(?i)schema .* does not exist'),
        ('object_already_exists',r'(?i)(relation|type|function|constraint) .* already exists'),
        ('insufficient_privilege',r'(?i)(permission denied|must be owner|must be superuser)'),
        ('authentication_failed',r'(?i)(password authentication failed|no password supplied|not permitted to log in)'),
        ('missing_dependency',r'(?i)(relation|type|function|extension) .* does not exist'),
        ('archive_or_input_failure',r'(?i)(could not open input file|unsupported version|not a valid archive|could not read from input file)'),
        ('constraint_failure',r'(?i)(violates .* constraint|duplicate key value)'),
    ]
    category=next((label for label,pattern in rules if re.search(pattern,raw)),'unclassified')
    return {'category':category,'exit_code':result.returncode,'stderr_bytes':len(result.stderr)}

def run_scoped_restore(pg):
    result=pg.role_cmd('fixture_restore_owner','fixture_restore','pg_restore','--no-owner','--no-acl','--single-transaction','--exit-on-error','--dbname=fixture_restore','/tmp/10a.dump',ok=False)
    if result.returncode:raise q.ProbeFailure('native_pg_restore_failed',**restore_error_facts(result))
    return {'single_transaction':True,'no_owner':True,'no_acl':True}

def restore_scoped_target(self,plan,report):
    # Source role CONNECT is denied by target's database ACL. No operational target role is opened.
    require(self.started and re.fullmatch(r'[0-9a-f]{64}',self.cid or '') and re.fullmatch(r'koa10c4a-[0-9a-f]{32}',self.project),'restore not in fresh Compose fixture')
    self.exec('createdb','-U','fixture','-T','template0','-O','fixture_restore_owner','fixture_restore')
    self.sql('fixture_restore','REVOKE CONNECT,TEMPORARY ON DATABASE fixture_restore FROM PUBLIC; REVOKE ALL ON SCHEMA public FROM PUBLIC;'+b.defaults('fixture_restore_owner'))
    require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p','v','m','S','f')").strip()=='0','target not empty')
    self.open('fixture_restore_owner');require(self.val('fixture_restore_owner','SELECT current_user','fixture_restore')=='fixture_restore_owner','target identity mismatch')
    self.deny_connect('fixture_restore_owner','fixture_source')
    q.check(report,'restore_public_schema_preparation',lambda:prepare_public_schema(self,plan))
    q.check(report,'native_pg_restore',lambda:run_scoped_restore(self))
    self.catalog('fixture_restore','fixture_restore_owner')
    require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND (has_table_privilege('fixture_api',c.oid,'SELECT') OR has_table_privilege('fixture_worker',c.oid,'SELECT') OR has_table_privilege('fixture_backup',c.oid,'SELECT'))").strip()=='0','source ACL imported')
    self.sql('fixture_restore','REASSIGN OWNED BY fixture_restore_owner TO fixture_target_owner; ALTER DATABASE fixture_restore OWNER TO fixture_target_owner; GRANT CONNECT ON DATABASE fixture_restore TO fixture_target_api,fixture_target_worker;'+b.defaults('fixture_target_owner'))
    self.catalog('fixture_restore','fixture_target_owner');self.policy('fixture_restore',('fixture_target_api','fixture_target_worker'))
    self.fence('fixture_restore_owner');self.deny_connect('fixture_restore_owner','fixture_restore')
    require(self.sql('fixture_restore',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_api','fixture_worker','fixture_migrate','fixture_seed','fixture_backup','fixture_control','fixture_restore_owner') AND has_database_privilege(rolname,'fixture_restore','CONNECT')").strip()=='0','source or restore role retains target CONNECT')
    require(self.sql('fixture_source',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_target_api','fixture_target_worker','fixture_target_owner') AND has_database_privilege(rolname,'fixture_source','CONNECT')").strip()=='0','target retains source CONNECT')
    self.deny_connect('fixture_backup','fixture_restore')
    for r in ('fixture_target_api','fixture_target_worker'):self.deny_connect(r,'fixture_restore');self.deny_connect(r,'fixture_source')
    return {'target_business_tables':78,'target_history':1,'source_acl_imported':False,'target_generation_closed':True}

def native(r,root,st,w):
    check=lambda k,fn:q.check(r,k,fn)
    with q.dependency_links(root/'Orgo/Orgo',st,r):
        n=q.Native.__new__(q.Native);n.children=[];n.child_logs=[];n.counter=0
        try:
            check('prisma_reviewed_pair',lambda:b.prisma_check(n,root/'Orgo/Orgo'));paths=b.resolve(n,st)
            check('installed_cli',lambda:{'prisma':'5.14.0','tsx_resolved':True})
            with ComposePG(w,r) as pg:
                r['postgres']=pg.versions
                check('scram_configuration',pg.auth_configuration)
                check('provision_closed',pg.provision);check('scram_verifiers',pg.scram_verifiers);pg.open('fixture_migrate')
                args=[q.node(),str(BASE/'driver.cjs'),paths['cli'],'migrate','deploy','--schema',str(st/'apps/api/prisma/schema.prisma')]
                check('migrate_deploy',lambda:bool(b.must(n,args,pg.env('fixture_migrate',st),180,True) is not None))
                history=check('migration_history',lambda:pg.history_expected(st))
                check('migrate_rerun',lambda:bool(b.must(n,args,pg.env('fixture_migrate',st),180,True) is not None))
                check('history_unchanged',lambda:require(pg.history()==history,'history changed'))
                check('source_catalog',lambda:pg.catalog('fixture_source','fixture_migrate'))
                check('source_acl',lambda:pg.policy('fixture_source',b.WRITERS,'fixture_backup'))
                check('future_objects_closed',pg.new_objects_closed)
                check('migration_fenced',lambda:pg.fence('fixture_migrate'))
                pg.open('fixture_seed');check('seed_fixture',lambda:pg.seed_fixture(st))
                seedenv={**pg.env('fixture_seed',st),'ORGO_ADMIN_PASSWORD':'fixture-'+uuid.uuid4().hex,'ORGO_ORGANIZATION':'fixture-a','ORGO_ADMIN_EMAIL':'seed-owner@example.test','ORGO_ORGANIZATION_NAME':'Fixture A'}
                check('owner_seed',lambda:bool(b.must(n,[q.node(),str(BASE/'driver.cjs'),'--import',paths['tsx'],str(st/'apps/api/prisma/seed.ts')],seedenv,90,True) is not None))
                check('seed_persisted',lambda:require(pg.sql('fixture_source',"SELECT count(*) FROM user_accounts WHERE email='seed-owner@example.test'").strip()=='1','seed absent'))
                check('seed_fenced',lambda:pg.fence('fixture_seed'))
                f=c.Fixture(pg)
                try:
                    check('install_scoped_fencer',lambda:install_fence(pg,f))
                    pg.open('fixture_backup','fixture_control','fixture_api','fixture_worker')
                    check('control_boundary',lambda:boundary(pg,f))
                    check('credential_separation',pg.credential_separation)
                    pg.mark('fixture_source')
                    def service(phase):
                        text=b.must(n,[q.node(),str(BASE/'driver.cjs'),'--import',paths['tsx'],str(BASE/'role_probe.mjs'),str(st),phase,pg.marker],pg.env('fixture_'+phase,st),180,True)
                        return b.parse_evidence(text,b.CHECKS[phase])
                    def display():return f.admin("SELECT display_name FROM public.organizations WHERE slug='fixture-a'")
                    def ensure_rollback(expected):require(display()==expected,'uncommitted modification persisted')
                    check('api_services',lambda:service('api'))
                    name=display();check('api_held_transaction',lambda:hold(pg,f,'fixture_api'))
                    check('api_close_committed',lambda:f.close_role('fixture_api'))
                    check('api_finish',lambda:f.finish_role('fixture_api'))
                    check('api_rollback',lambda:ensure_rollback(name))
                    check('worker_services_after_api_fence',lambda:service('worker'))
                    name=display();check('worker_held_transaction',lambda:hold(pg,f,'fixture_worker'))
                    check('worker_close_committed',lambda:f.close_role('fixture_worker'))
                    check('worker_finish',lambda:f.finish_role('fixture_worker'))
                    check('worker_rollback',lambda:ensure_rollback(name))
                    check('fence_audit',f.audit)
                    check('idempotent_fence',lambda:require(all(f.step(x,'finish')=='FENCED' for x in c.ROLES),'fence retry failed'))
                    # No authority/approval is copied to the target; stop the requester before capture.
                    check('control_fenced',lambda:pg.fence('fixture_control'))
                finally:check('fixture_client_cleanup',f.cleanup)
                pg.unmark('fixture_source')
                check('source_no_other_clients',lambda:pg.no_other_clients('fixture_source'))
                check('history_still_unchanged',lambda:require(pg.history()==history,'history changed'))
                before=check('source_snapshot',lambda:business_snapshot(pg,'fixture_source'))
                backup=check('scoped_read_only_dump',lambda:scoped_backup(pg))
                plan=check('restore_archive_schema_plan',lambda:inspect_restore_archive(pg,backup))
                check('restore_target_closed',lambda:restore_scoped_target(pg,plan,r))
                check('restore_without_control_state',lambda:require(pg.sql('fixture_restore',"SELECT count(*) FROM pg_namespace WHERE nspname='fence_guard'").strip()=='0','control schema restored'))
                check('restore_equality',lambda:require(business_snapshot(pg,'fixture_restore')==before,'restored inventory differs'))
                check('source_unchanged',lambda:require(business_snapshot(pg,'fixture_source')==before,'source changed'))
                check('backup_fenced',lambda:pg.fence('fixture_backup'))
                check('source_fence_preserved',f.audit)
        finally:check('child_cleanup',n.close)

def tests():
    x=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_10c4a'],cwd=HERE,env=q.clean_env(),capture_output=True,encoding='utf8',errors='replace',timeout=90)
    m=re.search(r'Ran (\d+) tests? in ',x.stderr+x.stdout)
    require(x.returncode==0 and m and int(m.group(1))==41 and not re.search(r'\bskipped=',x.stderr+x.stdout),'harness failure')
    return 41

def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10c4a/1','revision':'R3','status':'BLOCKED_OR_INCOMPLETE','started_at':utc(),'checks':{},'full_gates':{f'R10C-{i:02d}':'NOT_RUN' for i in range(1,13)},'limits':['Compose fixture database only; no API/Worker container or production profile; actual services invoked in isolated host probes','admin is fixture publisher; real witness, credentials isolation, authority rollback and autonomous fencing remain open','bridge network and ephemeral loopback port, not an egress or hostile local user sandbox','wide DML permissions; no graceful drain or external effect reconciliation','selective archive schemas public and insights only; no authority export, no Kristal roundtrip, no activation','no adoption or changes to historical deployment']};start=time.monotonic();verified=False
    check=lambda k,fn:q.check(r,k,fn)
    try:
        check('pack_integrity',pack);check('base10c3_integrity',c.pack);check('base10c2_integrity',b.pack)
        check('owner_pins_before',lambda:b.owners(a.workspace));verified=True
        check('base10c2_harness',b.harness);check('base10c3_harness',c.checks_harness);check('harness_tests',tests)
        check('compose_template',lambda:template_check(TEMPLATE))
        with q.stage_directory(r) as w:
            st=w/'staged';check('stage',lambda:b.stage(a.workspace,st))
            if a.preflight:r['status']='COMPOSE_CONVERGENCE_PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                check('docker_cli',lambda:require(shutil.which('docker'),'Docker CLI absent'))
                native(r,a.workspace,st,w)
                r['status']='COMPOSE_CONVERGENCE_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except Exception as e:r['status']='BLOCKED_OR_INCOMPLETE';r['error']=q.error_facts(e)
    finally:
        if verified:
            try:check('owner_pins_after',lambda:b.owners(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        if any(x.get('verdict')=='FAIL' for x in r['checks'].values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=a.out/('Kristal_Operations_Lot10C4A_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return 0 if r['status']!='BLOCKED_OR_INCOMPLETE' else 1

if __name__=='__main__':raise SystemExit(main())
