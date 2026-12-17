"""10B-2 isolated staged owner startup candidate. Never install into owner repositories."""
from __future__ import annotations
import argparse, contextlib, functools, hashlib, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error, uuid, zipfile
from pathlib import Path
from native_helpers import read,sha,safe
from role_fixture_10a import RolePG, stage as stage_sql
from lot09 import runtime_pins,prisma_preflight,child_env
from codec import require
from pg_fixture import utc
HERE=Path(__file__).resolve().parent
PINS=read(HERE/'pins_10b2.json');OVERLAY=read(HERE/'overlay.json')
ENV_KEYS={'PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','TMPDIR','HOME','USERPROFILE','LOCALAPPDATA','APPDATA','SYSTEMDRIVE','HOMEDRIVE','HOMEPATH','LANG','LC_ALL'}
def clean_env():return {**{k:v for k,v in os.environ.items() if k.upper() in ENV_KEYS},'NO_PROXY':'*','PYTHONDONTWRITEBYTECODE':'1','NODE_ENV':'test'}
def pins(root):
    bad=[k for k,h in PINS.items() if not safe(root/k) or sha(root/k)!=h]
    require(len(PINS)==517,'reference inventory mismatch');require(not bad,'source drift: '+', '.join(bad));runtime_pins(root/'Orgo/Orgo')
    for k,v in OVERLAY.items():
        q=root/'Orgo/Orgo'/k
        require((not q.exists()) if v['old'] is None else safe(q) and sha(q)==v['old'],'overlay baseline changed: '+k)
    return {'verified':len(PINS),'runtime':len(read(HERE/'runtime-pins.json'))}
def pack_pins():
    p=read(HERE/'pack_pins.json');require(all(safe(HERE/k) and sha(HERE/k)==v for k,v in p.items()),'pack drift');return len(p)
# Report only fixed labels, numeric status and allowlisted error metadata.
SAFE_MESSAGES = {'API exited before ready','API port invalid','health not ready','fixture observation timeout','worker exited before heartbeat','worker session absent','local notification not delivered','owner login failed','own tenant task unavailable','cross tenant request accepted','HTTP owner mutation failed','owner HTTP mutation not persisted','autologin not denied','fixture authority not ready','authority port invalid','startup not refused before normal init','denied startup wrote heartbeat','ready still open','liveness unavailable','body parser bypass or login admitted','ingress admitted','operational read admitted','worker did not report admission failure','heartbeat continued after worker exit','closed API reopened','expected direct SQL boundary limitation not observed','child cleanup incomplete','container cleanup incomplete','dependency junction failed','installed dependencies absent','fixture identity probe failed'}
class ProbeFailure(RuntimeError):
    def __init__(self,label,**facts):super().__init__(label);self.facts={'reason':label,**facts}

def error_facts(e):
    d={'kind':type(e).__name__}
    if str(e) in SAFE_MESSAGES:d['reason']=str(e)
    if isinstance(e,ProbeFailure):d.update(e.facts)
    if isinstance(e,OSError):
        for k in ('errno','winerror'):
            if isinstance(getattr(e,k,None),int):d[k]=getattr(e,k)
    return d

def available_pipe_chunk(peek, read, pause=time.sleep):
    """Single-reader byte pipe: zero available is idle, not EOF."""
    while True:
        available=peek()
        if available is None:return b''  # broken write end, after drain
        if type(available) is not int or available<0:raise RuntimeError('invalid pipe availability')
        if available==0:
            pause(.01);continue
        chunk=read(min(available,8192))
        if not chunk:raise RuntimeError('pipe ended despite available bytes')
        return chunk


def native_pipe_chunk(read):
    """ReadFile byte-pipe semantics: broken pipe is EOF, zero-write is not."""
    while True:
        success, data, code = read()
        if success:
            if data:return data
            continue
        if code==109:return b''
        # Win32 failure metadata only; do not include output or local paths.
        error=OSError('native pipe read failed');error.winerror=code
        raise error


def pipe_reader(pipe):
    if os.name!='nt':return lambda:pipe.read1(8192)
    # Single blocking Win32 read; no PeekNamedPipe or CRT read. The reader
    # thread owns the handle and remains bounded by the existing finish gate.
    import ctypes, msvcrt
    from ctypes import wintypes
    read_api=ctypes.WinDLL('kernel32',use_last_error=True).ReadFile
    read_api.argtypes=[wintypes.HANDLE,wintypes.LPVOID,wintypes.DWORD,
                       ctypes.POINTER(wintypes.DWORD),wintypes.LPVOID]
    read_api.restype=wintypes.BOOL
    handle=msvcrt.get_osfhandle(pipe.fileno())
    buffer=ctypes.create_string_buffer(8192)
    def read():
        count=wintypes.DWORD()
        ok=read_api(handle,buffer,len(buffer),ctypes.byref(count),None)
        if not ok:return False,b'',ctypes.get_last_error()
        return True,buffer.raw[:count.value],0
    return lambda:native_pipe_chunk(read)


class PipeCapture:
    """Drain a child pipe continuously; retain only a bounded in-memory tail.

    The reader owns and closes the read handle. No temporary child log is opened
    or inherited. A stuck reader or failed read is a cleanup failure, not PASS.
    """
    LIMIT=131072
    def __init__(self,pipe):
        self.pipe=pipe;self.lock=threading.Lock();self.tail=bytearray();self.total=0;self.error=None;self.eof=False
        self.thread=threading.Thread(target=self._read,name='ops10b2-pipe-reader',daemon=True)
        self.thread.start()
    def _read(self):
        try:
            with self.pipe as pipe:
                read_chunk=pipe_reader(pipe)
                while True:
                    chunk=read_chunk()
                    if not chunk:
                        self.eof=True;break
                    with self.lock:
                        self.total+=len(chunk);self.tail.extend(chunk)
                        if len(self.tail)>self.LIMIT:del self.tail[:-self.LIMIT]
        except Exception as e:self.error=error_facts(e)
    def snapshot(self):
        with self.lock:return self.total,bytes(self.tail)
    def read_text(self,encoding='utf8',errors='replace'):
        return self.snapshot()[1].decode(encoding,errors)
    def finish(self,timeout=10):
        self.thread.join(timeout)
        if self.thread.is_alive() or not self.eof or self.error is not None or not self.pipe.closed:
            raise ProbeFailure('child_pipe_cleanup_incomplete',reader_alive=self.thread.is_alive(),eof=self.eof,pipe_closed=self.pipe.closed,reader_error=self.error)


def log_facts(path):
    # Raw subprocess output is never exported. Only a closed event/stage vocabulary.
    events=[]; codes=set(); stages=[]; failures=[]
    allowed_events={'orgo.api.ready','orgo.admission.probe_ok','orgo.worker.tick_failed','orgo.health.database_failed','http.failure','orgo.fixture.startup_stage','orgo.fixture.startup_failure','orgo.fixture.diagnostic'}
    allowed_stages={'api_create','api_created','api_listen','api_listening','admission_config','admission_signed','admission_url','admission_sql','admission_sql_ok','admission_recheck','database_identity','database_identity_mismatch','nest_create','nest_init','nest_initialized','worker_context','worker_context_ready','api_failure','worker_failure','boot_enter','boot_profile_ok','boot_profile_invalid','boot_runtime_resolved','boot_runtime_resolve_failed','boot_prisma_resolved','boot_prisma_resolve_failed','boot_uncaught','boot_exit','driver_enter','driver_import_ok','driver_returned','driver_rejected','graph_bootstrap_ok','graph_worker_ok','graph_platform_ok','graph_ok','graph_bootstrap_failed','graph_worker_failed','graph_platform_failed'}
    try:
        if isinstance(path,PipeCapture):
            size,tail=path.snapshot();raw=tail.decode('utf8','replace')
        elif isinstance(path,bytes): size=len(path); raw=path[-131072:].decode('utf8','replace')
        else:
            with path.open('rb') as f:
                size=path.stat().st_size;f.seek(max(0,size-131072));raw=f.read(131072).decode('utf8','replace')
    except OSError as e:return {'log_read_error':error_facts(e)}
    for line in raw.splitlines():
        try:d=json.loads(line)
        except ValueError:continue
        if not isinstance(d,dict) or not isinstance(d.get('event'),str) or d.get('event') not in allowed_events:continue
        events.append(d['event'])
        if isinstance(d.get('stage'),str) and d.get('stage') in allowed_stages:stages.append(d['stage'])
        kind=d.get('failure_kind')
        if kind in ('AdmissionDenied','PrismaClientKnownRequestError','PrismaClientUnknownRequestError','PrismaClientInitializationError','PrismaClientRustPanicError','PrismaClientValidationError','TypeError','SyntaxError','ReferenceError','RangeError','Error','DomainError','ServiceUnavailableException','unknown'):failures.append(kind)
        for key,pattern in (('prisma_code',r'P[0-9]{4}'),('sqlstate',r'[0-9A-Z]{5}'),('transport_code',r'ECONNRESET|ECONNREFUSED|ETIMEDOUT|EPIPE|MODULE_NOT_FOUND|ERR_MODULE_NOT_FOUND|ERR_REQUIRE_ESM|ERR_REQUIRE_ASYNC_MODULE|ERR_DLOPEN_FAILED|ERR_INVALID_ARG_TYPE|ERR_INVALID_PACKAGE_CONFIG|ERR_UNKNOWN_FILE_EXTENSION|EACCES|EPERM|ENOENT|EADDRINUSE')):
            val=d.get(key)
            if isinstance(val,str) and re.fullmatch(pattern,val):codes.add(val)
    for pattern in (r'\bP[0-9]{4}\b',r'\b(?:EADDRINUSE|EACCES|EPERM|ENOENT|ERR_MODULE_NOT_FOUND|MODULE_NOT_FOUND|ERR_REQUIRE_ESM|ERR_REQUIRE_ASYNC_MODULE|ERR_DLOPEN_FAILED|ERR_INVALID_ARG_TYPE|ERR_INVALID_PACKAGE_CONFIG|ERR_UNKNOWN_FILE_EXTENSION|ECONNREFUSED|ECONNRESET|ETIMEDOUT)\b'):
        codes.update(re.findall(pattern,raw))
    categories=[label for pattern,label in [(r'Cannot find (?:module|package)','module_resolution'),(r'ERR_DLOPEN_FAILED|not a valid Win32 application','native_library_load'),(r'SyntaxError','syntax'),(r'ReferenceError','reference'),(r'ERR_REQUIRE_ESM','module_format'),(r'PrismaClientInitializationError','prisma_initialization')] if re.search(pattern,raw)]
    return {'captured_bytes':size,'categories':categories,'events':events[-30:],'stages':stages[-30:],'failure_kinds':failures[-20:],'codes':sorted(codes)[:30],'api_startup_failed_marker':'Orgo API startup failed' in raw,'worker_startup_failed_marker':'Orgo worker startup failed' in raw}

def check(r,k,fn):
    print(k,flush=True)
    try:
        val=fn();r['checks'][k]={'verdict':'PASS','evidence':val};return val
    except Exception as e:
        r['checks'][k]={'verdict':'FAIL','error':error_facts(e)};raise

def stage(root,dest):
    owner=root/'Orgo/Orgo'; expected=read(HERE/'runtime-pins.json')
    for k,h in expected.items():
        q=dest/k;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(owner/k,q);require(sha(q)==h,'stage baseline mismatch: '+k)
    stage_sql(root,dest)
    for k,v in OVERLAY.items():
        q=dest/k;require((not q.exists()) if v['old'] is None else sha(q)==v['old'],'overlay stage mismatch: '+k)
        q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/'overlay'/k,q);require(sha(q)==v['new'],'overlay copy mismatch: '+k)
    actual={q.relative_to(dest).as_posix() for q in (dest/'apps/api/src').rglob('*') if q.is_file()}
    require(actual=={k for k in set(expected)|set(OVERLAY) if k.startswith('apps/api/src/')},'staged source inventory mismatch')
    (dest/'apps/api/tsconfig.stage.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'rootDir':'src','outDir':'dist','sourceMap':False,'noEmitOnError':True},'include':['src/**/*.ts'],'exclude':['test','prisma','dist']}),encoding='utf8')
    return {'baseline':len(expected),'overlay':len(OVERLAY),'native_sql_and_backup':3,'runtime_files':len(actual)}

@contextlib.contextmanager
def dependency_links(owner,dest,r):
    links=[]
    try:
        for rel in ('node_modules','apps/node_modules','apps/api/node_modules'):
            src=owner/rel;link=dest/rel
            if not src.is_dir():continue
            link.parent.mkdir(parents=True,exist_ok=True)
            if os.name=='nt':
                # Directory junction for already installed owner dependencies. Never run npm/generate.
                x=subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(link),str(src)],env=clean_env(),capture_output=True,timeout=30)
                require(x.returncode==0,'dependency junction failed')
            else:link.symlink_to(src,target_is_directory=True)
            links.append(link)
        require(links,'installed dependencies absent');yield len(links)
    finally:
        active=sys.exc_info()[1]
        errors=[]
        for link in reversed(links):
            try:
                retry_cleanup(lambda: os.rmdir(link) if os.name=='nt' else link.unlink())
            except OSError as e:errors.append(error_facts(e))
        r['checks']['dependency_links_cleanup']={'verdict':'FAIL' if errors else 'PASS','evidence':{'count':len(links),'errors':errors}}
        if errors and active is None:raise ProbeFailure('dependency_links_cleanup_failed')

def retry_cleanup(fn):
    for attempt in range(12):
        try:return fn()
        except OSError:
            if attempt==11:raise
            time.sleep(min(2,.25*(attempt+1)))

@contextlib.contextmanager
def stage_directory(r):
    w=Path(tempfile.mkdtemp(prefix='ops10b2-'))
    try:yield w
    finally:
        active=sys.exc_info()[1]
        try:
            # Do not recurse into a staging tree with an unremoved dependency link or live child.
            if r['checks'].get('child_cleanup',{}).get('verdict')=='FAIL':
                raise ProbeFailure('staging_retained_due_to_child_cleanup')
            if r['checks'].get('dependency_links_cleanup',{}).get('verdict')=='FAIL' or any(os.path.lexists(w/'staged'/rel) for rel in ('node_modules','apps/node_modules','apps/api/node_modules')):
                raise ProbeFailure('staging_retained_due_to_link_cleanup')
            def remove():
                def record_failure(func,path,error):
                    rel=Path(path).relative_to(w)
                    category='staging_root' if not rel.parts else 'staged_runtime' if rel.parts[0]=='staged' else 'child_log' if re.fullmatch(r'child-\d+\.txt',rel.name) else 'fixture_control' if rel.name in ('authority.mode','authority.ready') else 'other_fixture_file'
                    subtree=next((label for prefix,label in [('staged/apps/api/dist','compiled_api'),('staged/apps/api/src','source_api'),('staged/apps/api','api_directory'),('staged/apps','apps_directory'),('staged','staging_directory')] if rel.as_posix()==prefix or rel.as_posix().startswith(prefix+'/')),None)
                    r['cleanup_last_failure']={'category':category,'subtree':subtree,'operation':func.__name__ if func.__name__ in ('unlink','rmdir','open','scandir','lstat') else 'other','error':error_facts(error)}
                    raise error
                if w.exists():shutil.rmtree(w,onexc=record_failure)
            retry_cleanup(remove)
            require(not os.path.lexists(w),'staging cleanup incomplete')
            r.pop('cleanup_last_failure',None)
            r['checks']['staging_cleanup']={'verdict':'PASS'}
        except Exception as e:
            r['checks']['staging_cleanup']={'verdict':'FAIL','error':error_facts(e),'retained':w.exists()}
            if w.exists():print('Dossier temporaire conserve (ne pas supprimer de force): '+str(w),flush=True)
            if active is None:raise
@contextlib.contextmanager
def fixture_container(w,r):
    # Docker CLI does not need a cwd inside the disposable tree.
    pg=RolePG('postgres:16',HERE)
    try:
        pg.__enter__()
        yield pg
    finally:
        active=sys.exc_info()[1]
        try:
            pg.close()
            require(pg.cid is None,'container cleanup incomplete')
            r['checks']['container_removed']={'verdict':'PASS'}
        except Exception as e:
            r['checks']['container_removed']={'verdict':'FAIL','error':error_facts(e)}
            if active is None:raise

def diagnostic_tests():
    from diagnostic_runner import validate_report
    expected=read(HERE/'diagnostic_inventory.json')
    require(len(expected)==76 and len(set(expected))==76,'diagnostic inventory mismatch')
    try:
        x=subprocess.run([sys.executable,'-B',str(HERE/'diagnostic_runner.py')],cwd=HERE,env=clean_env(),capture_output=True,encoding='utf8',errors='replace',timeout=90)
    except subprocess.TimeoutExpired as e:
        raise ProbeFailure('diagnostic_runner_timeout',timeout_seconds=90) from e
    try:
        facts=validate_report(json.loads(x.stdout),expected)
    except (ValueError,TypeError,KeyError,AttributeError) as e:
        raise ProbeFailure('diagnostic_runner_invalid_report',exit_code=x.returncode,stdout_chars=len(x.stdout),stderr_chars=len(x.stderr)) from e
    facts['exit_code']=x.returncode
    if x.returncode!=0 or facts['passed']!=len(expected) or facts['executed']!=len(expected) or facts['unexpected']!=0:
        raise ProbeFailure('diagnostic_tests_failed',**facts)
    return facts
def node_identity(exe):
    # Static, pinned program. Do not export the raw path or PID.
    p=subprocess.Popen([exe,str(HERE/'diagnostic_fixtures/identity.cjs')],cwd=HERE,env=clean_env(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True)
    try:out,err=p.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        p.kill();p.wait(10);p.stdout.close();p.stderr.close();raise ProbeFailure('node_identity_timeout')
    require(p.returncode==0,'Node identity failed')
    d=json.loads(out);require(type(d['pid']) is int and d['pid']>0 and isinstance(d['execPath'],str) and re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',d['version']),'Node identity invalid')
    path=Path(d['execPath']);require(path.is_absolute() and path.is_file(),'Node executable missing')
    if os.name=='nt':require(path.suffix.lower()=='.exe','Node executable kind invalid')
    return str(path),d['version'],d['pid']==p.pid

@functools.lru_cache(maxsize=1)
def resolve_node():
    launcher=shutil.which('node');require(launcher,'Node absent')
    path,version,launcher_pid_matches=node_identity(launcher)
    direct,version2,direct_pid_matches=node_identity(path)
    require(os.path.samefile(path,direct) and version==version2 and direct_pid_matches,'direct Node process identity mismatch')
    suffix=Path(launcher).suffix.lower()
    return direct,{'version':version,'executable_kind':Path(direct).suffix.lower() if os.name=='nt' else 'other','launcher_kind':suffix if suffix in ('.exe','.cmd','.bat') else 'other','launcher_pid_matches':launcher_pid_matches,'direct_pid_matches':direct_pid_matches,'launcher_is_direct_file':os.path.samefile(launcher,direct)}

def node():return resolve_node()[0]
def node_runtime_facts():return dict(resolve_node()[1])


def build(dest):
    api=(dest/'apps/api').resolve();env=clean_env()
    # Resolve from the staged package, not from the process working directory.
    x=subprocess.run([node(),'-p','require("node:module").createRequire(process.argv[1]).resolve("typescript/bin/tsc")',str(api/'package.json')],cwd=HERE,env=env,capture_output=True,text=True,timeout=30)
    require(x.returncode==0,'TypeScript dependency absent');compiler=x.stdout.strip()
    x=subprocess.run([node(),compiler,'-p',str(api/'tsconfig.stage.json')],cwd=HERE,env=env,capture_output=True,encoding='utf8',errors='replace',timeout=180)
    if x.returncode:raise RuntimeError('TypeScript build failed: '+','.join(sorted(set(re.findall(r'TS\d{4}',x.stdout+x.stderr)))))
    require((api/'dist/main.js').is_file() and (api/'dist/worker.js').is_file(),'entrypoint build missing')
    for rel in ('boot_probe.cjs','probe_driver.cjs','loader_graph.cjs'):
        shutil.copyfile(HERE/rel,api/rel);require(sha(api/rel)==sha(HERE/rel),'diagnostic driver copy mismatch')
    return {'compiler':'installed owner TypeScript','entrypoints':2,'diagnostic_drivers':3,'stable_child_cwd':True}

def graph_probe(api,flags=(),base_flags=()):
    # Only import the actual compiled graph, with a clean environment and no DB URL.
    # base_flags is used solely by synthetic tests to reproduce older Node behavior.
    api=api.resolve()
    x=subprocess.run([node(),*base_flags,*flags,str(api/'loader_graph.cjs')],cwd=HERE,env={**clean_env(),'ORGO_ADMISSION_PROFILE':'fixture-10b2'},capture_output=True,timeout=40)
    facts=log_facts(x.stdout+b'\n'+x.stderr)
    ok=x.returncode==0 and all(k in facts['stages'] for k in ('boot_profile_ok','graph_bootstrap_ok','graph_worker_ok','graph_platform_ok','graph_ok','boot_exit')) and not facts['failure_kinds']
    return {'ok':ok,'exit_code':x.returncode,'child':facts}

def select_loader(api,base_flags=()):
    # No arbitrary retry, loader shim, dependency install, or alternate source entrypoint.
    x=subprocess.run([node(),'--version'],cwd=HERE,env=clean_env(),capture_output=True,timeout=10)
    ver=x.stdout.decode('ascii','replace').strip()
    require(x.returncode==0 and re.fullmatch(r'v(2[2-9]|[3-9][0-9])\.\d+\.\d+',ver),'Node >=22 required')
    initial=graph_probe(api,base_flags=base_flags)
    report={'node_version':ver,'default_graph':initial,'flags':[]}
    if initial['ok']:return report
    if 'ERR_REQUIRE_ESM' not in initial['child'].get('codes',[]):
        raise ProbeFailure('compiled_module_graph_failed',**report)
    flags=['--experimental-require-module']
    retried=graph_probe(api,flags,base_flags)
    report['explicit_require_esm_graph']=retried
    if not retried['ok']:raise ProbeFailure('compiled_module_graph_failed',**report)
    report['flags']=flags
    return report

def core_tests(core):
    env=clean_env();env['OPS10B2_CORE']=str(core)
    x=subprocess.run([node(),'--test',str(HERE/'test_admission.cjs'),str(HERE/'test_transport.cjs')],env=env,capture_output=True,encoding='utf8',errors='replace',timeout=45)
    require(x.returncode==0 and re.search(r'^# tests 33\s*$',x.stdout,re.M) and re.search(r'^# pass 33\s*$',x.stdout,re.M) and re.search(r'^# fail 0\s*$',x.stdout,re.M) and re.search(r'^# skipped 0\s*$',x.stdout,re.M),'core tests failed or incomplete')
    return {'passed':33,'failed':0,'skipped':0}

def preflight_core(dest,types):
    compiler=shutil.which('tsc');require(compiler,'standalone tsc absent');source=dest/'apps/api/src/orgo/platform/admission.ts';out=dest/'standalone'
    args=[compiler,str(source),'--target','ES2022','--module','commonjs','--strict','--skipLibCheck','--types','node','--outDir',str(out)]
    if types:args+=['--typeRoots',str(types)]
    x=subprocess.run(args,env=clean_env(),capture_output=True,timeout=60);require(x.returncode==0,'standalone core typecheck failed')
    return core_tests(out/'admission.js')

def wait_for(fn,seconds=30):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        v=fn()
        if v:return v
        time.sleep(.2)
    raise RuntimeError('fixture observation timeout')

def http(port,method,path,body=None,token=None,key=None,raw=None):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    if key:headers['Idempotency-Key']=key
    data=raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=data,headers=headers,method=method)
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def decode(res,status):
        try:return status,json.loads(res.read(1000000))
        except (ValueError,UnicodeError) as e:raise ProbeFailure('http_invalid_json',http_status=status,reason='http_invalid_json') from e
    try:
        with op.open(req,timeout=15) as res:return decode(res,res.status)
    except urllib.error.HTTPError as e:
        with e:return decode(e,e.code)

def seed_http(pg):
    # Remove prior fixture's intentionally invalid process and outbox data; no provider effects.
    pg.sql('fixture_source','DELETE FROM outbox_messages; DELETE FROM durable_processes;')
    password='fixture-'+uuid.uuid4().hex; salt=uuid.uuid4().hex
    digest=hashlib.scrypt(password.encode(),salt=salt.encode(),n=16384,r=8,p=1,dklen=64).hex();stored=f'scrypt:{salt}:{digest}'
    perm=str(uuid.uuid4());sql=[f"INSERT INTO permissions(id,code,description,updated_at) VALUES ('{perm}','*','Fixture only',now());"]
    for i,letter in enumerate('ab',1):
        org=f'00000000-0000-4000-8000-{i:04d}00000001';u,role,rp,assignment=[str(uuid.uuid4()) for _ in range(4)]
        sql += [f"INSERT INTO user_accounts(id,organization_id,email,display_name,password_hash,auth_provider,status,updated_at) VALUES ('{u}','{org}','{letter}@example.test','Fixture','{stored}','local','active',now());",f"INSERT INTO roles(id,organization_id,code,display_name,description,is_system_role,updated_at) VALUES ('{role}','{org}','fixture-admin','Fixture','Fixture',true,now());",f"INSERT INTO role_permissions(id,role_id,permission_id,granted_at,updated_at) VALUES ('{rp}','{role}','{perm}',now(),now());",f"INSERT INTO user_role_assignments(id,user_id,role_id,scope_type,assigned_at,updated_at) VALUES ('{assignment}','{u}','{role}','global',now(),now());"]
    pg.sql('fixture_source','BEGIN;'+''.join(sql)+'COMMIT;')
    return password

class Native:
    def __init__(self,pg,stage,work,loader_flags=()):self.loader_flags=tuple(loader_flags);self.pg=pg;self.api=(stage/'apps/api').resolve();self.work=work;self.children=[];self.child_logs=[];self.instance='fixture-'+uuid.uuid4().hex;self.marker='ops09-'+pg.marker;self.cluster=pg.sql('fixture_source','SELECT system_identifier::text FROM pg_control_system()').strip();self.control=work/'authority.mode';self.info=work/'authority.ready';self.counter=0
    def spawn(self,args,env):
        self.counter+=1
        # Windows Node entrypoints are held in a trusted synchronous preload
        # until their exact process handle is attached to an isolated job.
        use_job=os.name=='nt' and os.path.samefile(args[0],node())
        job=None;p=None;log=None
        if use_job:
            from win_job import WindowsJob
            job=WindowsJob()
        try:
            if use_job:
                args=[args[0],'--require',str(HERE/'diagnostic_fixtures/job_gate.cjs'),*args[1:]]
            p=subprocess.Popen(args,cwd=HERE,env=env,stdin=subprocess.PIPE if use_job else None,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,close_fds=True)
            self.children.append(p)
            if job is not None:
                p.fixture_job=job
                job.assign(p)
                require(job.counts()['active']==1,'fixture job not attached before release')
            log=PipeCapture(p.stdout);self.child_logs.append((p,log))
            if use_job:
                p.stdin.write(b'G');p.stdin.flush();p.stdin.close()
            return p,log
        except BaseException:
            # Never release the gate on assignment failure. Close stdin first;
            # if not assigned, fall back to the exact Popen root only.
            if p is not None:
                if p.stdin is not None and not p.stdin.closed:p.stdin.close()
                try:
                    if job is not None:job.close();p.fixture_job=None
                finally:
                    if p.poll() is None:p.kill()
                    p.wait(10)
                    if log is None:p.stdout.close()
            elif job is not None:job.close()
            raise
    def stop(self,p):
        job=getattr(p,'fixture_job',None)
        if job is not None:
            # Even if the root already exited, stop any remaining members of
            # this job, then demand zero active members and natural pipe EOF.
            try:p.fixture_job_result=job.stop()
            except Exception as e:
                p.fixture_job_error=error_facts(e);raise
            finally:job.close();p.fixture_job=None
        if p.poll() is None:
            p.terminate()
            try:p.wait(10)
            except subprocess.TimeoutExpired:p.kill();p.wait(10)
        return p.wait(10)
    def close(self):
        errors=[]
        for p in reversed(self.children):
            try:self.stop(p)
            except Exception as e:errors.append(error_facts(e))
        for p,log in self.child_logs:
            try:log.finish()
            except Exception as e:errors.append(error_facts(e))
        if errors or any(p.poll() is None for p in self.children):
            raise ProbeFailure('child_cleanup_incomplete',errors=errors)
        return len(self.children)
    def mode(self,x):self.control.write_text(x,encoding='ascii')
    def authority(self):
        self.mode('valid');p,log=self.spawn([node(),str(HERE/'fixture_authority.mjs'),str(self.control),str(self.info),self.instance,self.marker,self.cluster],clean_env())
        wait_for(lambda:self.info.exists() or p.poll() is not None,10);require(p.poll() is None and self.info.exists(),'fixture authority not ready');self.authority_info=read(self.info);require(0<self.authority_info['port']<65536,'authority port invalid');return {'transport':'fixture loopback Ed25519','independent_witness':False}
    def env(self,purpose):
        role='fixture_'+purpose;env=child_env(self.pg,'fixture_source',self.api.parent.parent)
        env.update(DATABASE_URL=f'postgresql://{role}:{self.pg.passwords[role]}@127.0.0.1:{self.pg.port}/fixture_source?connection_limit=2&connect_timeout=5&pool_timeout=5',PORT='0',ORGO_BIND_HOST='127.0.0.1',ORGO_KOALI_FAILURE_DIAGNOSTICS='1',ORGO_ADMISSION_PROFILE='fixture-10b2',ORGO_ADMISSION_INSTANCE=self.instance,ORGO_ADMISSION_MARKER=self.marker,ORGO_ADMISSION_CLUSTER=self.cluster,ORGO_ADMISSION_GENERATION='2',ORGO_ADMISSION_EPOCH='1',ORGO_ADMISSION_URL=f"http://127.0.0.1:{self.authority_info['port']}/decision",ORGO_ADMISSION_PUBLIC_KEY=self.authority_info['key'])
        return env
    def count(self,sql):return int(self.pg.sql('fixture_source',sql).strip())
    def writers(self):return self.count("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND usename IN ('fixture_api','fixture_worker')")
    def hb(self):return self.count('SELECT count(*) FROM worker_heartbeats')
    def entry_args(self,purpose):
        return [node(),*getattr(self,'loader_flags',()),'--require',str(self.api/'boot_probe.cjs'),str(self.api/('dist/main.js' if purpose=='api' else 'dist/worker.js'))]
    def identity_sql_probe(self):
        # Run exactly the staged candidate's identity query through psql as each role.
        text=(self.api/'src/orgo/platform/runtime-admission.ts').read_text(encoding='utf8')
        match=re.search(r'\$queryRaw<[^`]+>`([^`]+)`',text,re.S)
        require(match and '${' not in match.group(1),'identity query extraction failed')
        sql=match.group(1)
        result={}
        for purpose in ('api','worker'):
            role='fixture_'+purpose
            x=self.pg.role_sql(role,sql,ok=False)
            if x.returncode:
                codes=sorted(set(re.findall(r'\b(?:42501|42601|42883|42703|42P01|0A000|XX000)\b',x.stderr.decode('utf8','replace'))))
                raise ProbeFailure('identity_sql_query_failed',purpose=purpose,exit_code=x.returncode,sqlstates=codes)
            fields=x.stdout.decode('utf8','replace').strip().split('|')
            valid=len(fields)==7 and fields[:5]==[role,role,'fixture_source',self.marker,self.cluster] and fields[5].isdigit() and int(fields[5])//10000==16 and fields[6]=='t'
            if not valid:raise ProbeFailure('identity_sql_values_mismatch',purpose=purpose,field_count=len(fields),role_ok=len(fields)>1 and fields[:2]==[role,role],database_ok=len(fields)>2 and fields[2]=='fixture_source',marker_ok=len(fields)>3 and fields[3]==self.marker,cluster_ok=len(fields)>4 and fields[4]==self.cluster,nonprivileged=len(fields)>6 and fields[6]=='t')
            result[purpose]={'query_ok':True,'identity_matches':True,'nonprivileged':True}
        return result
    def deny(self,purpose,mode,adjust=None,direct=False):
        self.mode(mode);env=self.env(purpose)
        if adjust:adjust(env)
        before=self.hb();args=self.entry_args(purpose)
        if direct:args=[node(),*getattr(self,'loader_flags',()),str(self.api/'probe_driver.cjs'),'direct-api']
        x=subprocess.run(args,cwd=HERE,env=env,capture_output=True,timeout=45)
        facts=log_facts(x.stdout+b'\n'+x.stderr)
        stages=facts.get('stages',[]);events=facts.get('events',[])
        expected='admission_config'
        if mode=='echo-binding':expected='database_identity_mismatch'
        elif mode=='valid' and adjust and env.get('ORGO_ADMISSION_URL'):expected='admission_url'
        proven=(x.returncode!=0 and 'orgo.api.ready' not in events and 'orgo.admission.probe_ok' not in events and 'boot_profile_ok' in stages and 'boot_runtime_resolved' in stages and 'boot_prisma_resolved' in stages and expected in stages and 'orgo.fixture.startup_failure' in events and 'AdmissionDenied' in facts.get('failure_kinds',[]))
        if not proven:raise ProbeFailure('denial_not_demonstrated',purpose=purpose,mode=mode,expected_stage=expected,exit_code=x.returncode,child=facts)
        wait_for(lambda:self.writers()==0,10);require(self.hb()==before,'denied startup wrote heartbeat')
        return {'exit':x.returncode,'heartbeat_unchanged':True,'writers_after':0,'ready_event':False,'probe_ok_event':False,'expected_stage':expected,'admission_denial_proven':True,'child':facts}
    def valid_identity_probe(self,purpose='api'):
        self.mode('valid')
        x=subprocess.run([node(),*getattr(self,'loader_flags',()),str(self.api/'probe_driver.cjs'),purpose],cwd=HERE,env=self.env(purpose),capture_output=True,timeout=30)
        facts=log_facts(x.stdout+b'\n'+x.stderr)
        stages=facts.get('stages',[])
        if x.returncode or 'orgo.admission.probe_ok' not in facts.get('events',[]) or not all(k in stages for k in ('boot_profile_ok','driver_import_ok','admission_sql_ok','admission_recheck','driver_returned')):
            raise ProbeFailure('fixture identity probe failed',purpose=purpose,phase='identity_probe',exit_code=x.returncode,child=facts)
        wait_for(lambda:self.writers()==0,10)
        return {'exit_code':x.returncode,'probe_ok':True,'writers_after':0,'child':facts}
    def start_api(self):
        self.mode('valid');self.ap,self.aplog=self.spawn(self.entry_args('api'),self.env('api'))
        phase='ready_event';health={}
        def ready():
            require(self.ap.poll() is None,'API exited before ready')
            for l in self.aplog.read_text(encoding='utf8',errors='replace').splitlines():
                try:d=json.loads(l)
                except ValueError:continue
                if isinstance(d,dict) and d.get('event')=='orgo.api.ready':return d['port']
        try:
            self.port=wait_for(ready,45);require(isinstance(self.port,int) and 0<self.port<65536,'API port invalid')
            phase='health_live';health['live']=http(self.port,'GET','/health/live')[0]
            phase='health_ready';health['ready']=http(self.port,'GET','/health/ready')[0]
            require(health=={'live':200,'ready':200},'health not ready')
            return {**health,'loopback_ephemeral':True}
        except Exception as e:
            raise ProbeFailure('api_start_failed',phase=phase,health=health,exit_code=self.ap.poll(),cause=error_facts(e),child=log_facts(self.aplog)) from e
    def owner_http(self,password):
        tokens=[];ids=[]
        for i,letter in enumerate('ab',1):
            code,body=http(self.port,'POST','/api/v3/auth/login',{'organization':'fixture-'+letter,'email':letter+'@example.test','password':password});require(code in (200,201) and body['ok'] is True,'owner login failed');tokens.append(body['data']['token']);ids.append(f'00000000-0000-4000-8000-{i:04d}00000002')
        for t,tid in zip(tokens,ids):require(http(self.port,'GET','/api/v3/tasks/'+tid,token=t)[0]==200,'own tenant task unavailable')
        require(http(self.port,'GET','/api/v3/tasks/'+ids[0],token=tokens[1])[0]==404,'cross tenant request accepted')
        _,body=http(self.port,'GET','/api/v3/tasks/'+ids[0],token=tokens[0]);rev=body['data']['revision'];code,body=http(self.port,'PATCH','/api/v3/tasks/'+ids[0],{'title':'Fixture 10B2 HTTP mutation','revision':rev},token=tokens[0],key='fixture-10b2-patch');require(code==200 and body['data']['revision']==rev+1,'HTTP owner mutation failed');require(self.pg.sql('fixture_source',f"SELECT title FROM tasks WHERE id='{ids[0]}'").strip()=='Fixture 10B2 HTTP mutation','owner HTTP mutation not persisted')
        require(http(self.port,'POST','/api/v3/auth/local-auto-login',{})[0]==404,'autologin not denied');self.tokens=tokens
        return {'tenant_logins':2,'own_task_reads':2,'cross_tenant_status':404,'patch_status':code,'database_mutation_verified':True,'autologin':404}
    def start_worker(self):
        n,m=str(uuid.uuid4()),str(uuid.uuid4());org='00000000-0000-4000-8000-000100000001'
        self.pg.sql('fixture_source',f"INSERT INTO notifications(id,organization_id,channel,payload,status,queued_at,updated_at) VALUES ('{n}','{org}','in_app','{{}}','queued',now(),now()); INSERT INTO outbox_messages(id,organization_id,type,aggregate_id,payload,status,correlation_id) VALUES ('{m}','{org}','notification','{n}','{{}}','PENDING','fixture-10b2-notification');")
        before=self.hb();self.wp,self.wlog=self.spawn(self.entry_args('worker'),self.env('worker'))
        def observed():require(self.wp.poll() is None,'worker exited before heartbeat');return self.hb()>before
        wait_for(observed,40);require(self.count("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND usename='fixture_worker'")>0,'worker session absent');wait_for(lambda:self.count(f"SELECT count(*) FROM outbox_messages WHERE id='{m}' AND status='SUCCEEDED' AND attempts=1")==1,30);require(self.count(f"SELECT count(*) FROM notifications WHERE id='{n}' AND status='sent'")==1,'local notification not delivered');return {'heartbeat':True,'role_session':True,'local_notification_delivered':True,'outbox_attempts':1,'external_provider_tested':False}
    def loss(self):
        self.mode('draining');start=time.monotonic();require(http(self.port,'GET','/health/ready')[0]==503,'ready still open');require(http(self.port,'GET','/health/live')[0]==200,'liveness unavailable');require(http(self.port,'POST','/api/v3/auth/login',raw=b'{')[0]==503,'body parser bypass or login admitted');require(http(self.port,'POST','/api/v3/ingress/email',raw=b'{')[0]==503,'ingress admitted');require(http(self.port,'GET','/api/v3/tasks',token=self.tokens[0])[0]==503,'operational read admitted');
        wait_for(lambda:self.wp.poll() is not None,30);require(self.wp.returncode!=0,'worker did not report admission failure');elapsed=round(time.monotonic()-start,3)
        before=self.pg.sql('fixture_source','SELECT coalesce(max(last_seen_at)::text,\'\') FROM worker_heartbeats');time.sleep(1.2);require(self.pg.sql('fixture_source','SELECT coalesce(max(last_seen_at)::text,\'\') FROM worker_heartbeats')==before,'heartbeat continued after worker exit');
        self.mode('valid');require(http(self.port,'GET','/health/ready')[0]==503,'closed API reopened');self.mode('draining')
        return {'live':200,'ready':503,'login':503,'ingress':503,'read':503,'worker_exit':self.wp.returncode,'observed_seconds':elapsed,'heartbeat_stable_after_exit':True,'latch_refused_regrant':True}
    def fence(self):
        self.pg.sql('fixture_source',"ALTER ROLE fixture_api NOLOGIN; ALTER ROLE fixture_worker NOLOGIN; SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=current_database() AND usename IN ('fixture_api','fixture_worker') AND pid<>pg_backend_pid();")
        wait_for(lambda:self.writers()==0,15)
        self.pg.deny_connect('fixture_api');self.pg.deny_connect('fixture_worker');return {'sessions_after':0,'reconnect_denied':2,'manual_emergency_fence':True,'clean_drain':False}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));ap.add_argument('--out',type=Path,default=Path.home()/'Downloads');ap.add_argument('--preflight',action='store_true');ap.add_argument('--core-type-roots',type=Path);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10b2-startup-fixture/1','status':'BLOCKED_OR_INCOMPLETE','revision':'R11','started_at':utc(),'checks':{},'owner_gates':{f'R10B-{i:02d}':'NOT_RUN_FULL_OWNER_SCOPE' for i in range(1,11)},'limits':['fixture-only profile and mock signed responder; no independent real witness/client authentication/credential boundary','startup/HTTP/worker hooks are defense, not atomic cutoff or graceful drain; manual separate SQL fencing','no production migration/seed/deployment, no target activation, no real provider or legacy PGlite integration qualification','raw SQL and omitted profile remain possible with exposed role credentials; no production pass','read-only linked installed dependencies, not immutable supply-chain proof; no owner source installation']};start=time.monotonic();verified=False
    try:
        check(r,'pack_integrity',pack_pins);r['node_runtime']=node_runtime_facts();check(r,'diagnostic_tests',diagnostic_tests);check(r,'owner_pins_before',lambda:pins(a.workspace));verified=True
        with stage_directory(r) as w:
            st=w/'staged';check(r,'isolated_overlay',lambda:stage(a.workspace,st))
            if a.preflight:
                check(r,'core_tests',lambda:preflight_core(st,a.core_type_roots));r['status']='STARTUP_ADMISSION_PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                owner=a.workspace/'Orgo/Orgo';check(r,'prisma_514_preflight',lambda:prisma_preflight(owner))
                with dependency_links(owner,st,r) as links:
                    r['dependency_links']=links;check(r,'staged_runtime_build',lambda:build(st));check(r,'core_tests',lambda:core_tests(st/'apps/api/dist/orgo/platform/admission.js'))
                    loader=check(r,'compiled_module_graph',lambda:select_loader(st/'apps/api'))
                    with fixture_container(w,r) as pg:
                        r['postgres']=pg.versions;check(r,'fixture_roles',pg.provision);check(r,'fixture_migrations',lambda:pg.migrate(st));pg.mark('fixture_source')
                        pg.sql('fixture_source',"GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO fixture_api,fixture_worker; ALTER ROLE fixture_api SET statement_timeout='8s'; ALTER ROLE fixture_worker SET statement_timeout='8s';")
                        password=seed_http(pg);n=Native(pg,st,w,loader['flags'])
                        try:
                            check(r,'signed_fixture_responder',n.authority)
                            check(r,'identity_sql_query_both_roles',n.identity_sql_probe)
                            check(r,'valid_identity_probe',n.valid_identity_probe)
                            check(r,'valid_worker_identity_probe',lambda:n.valid_identity_probe('worker'))
                            check(r,'missing_authority_api',lambda:n.deny('api','valid',lambda e:e.pop('ORGO_ADMISSION_URL')))
                            check(r,'forged_worker',lambda:n.deny('worker','forged'))
                            check(r,'pending_api',lambda:n.deny('api','pending'))
                            check(r,'unanchored_worker',lambda:n.deny('worker','unanchored'))
                            check(r,'unfenced_api',lambda:n.deny('api','unfenced'))
                            check(r,'unconsumed_approval_worker',lambda:n.deny('worker','unconsumed'))
                            check(r,'no_sql_grant_api',lambda:n.deny('api','no-sql'))
                            check(r,'wrong_generation_api',lambda:n.deny('api','wrong-generation'))
                            check(r,'stale_worker',lambda:n.deny('worker','stale'))
                            check(r,'replay_api',lambda:n.deny('api','replay'))
                            check(r,'timeout_worker',lambda:n.deny('worker','timeout'))
                            check(r,'malformed_api',lambda:n.deny('api','malformed'))
                            check(r,'direct_create_app_refused',lambda:n.deny('api','draining',direct=True))
                            check(r,'swapped_sql_role',lambda:n.deny('api','valid',lambda e:e.update(DATABASE_URL=n.env('worker')['DATABASE_URL'])))
                            check(r,'wrong_actual_cluster',lambda:n.deny('api','echo-binding',lambda e:e.update(ORGO_ADMISSION_CLUSTER='12345678901234567890')))
                            check(r,'actual_api_start',n.start_api);check(r,'owner_http_two_tenants',lambda:n.owner_http(password));check(r,'actual_worker_local_outbox',n.start_worker);check(r,'loss_closes_admission',n.loss)
                            # Explicit observation: application admission cannot itself revoke a disclosed SQL credential.
                            require(pg.val('fixture_api','SELECT current_user')=='fixture_api','expected direct SQL boundary limitation not observed')
                            r['checks']['direct_sql_before_independent_fence']={'verdict':'OBSERVED_LIMITATION','evidence':{'sql_role_still_connects':True,'no_mutation_attempted':True}}
                            check(r,'independent_manual_fence',n.fence);n.stop(n.ap)
                            check(r,'restart_while_draining_api',lambda:n.deny('api','draining'));check(r,'restart_while_draining_worker',lambda:n.deny('worker','draining'))
                        finally:
                            active=sys.exc_info()[1]
                            try:check(r,'child_cleanup',n.close)
                            except Exception:
                                if active is None:raise
                            finally:r['child_observations']=[{'exit_code':p.poll(),'log':log_facts(log),'job':getattr(p,'fixture_job_result',None)} for p,log in n.child_logs]
                r['status']='STARTUP_ADMISSION_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except Exception as e:
        r['status']='BLOCKED_OR_INCOMPLETE';s=str(e)
        allowed=('source drift:','overlay baseline changed:','TypeScript build failed:','Prisma schema mismatch:','Prisma preflight failed:','fixture observation timeout','pack drift','core tests failed','standalone core typecheck','dependency junction failed','installed dependencies absent','Docker CLI absent')
        r['error']=error_facts(e);r['error']['detail']=s[:1800] if s.startswith(allowed) else type(e).__name__
    finally:
        if verified:
            try:check(r,'owner_pins_after',lambda:pins(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        if any(v['verdict']=='FAIL' for v in r['checks'].values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=a.out/('Kristal_Operations_Lot10B2_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return 0 if r['status'] in ('STARTUP_ADMISSION_FIXTURE_PASS_PRODUCTION_BLOCKED','STARTUP_ADMISSION_PREFLIGHT_PASS_NATIVE_NOT_RUN') else 1
if __name__=='__main__':raise SystemExit(main())
