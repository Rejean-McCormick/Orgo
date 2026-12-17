"""10C4B2 batched candidate qualification. No owner installation. Only fresh local fixture."""
from __future__ import annotations
import argparse,ast,difflib,hashlib,importlib.util,json,os,re,shutil,subprocess,sys,time,uuid,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('base10c4a',HERE/'base10c4a/qualify.py')
a=importlib.util.module_from_spec(spec);sys.modules[spec.name]=a;spec.loader.exec_module(a)
b,c,q=a.b,a.c,a.q
require,utc=a.require,a.utc
PINS=json.loads((HERE/'pins.json').read_text())
OVERLAY=json.loads((HERE/'overlay.json').read_text())
PREFIX='Orgo/Orgo/'
STAGE_EXTRA=('apps/api/package.json','apps/api/tsconfig.json','apps/api/tsconfig.build.json','apps/web/src/orgo/api.ts','package.json','scripts/operations/backup.sh','scripts/check-architecture.mjs')

for n in ast.walk(ast.parse(Path(__file__).read_text())):
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='require' and len(n.args)==2 and isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str):q.SAFE_MESSAGES.add(n.args[1].value)

def pack():
    pins=json.loads((HERE/'pack_pins.json').read_text())
    found={p.relative_to(HERE).as_posix() for p in HERE.rglob('*') if p.is_file() and p!=HERE/'pack_pins.json' and '__pycache__' not in p.parts}
    require(found==set(pins),'pack inventory mismatch')
    require(all(b.safe(HERE/p) and b.sha(HERE/p)==h for p,h in pins.items()),'pack drift')
    return len(pins)

def owners(root):
    require(len(PINS)==532,'owner inventory count')
    bad=[p for p,h in PINS.items() if not b.safe(root/p) or b.sha(root/p)!=h]
    if bad:raise q.ProbeFailure('owner_pins_divergent',paths=bad)
    for subtree in ('apps/api/src/','apps/api/prisma/migrations/','apps/api/test/'):
        loc=root/PREFIX/subtree
        actual={p.relative_to(root).as_posix() for p in loc.rglob('*') if p.is_file()}
        require(actual=={p for p in PINS if p.startswith(PREFIX+subtree)},'owner source inventory changed')
    return len(PINS)

def stage(root,st):
    count=0
    for rel,h in PINS.items():
        if not rel.startswith(PREFIX):continue
        path=rel.removeprefix(PREFIX)
        if not (path.startswith(('apps/api/src/','apps/api/prisma/','apps/api/test/')) or path in STAGE_EXTRA):continue
        t=st/path;t.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/rel,t);require(b.sha(t)==h,'stage hash mismatch');count+=1
    for rel,f in OVERLAY.items():
        t=st/rel
        require((not t.exists()) if f['old'] is None else t.is_file() and b.sha(t)==f['old'],'overlay baseline mismatch')
        t.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/'overlay'/rel,t);require(b.sha(t)==f['new'],'overlay candidate mismatch')
    api=st/'apps/api';shutil.copyfile(b.HERE/'resolve.mjs',api/'resolve.mjs')
    (api/'tsconfig.stage.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'rootDir':'src','outDir':'dist','sourceMap':False,'noEmitOnError':True},'include':['src/**/*.ts'],'exclude':['test','prisma','dist']}))
    (api/'tsconfig.typecheck.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'noEmit':True},'include':['src/**/*.ts','test/**/*.ts','prisma/*.ts']}))
    graph=relative_graph(st)
    paths=sorted((api/'prisma/migrations').glob('*/migration.sql'));require(len(paths)==2 and b.catalog_from_sql(paths)==b.CAT,'migration catalog differs')
    return {'copied':count,'modified':sum(x['old'] is not None for x in OVERLAY.values()),'new':sum(x['old'] is None for x in OVERLAY.values()),'relative_imports_checked':graph,'web_client_pin_verified':b.sha(st/'apps/web/src/orgo/api.ts')==PINS[PREFIX+'apps/web/src/orgo/api.ts']}

def relative_graph(st):
    # All literal TS relative imports/re-exports, including historical tests and new maintenance files.
    # Not a replacement for tsc; package resolution remains the actual compiler's job.
    pattern=re.compile(r"""(?:\bfrom\s*|\bimport\s*\(\s*|\brequire\s*\(\s*|\bimport\s*)['"]([.][.\/][^'"\r\n]+)['"]""")
    count=0;missing=[]
    for src in sorted(st.rglob('*.ts')):
        for match in pattern.finditer(src.read_text(encoding='utf-8-sig')):
            module=match.group(1)
            target=(src.parent/module).resolve()
            if not target.is_relative_to(st.resolve()):
                missing.append({'source':src.relative_to(st).as_posix(),'module':'outside_staging'})
                continue
            count+=1
            variants=(target,Path(str(target)+'.ts'),Path(str(target)+'.tsx'),Path(str(target)+'.d.ts'),Path(str(target)+'.json'),target/'index.ts',target/'index.tsx',target.with_suffix('.ts') if target.suffix in ('.js','.mjs','.cjs') else target)
            if not any(p.is_file() for p in variants):
                missing.append({'source':src.relative_to(st).as_posix(),'module':module if re.fullmatch(r'[.a-zA-Z0-9_/@-]+',module) else 'redacted'})
    if missing:raise q.ProbeFailure('staged_relative_import_missing',missing=missing[:30],total=len(missing))
    return count

def compiler_facts(output,st,phase):
    facts=[]
    for line in output.splitlines():
        match=re.match(r'^(.+?)\((\d+),(\d+)\): error (TS\d+): (.*)$',line.strip())
        if not match:continue
        path,line_no,col,code,message=match.groups()
        record={'code':code,'line':int(line_no),'column':int(col)}
        try:
            src=(HERE/Path(path)).resolve().relative_to(st.resolve()).as_posix()
            if re.fullmatch(r'[a-zA-Z0-9_./@-]+',src):record['source']=src
        except (ValueError,OSError):pass
        if code=='TS2307':
            m=re.match(r"Cannot find module '([^']+)'",message)
            if m and re.fullmatch(r'[a-zA-Z0-9_./@-]+',m.group(1)):record['module']=m.group(1)
        facts.append(record)
    return {'phase':phase,'codes':sorted(set(re.findall(r'TS\d{4}',output))),'diagnostics':facts[:30],'diagnostic_count':len(facts)}

def core_tests(core,strip=False):
    args=[q.node(),*(['--experimental-strip-types','--experimental-require-module'] if strip else []),'--test',str(HERE/'test_protocol.cjs')]
    env={**q.clean_env(),'OPS4B_CORE':str(core)}
    r=subprocess.run(args,cwd=HERE,env=env,capture_output=True,encoding='utf8',errors='replace',timeout=60)
    t=r.stdout+r.stderr
    # Node versions use either TAP "# tests N" or spec reporter "ℹ tests N".
    require(r.returncode==0 and re.search(r'(?:#|ℹ) tests 41\b',t) and re.search(r'(?:#|ℹ) pass 41\b',t) and re.search(r'(?:#|ℹ) fail 0\b',t),'protocol test failure')
    return 41

def authority_tests(core,strip=False):
    args=[q.node(),*(['--experimental-strip-types','--experimental-require-module'] if strip else []),str(HERE/'test_authority.cjs'),str(core),str(HERE/'authority.cjs')]
    z=subprocess.run(args,cwd=HERE,env=q.clean_env(),capture_output=True,timeout=30)
    require(z.returncode==0 and b'OPS4B_AUTHORITY_TESTS 8' in z.stdout,'authority transport integration failed')
    return 8

def build(st):
    api=st/'apps/api'
    res=subprocess.run([q.node(),'-p','require("node:module").createRequire(process.argv[1]).resolve("typescript/bin/tsc")',str(api/'package.json')],cwd=HERE,env=q.clean_env(),capture_output=True,text=True,timeout=30)
    require(res.returncode==0,'installed TypeScript unavailable')
    compiler=res.stdout.strip()
    for phase,args in (('runtime_build',['-p',str(api/'tsconfig.stage.json')]),('full_typecheck',['-p',str(api/'tsconfig.typecheck.json')])):
        x=subprocess.run([q.node(),compiler,'--pretty','false',*args],cwd=HERE,env=q.clean_env(),capture_output=True,text=True,timeout=180)
        if x.returncode:raise q.ProbeFailure('typescript_compile_failed',exit_code=x.returncode,**compiler_facts(x.stdout+'\n'+x.stderr,st,phase))
    require(all((api/'dist'/f'protected-{p}.js').is_file() for p in ('api','worker','migrate')),'protected entrypoints missing')
    return {'build':True,'typecheck':True}

def loader(st):
    dist=st/'apps/api/dist'
    def run(flags):
        return subprocess.run([q.node(),*flags,str(HERE/'graph.cjs'),str(dist)],cwd=HERE,env=q.clean_env(),capture_output=True,timeout=40)
    x=run([]);flags=[]
    if x.returncode and b'ERR_REQUIRE_ESM' in x.stderr:flags=['--experimental-require-module'];x=run(flags)
    if x.returncode or b'OPS4B_GRAPH_OK' not in x.stdout:raise q.ProbeFailure('module_graph_failure',child=q.log_facts(x.stdout+x.stderr))
    return flags

def with_private(path,content):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf8') as stream:stream.write(content)

def observed_events(log):
    result=[]
    for line in log.splitlines():
        try:d=json.loads(line)
        except ValueError:continue
        if isinstance(d,dict) and d.get('event') in ('orgo.protected.denied','orgo.protected.probe_ok','orgo.protected.launch','orgo.protected.maintenance_consumed','orgo.protected.maintenance_complete','orgo.api.ready'):
            stage=d.get('stage')
            result.append((d['event'],stage if stage in ('configuration','logical','sql','recheck','runtime','launch','maintenance','api','worker','migrate','seed') else None))
    return result

class Batch(q.Native):
    def __init__(self,pg,st,w,flags,paths):
        super().__init__(pg,st,w,flags);self.st=st;self.paths=paths;self.registry=w/'registry.json';self.ready=w/'authority.json';self.entries={};self.phase='maintenance';self.current={};self.approved={};self.credentials={};self.policy=hashlib.sha256((b.HERE/'ACL_SOURCE_REVIEW.sql').read_bytes()).hexdigest()
        self.instance=uuid.uuid4().hex
    def write_registry(self):
        t=self.registry.with_suffix('.new');with_private(t,json.dumps({'phase':self.phase,'entries':self.entries}))
        # Windows antivirus/reader races: retry bounded atomic replace, no partial registry.
        q.retry_cleanup(lambda:os.replace(t,self.registry))
    def start_authority(self):
        self.write_registry();self.auth,self.authlog=self.spawn([q.node(),str(HERE/'authority.cjs'),str(self.registry),str(self.ready)],q.clean_env())
        q.wait_for(lambda:self.ready.exists() or self.auth.poll() is not None,15)
        require(self.auth.poll() is None and self.ready.exists(),'authority start failed')
        self.info=json.loads(self.ready.read_text());return {'loopback':True,'per_launch_token':True,'real_witness':False}
    def make(self,purpose,mode='valid',binding=None,config=None,operation=None):
        role='fixture_'+purpose
        binding0={'audience':'orgo.protected-admission/v1','purpose':purpose,'instance':self.instance,'generation':1,'epoch':1,'role':role,'roleOid':self.pg.sql('fixture_source',f"SELECT oid FROM pg_roles WHERE rolname='{role}'").strip(),'database':'fixture_source','databaseOid':self.pg.sql('fixture_source',"SELECT oid FROM pg_database WHERE datname=current_database()").strip(),'cluster':self.cluster,'marker':self.marker,'policy':self.policy,'launch':uuid.uuid4().hex,'operation':operation or (uuid.uuid4().hex if purpose in ('migrate','seed') else '')}
        binding0.update(binding or {})
        launch=binding0['launch'];token=uuid.uuid4().hex+uuid.uuid4().hex
        cfg={'binding':binding0,'endpoint':f"http://127.0.0.1:{self.info['port']}/decision",'publicKey':self.info['publicKey'],'keyId':self.info['keyId'],'token':token,'password':self.pg.passwords[role],'port':self.pg.port}
        self.entries[launch]={'binding':binding0,'token':token,'mode':mode};self.write_registry()
        self.current[purpose]=launch
        cfg.update(config or {}); f=self.work/f'launch-{launch}.json';with_private(f,json.dumps(cfg))
        env={**q.clean_env(),'ORGO_ADMISSION_PROFILE':'protected-postgres-fixture','ORGO_PROTECTED_CONFIG':str(f),'PORT':'0','ORGO_BIND_HOST':'127.0.0.1','ORGO_KOALI_FAILURE_DIAGNOSTICS':'1','PRISMA_HIDE_UPDATE_MESSAGE':'1','CHECKPOINT_DISABLE':'1','TSX_TSCONFIG_PATH':str(self.api/'tsconfig.json'),'TSX_DISABLE_CACHE':'1'}
        self.credentials[purpose]=env
        return env
    def env(self,purpose):return self.make(purpose)
    def mode(self,x):
        for purpose,l in self.current.items():
            if purpose in ('api','worker'):self.entries[l]['mode']=x
        self.write_registry()
    def entry_args(self,purpose):
        return [q.node(),*self.loader_flags,str(self.api/'dist'/f'protected-{purpose}.js')]
    def one(self,args,env,timeout=60):
        return b.run_owned(self,args,env,timeout)
    def probe(self,purpose):
        code,log=self.one([q.node(),*self.loader_flags,str(HERE/'identity_probe.cjs'),str(self.api/'dist'),purpose],self.make(purpose))
        require(code==0 and ('orgo.protected.probe_ok',purpose) in observed_events(log) and 'OPS4B_IDENTITY_OK' in log,'positive probe failed')
        q.wait_for(lambda:self.writers()==0,10)
        return {'purpose':purpose,'positive_probe':True}
    def negative(self,purpose,mode='valid',binding=None,config=None,env_adjust=None,direct=False,expected=None,allow_probe=False):
        env=self.make(purpose,mode,binding,config)
        if env_adjust:env_adjust(env)
        before=self.hb()
        args=[q.node(),*self.loader_flags,str(self.api/'dist'/('main.js' if purpose=='api' else 'worker.js'))] if direct else self.entry_args(purpose)
        code,log=self.one(args,env,50);events=observed_events(log)
        if not code or not any(e=='orgo.protected.denied' and (expected is None or s==expected) for e,s in events) or any(e=='orgo.api.ready' or (e=='orgo.protected.probe_ok' and not allow_probe) for e,s in events):
            raise q.ProbeFailure('causal_denial_missing',mode=mode,purpose=purpose,exit_code=code,protected_events=events,child=q.log_facts(log.encode()))
        q.wait_for(lambda:self.writers()==0,10);require(before==self.hb(),'denied launch wrote heartbeat')
        return {'exit_code':code,'causal_refusal':True,'events':events,'heartbeat_unchanged':True,'sessions_after':0}
    def maintenance(self,purpose,operation,mode='valid'):
        env=self.make(purpose,mode,operation=operation)
        if purpose=='seed':
            env.update(ORGO_ADMIN_PASSWORD='fixture-'+uuid.uuid4().hex,ORGO_ORGANIZATION='fixture-a',ORGO_ADMIN_EMAIL='seed-owner@example.test',ORGO_ORGANIZATION_NAME='Fixture A')
            # Existing supervisor confines actual tsx child without injecting loader preload.
            args=[q.node(),*self.loader_flags,str(b.HERE/'driver.cjs'),'--import',self.paths['tsx'],str(self.api/'prisma/protected-seed.ts')]
        else:args=self.entry_args('migrate')
        code,log=self.one(args,env,150);ev=observed_events(log)
        return code,ev,q.log_facts(log.encode())
    def maintenance_success(self,purpose,operation):
        code,ev,facts=self.maintenance(purpose,operation)
        if code or ev.count(('orgo.protected.maintenance_consumed',purpose))!=1 or ev.count(('orgo.protected.maintenance_complete',purpose))!=1:raise q.ProbeFailure('maintenance_failed',purpose=purpose,exit_code=code,events=ev,child=facts)
        return {'purpose':purpose,'consumed':True,'completed':True}
    def maintenance_replay(self,purpose,operation):
        code,ev,facts=self.maintenance(purpose,operation)
        require(code!=0 and ('orgo.protected.denied','logical') in ev and not any(e=='orgo.protected.maintenance_consumed' for e,s in ev),'maintenance replay not refused')
        return {'purpose':purpose,'replay_refused':True}
    def direct_seed(self):
        env=self.make('seed')
        code,log=self.one([q.node(),*self.loader_flags,str(b.HERE/'driver.cjs'),'--import',self.paths['tsx'],str(self.api/'prisma/seed.ts')],env,60)
        require(code!=0 and 'OPS10C4B_SEED_DIRECT_DENIED' in log,'direct protected seed refusal absent')
        return True

def maintenance_scope(pg):
    require(pg.sql('fixture_source',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_api','fixture_worker') AND rolcanlogin").strip()=='0','maintenance writers open')
    require(pg.sql('fixture_source',"SELECT count(*) FROM pg_stat_activity WHERE usename IN ('fixture_api','fixture_worker')").strip()=='0','maintenance writers connected')
    return True

def native(r,root,st,w):
    check=lambda k,fn:q.check(r,k,fn)
    with q.dependency_links(root/'Orgo/Orgo',st,r):
        n=q.Native.__new__(q.Native);n.children=[];n.child_logs=[];n.counter=0
        try:
            check('prisma_reviewed_pair',lambda:b.prisma_check(n,root/'Orgo/Orgo'));paths=b.resolve(n,st)
            check('architecture',lambda:require(subprocess.run([q.node(),str(st/'scripts/check-architecture.mjs')],cwd=HERE,env=q.clean_env(),capture_output=True,timeout=30).returncode==0,'architecture check failed'))
            check('build_and_typecheck',lambda:build(st));flags=check('module_graph',lambda:loader(st))
            check('protocol_tests_compiled',lambda:core_tests(st/'apps/api/dist/orgo/platform/protected-protocol.js'))
            check('authority_transport_tests',lambda:authority_tests(st/'apps/api/dist/orgo/platform/protected-protocol.js'))
            with a.ComposePG(w,r) as pg:
                r['postgres']=pg.versions
                check('auth_configuration',pg.auth_configuration);check('provision_closed',pg.provision);check('scram_verifiers',pg.scram_verifiers)
                pg.mark('fixture_source')
                # Only the one reviewed metadata function, not predefined administrative roles.
                pg.sql('fixture_source','REVOKE EXECUTE ON FUNCTION pg_catalog.pg_control_system() FROM PUBLIC; GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO fixture_migrate,fixture_seed,fixture_api,fixture_worker;')
                x=Batch(pg,st,w,flags,paths)
                try:
                    check('authority',x.start_authority)
                    check('maintenance_writers_closed',lambda:maintenance_scope(pg))
                    pg.open('fixture_migrate');op=uuid.uuid4().hex
                    check('protected_migrate',lambda:x.maintenance_success('migrate',op))
                    h=check('migration_history',lambda:pg.history_expected(st))
                    check('migration_replay_refused',lambda:x.maintenance_replay('migrate',op))
                    # New explicit approval, not an automatic retry.
                    check('migration_idempotence_new_approval',lambda:x.maintenance_success('migrate',uuid.uuid4().hex))
                    check('migration_history_unchanged',lambda:require(pg.history()==h,'history changed'))
                    check('catalog',lambda:pg.catalog('fixture_source','fixture_migrate'))
                    check('acl',lambda:pg.policy('fixture_source',b.WRITERS,'fixture_backup'))
                    check('future_objects_closed',pg.new_objects_closed)
                    check('migration_fenced',lambda:pg.fence('fixture_migrate'))
                    pg.open('fixture_seed');check('seed_fixture',lambda:pg.seed_fixture(st))
                    pwd=q.seed_http(pg);check('direct_seed_refused',x.direct_seed)
                    sop=uuid.uuid4().hex;check('protected_seed',lambda:x.maintenance_success('seed',sop))
                    check('seed_replay_refused',lambda:x.maintenance_replay('seed',sop))
                    check('seed_persisted',lambda:require(pg.sql('fixture_source',"SELECT count(*) FROM user_accounts WHERE email='seed-owner@example.test'").strip()=='1','seed absent'))
                    check('seed_fenced',lambda:pg.fence('fixture_seed'))
                    x.phase='active';x.write_registry()
                    def deny_active_maintenance():
                        code,ev,facts=x.maintenance('migrate',uuid.uuid4().hex)
                        require(code!=0 and ('orgo.protected.denied','logical') in ev and not any(e=='orgo.protected.maintenance_consumed' for e,s in ev),'active maintenance not refused')
                        return True
                    check('active_maintenance_refused',deny_active_maintenance)
                    f=c.Fixture(pg);f.instance=uuid.UUID(hex=x.instance)
                    try:
                        check('install_scoped_fencer',lambda:a.install_fence(pg,f))
                        pg.open('fixture_backup','fixture_control','fixture_api','fixture_worker')
                        check('control_boundary',lambda:a.boundary(pg,f));check('credential_separation',pg.credential_separation)
                        check('positive_api_probe',lambda:x.probe('api'));check('positive_worker_probe',lambda:x.probe('worker'))
                        # Native negatives use causal events, not just nonzero exit. Independent per case.
                        cases=[('absent_mode',dict(env_adjust=lambda e:e.pop('ORGO_ADMISSION_PROFILE'),expected='configuration')),
                            ('missing_config',dict(env_adjust=lambda e:e.pop('ORGO_PROTECTED_CONFIG'),expected='configuration')),
                            ('wrong_launcher_purpose',dict(binding={'purpose':'worker'},expected='configuration')),
                            ('legacy_mode',dict(env_adjust=lambda e:e.update(ORGO_ADMISSION_PROFILE='fixture-10b2'),expected='configuration')),
                            ('production_mode',dict(env_adjust=lambda e:e.update(ORGO_ADMISSION_PROFILE='protected-postgres'),expected='configuration')),
                            ('inherited_url',dict(env_adjust=lambda e:e.update(DATABASE_URL='postgresql://invalid'),expected='configuration')),
                            ('wrong_token',dict(config={'token':'0'*64},expected='logical')),
                            ('swapped_secret',dict(config={'password':pg.passwords['fixture_worker']},expected='sql')),
                            ('wrong_marker',dict(binding={'marker':'ops09-'+'0'*32},expected='sql')),
                            ('wrong_database_oid',dict(binding={'databaseOid':'1'},expected='sql')),
                            ('wrong_role_oid',dict(binding={'roleOid':'1'},expected='sql')),
                            ('wrong_cluster',dict(binding={'cluster':'1'*16},expected='sql')),
                            ('direct_api',dict(direct=True,expected='runtime')),
                            ('direct_worker',dict(direct=True,expected='runtime'))]
                        for name,kw in cases:
                            check('deny_'+name,lambda kw=kw,name=name:x.negative('worker' if name=='direct_worker' else 'api',**kw))
                        for mode in ('forged','expired','future','pending','unfenced','unconsumed','wrong_generation','wrong_key','wrong_policy','wrong_launch','wrong_purpose','quarantine','oversized','malformed','redirect','timeout','closed','after_first','replay'):
                            check('deny_'+mode,lambda mode=mode:x.negative('api',mode=mode,expected='recheck' if mode in ('after_first','replay') else 'logical'))
                        check('deny_worker_before_runtime',lambda:x.negative('worker',mode='before_runtime',expected='runtime',allow_probe=True))
                        check('deny_api_before_listen',lambda:x.negative('api',mode='before_listen',expected='runtime',allow_probe=True))
                        check('direct_migrate_under_api_refused',lambda:b.direct_migrate_refusal(x,[q.node(),str(b.HERE/'driver.cjs'),paths['cli'],'migrate','deploy','--schema',str(x.api/'prisma/schema.prisma')],pg.env('fixture_api',st)))
                        check('actual_api_start',x.start_api);check('owner_http',lambda:x.owner_http(pwd));check('api_role_session',lambda:require(x.count("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND usename='fixture_api'")>0,'API role session absent'));check('actual_worker_start_and_outbox',x.start_worker)
                        check('runtime_loss_and_latch',x.loss)
                        # No runtime access after application closes, but a direct SQL login with exposed credentials still works until independently fenced.
                        check('known_raw_sql_boundary',lambda:require(pg.val('fixture_api','SELECT current_user')=='fixture_api','raw SQL boundary not observed'))
                        # Stop already-latched API, then use the same held-transaction
                        # proof as 10C4A (exactly one pre-existing session per role).
                        x.stop(x.ap);x.aplog.finish()
                        q.wait_for(lambda:x.writers()==0,10)
                        display=lambda:f.admin("SELECT display_name FROM public.organizations WHERE slug='fixture-a'")
                        before_name=display()
                        check('api_held_transaction',lambda:a.hold(pg,f,'fixture_api'))
                        check('api_scoped_close',lambda:f.close_role('fixture_api'));check('api_scoped_finish',lambda:f.finish_role('fixture_api'))
                        check('api_rollback',lambda:require(display()==before_name,'API uncommitted data persisted'))
                        check('worker_held_transaction',lambda:a.hold(pg,f,'fixture_worker'))
                        check('worker_scoped_close',lambda:f.close_role('fixture_worker'));check('worker_scoped_finish',lambda:f.finish_role('fixture_worker'))
                        check('worker_rollback',lambda:require(display()==before_name,'Worker uncommitted data persisted'))
                        check('fence_audit',f.audit)
                        check('restart_api_frozen',lambda:x.negative('api',mode='closed',expected='logical'))
                        check('restart_worker_frozen',lambda:x.negative('worker',mode='closed',expected='logical'))
                        check('control_fenced',lambda:pg.fence('fixture_control'))
                    finally:check('fixture_fence_clients_cleanup',f.cleanup)
                    check('source_no_other_clients',lambda:pg.no_other_clients('fixture_source'))
                    check('history_still_unchanged',lambda:require(pg.history()==h,'history changed'))
                    # Reuse the already qualified selective archive/restore. No activation.
                    before=check('source_snapshot',lambda:a.business_snapshot(pg,'fixture_source'))
                    archive=check('scoped_read_only_dump',lambda:a.scoped_backup(pg))
                    plan=check('restore_archive_schema_plan',lambda:a.inspect_restore_archive(pg,archive))
                    check('restore_target_closed',lambda:a.restore_scoped_target(pg,plan,r))
                    check('restore_equal',lambda:require(a.business_snapshot(pg,'fixture_restore')==before,'restore differs'))
                    check('source_unchanged',lambda:require(a.business_snapshot(pg,'fixture_source')==before,'source changed'))
                    check('target_no_authority',lambda:require(pg.sql('fixture_restore',"SELECT count(*) FROM pg_namespace WHERE nspname='fence_guard'").strip()=='0','authority imported'))
                    check('backup_fenced',lambda:pg.fence('fixture_backup'))
                finally:check('protected_children_cleanup',x.close)
        finally:
            try:check('child_cleanup',n.close)
            finally:
                if r['checks'].get('protected_children_cleanup',{}).get('verdict')=='FAIL':r['checks']['child_cleanup']={'verdict':'FAIL','error':{'reason':'protected child cleanup failed'}}

def harness_tests():
    x=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_batch'],cwd=HERE,env=q.clean_env(),capture_output=True,text=True,timeout=90)
    m=re.search(r'Ran (\d+) tests? in ',x.stderr+x.stdout)
    require(x.returncode==0 and m and int(m.group(1))==15,'batch harness tests failed')
    return 15

def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10c4b2/1','revision':'R2','status':'BLOCKED_OR_INCOMPLETE','started_at':utc(),'checks':{},'full_gates':{f'R10C4B-{i:02d}':'NOT_RUN_FULL_OWNER_SCOPE' for i in range(1,13)},'owner_full_gates':{f'{g}-{i:02d}':'NOT_RUN' for g,n in [('R09B',9),('R10B',10),('R10C',12)] for i in range(1,n+1)},'limits':['fixture host processes and local Compose DB, not containerized API/Worker or real protected deployment','test authority/read-only identity and one-shot operation in memory; no physical witness, TLS, durable consumption, or validated real credential isolation','fixed fixture role names and same-user host credential files; raw SQL/direct CLI possible if a role secret is exposed; wide DML','no strict COMMIT bound or automatic fence on controller death; independent scoped fencing is invoked by harness; no graceful drain','legacy full PGlite non-regression and code adoption not included; production disabled; no external providers or target activation']}
    start=time.monotonic();verified=False;check=lambda k,fn:q.check(r,k,fn)
    try:
        check('pack_integrity',pack);check('base10c4a_integrity',a.pack);check('base10c3_integrity',c.pack);check('base10c2_integrity',b.pack)
        check('owner_pins_before',lambda:owners(args.workspace));verified=True
        check('base10c2_harness',b.harness);check('base10c3_harness',c.checks_harness);check('base10c4a_harness',a.tests);check('batch_harness',harness_tests)
        check('compose_template',lambda:a.template_check(a.TEMPLATE));r['node_runtime']=q.node_runtime_facts()
        with q.stage_directory(r) as w:
            st=w/'staged';check('stage',lambda:stage(args.workspace,st))
            if args.preflight:
                check('protocol_tests_source',lambda:core_tests(st/'apps/api/src/orgo/platform/protected-protocol.ts',True))
                check('authority_transport_tests',lambda:authority_tests(st/'apps/api/src/orgo/platform/protected-protocol.ts',True))
                r['status']='PROTECTED_STARTUP_BATCH_PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                check('docker_cli',lambda:require(shutil.which('docker'),'Docker CLI absent'))
                native(r,args.workspace,st,w);r['status']='PROTECTED_STARTUP_BATCH_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except Exception as e:r['status']='BLOCKED_OR_INCOMPLETE';r['error']=q.error_facts(e)
    finally:
        if verified:
            try:check('owner_pins_after',lambda:owners(args.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        if any(v.get('verdict')=='FAIL' for v in r['checks'].values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=args.out/('Kristal_Operations_Lot10C4B2_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return 1 if r['status']=='BLOCKED_OR_INCOMPLETE' else 0
if __name__=='__main__':raise SystemExit(main())
