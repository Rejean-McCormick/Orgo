"""Isolated original/candidate native PGlite comparison, no owner writes."""
from __future__ import annotations
import contextlib,json,os,re,shutil,socket,subprocess,time,uuid
from pathlib import Path
from install import HERE,PREFIX,BEFORE,r2,q,require,sha,target
b=r2.b
def stage(root,st,candidate):
    if candidate:result=r2.stage(root,st)
    else:
        count=0
        for rel,h in BEFORE.items():
            if not rel.startswith(PREFIX):continue
            path=rel.removeprefix(PREFIX)
            if not(path.startswith(('apps/api/src/','apps/api/prisma/','apps/api/test/')) or path in r2.STAGE_EXTRA):continue
            dst=st/path;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(target(root,rel),dst);require(sha(dst)==h,'stage hash mismatch');count+=1
        api=st/'apps/api';shutil.copyfile(b.HERE/'resolve.mjs',api/'resolve.mjs')
        (api/'tsconfig.stage.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'rootDir':'src','outDir':'dist','sourceMap':False,'noEmitOnError':True},'include':['src/**/*.ts'],'exclude':['test','prisma','dist']}))
        (api/'tsconfig.typecheck.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'noEmit':True},'include':['src/**/*.ts','test/**/*.ts','prisma/*.ts']}))
        result={'copied':count,'relative_imports_checked':r2.relative_graph(st)}
    shutil.copyfile(HERE/'pglite_fixture.mjs',st/'scripts/pglite_fixture.mjs')
    return result
def static(root):
    values={}
    for candidate in (False,True):
        sub={'checks':{}}
        with q.stage_directory(sub) as w:values['candidate' if candidate else 'original']=stage(root,w/'staged',candidate)
    values['protocol']=r2.core_tests(r2.HERE/'overlay/apps/api/src/orgo/platform/protected-protocol.ts',True)
    values['authority']=r2.authority_tests(r2.HERE/'overlay/apps/api/src/orgo/platform/protected-protocol.ts',True)
    return values
def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def env(st):
    return {**q.clean_env(),'TSX_TSCONFIG_PATH':str(st/'apps/api/tsconfig.json'),'TSX_DISABLE_CACHE':'1','ORGO_TEST_ENGINE':'pglite','ORGO_BIND_HOST':'127.0.0.1','ORGO_KOALI_FAILURE_DIAGNOSTICS':'1','PRISMA_HIDE_UPDATE_MESSAGE':'1','CHECKPOINT_DISABLE':'1'}
def compile_all(n,st,candidate):
    api=st/'apps/api'
    code,output=b.run_owned(n,[q.node(),'-p','require("node:module").createRequire(process.argv[1]).resolve("typescript/bin/tsc")',str(api/'package.json')],env(st),30)
    compiler=output.strip();require(code==0 and Path(compiler).is_file(),'installed TypeScript unavailable')
    for phase,config in [('runtime_build','tsconfig.stage.json'),('full_typecheck','tsconfig.typecheck.json')]:
        code,out=b.run_owned(n,[q.node(),compiler,'--pretty','false','-p',str(api/config)],env(st),180)
        if code:raise q.ProbeFailure('typescript_compile_failed',exit_code=code,**r2.compiler_facts(out,st,phase))
    names=['main','worker']+(['protected-api','protected-worker','protected-migrate'] if candidate else [])
    require(all((api/'dist'/f'{name}.js').is_file() for name in names),'compiled entrypoints missing')
    return {'runtime_build':True,'full_typecheck':True}
def graph(n,st,candidate):
    dist=st/'apps/api/dist';flags=[]
    args=[str(HERE/'legacy_graph.cjs'),str(dist),'candidate' if candidate else 'original']
    code,out=b.run_owned(n,[q.node(),*args],env(st),40)
    if code and 'ERR_REQUIRE_ESM' in out:
        flags=['--experimental-require-module'];code,out=b.run_owned(n,[q.node(),*flags,*args],env(st),40)
    if code or 'OPS4B3_GRAPH_OK' not in out:raise q.ProbeFailure('module_graph_failure',child=q.log_facts(out.encode()))
    return flags
def tap_summary(out):
    counts={}
    for k in ('tests','pass','fail','cancelled','skipped','todo'):
        m=re.findall(r'^# '+k+r' (\d+)\s*$',out,re.M);require(len(m)==1,'TAP summary missing');counts[k]=int(m[0])
    require(counts['tests']==counts['pass']+counts['fail']+counts['cancelled']+counts['skipped']+counts['todo'],'TAP totals inconsistent')
    require(counts['fail']==counts['cancelled']==counts['todo']==0,'test failures')
    skips=re.findall(r'^ok \d+ - (.+?) # SKIP(?: (.*))?\s*$',out,re.M)
    require(len(skips)==counts['skipped'],'skip proof missing')
    require(all(name=='native workers skip locked rows on independent connections' and reason=='PGlite multiplexes connections; native PostgreSQL CI covers simultaneous locks' for name,reason in skips),'unexpected skipped test')
    return counts
def driver(n,st,paths,flags,mode,source,environment,timeout):
    args=[q.node(),*flags,str(HERE/'legacy_driver.cjs'),mode,paths['tsx'],str(source),str(st/'apps/api')]
    code,out=b.run_owned(n,args,environment,timeout)
    if code or re.findall(r'^OPS4B3_DRIVER_EXIT (\d+)\s*$',out,re.M)!=['0']:raise q.ProbeFailure('legacy_driver_failed',file=source.name,exit_code=code,child=q.log_facts(out.encode()))
    return out
def suite(n,st,paths,flags,kind,environment,checks):
    files=sorted((st/'apps/api/test'/kind).glob('*.test.ts'));expect=(9,35,0) if kind=='unit' else (2,38,1)
    require(len(files)==expect[0],'test inventory mismatch')
    sums={k:0 for k in ('tests','pass','fail','cancelled','skipped','todo')}
    for p in files:
        d=q.check(checks,kind+'/'+p.name,lambda:tap_summary(driver(n,st,paths,flags,'test',p,environment,180 if kind=='integration' else 90)))
        for k,v in d.items():sums[k]+=v
    require(sums['tests']==expect[1] and sums['skipped']==expect[2] and sums['pass']==expect[1]-expect[2],'test totals mismatch')
    return sums
class Fixture:
    def __init__(self,n,st,w,flags):
        self.n=n;self.st=st;self.control=w;w.mkdir();self.flags=flags;self.marker=uuid.uuid4().hex;self.port=port()
        self.environment={**env(st),'DATABASE_URL':f'postgresql://postgres:postgres@127.0.0.1:{self.port}/postgres?connection_limit=1&pgbouncer=true'}
    def start(self):
        self.p,self.log=self.n.spawn([q.node(),*self.flags,str(self.st/'scripts/pglite_fixture.mjs'),str(self.st),str(self.control),str(self.port),self.marker],env(self.st))
        q.wait_for(lambda:(self.control/'ready.json').exists() or self.p.poll() is not None,60)
        require(self.p.poll() is None,'PGlite fixture exited')
        def parse_ready():
            try:return json.loads((self.control/'ready.json').read_text())
            except (ValueError,OSError):return None
        data=q.wait_for(parse_ready,5);require(data=={'marker':self.marker,'migrations':2,'prisma':True},'PGlite identity proof mismatch')
        return {'migrations':2,'prisma_identity':True,'in_memory':True}
    def snapshot(self):
        request=self.control/'snapshot.request';result=self.control/'snapshot.json'
        request.touch(exist_ok=False)
        q.wait_for(lambda:result.exists() or self.p.poll() is not None,15);require(self.p.poll() is None,'PGlite fixture exited')
        # writeFile creates the file before completion: retry bounded JSON reads.
        def parse():
            try:return json.loads(result.read_text())
            except (ValueError,OSError):return None
        data=q.wait_for(parse,5);result.unlink();return data
    def close(self):
        require(self.p.poll() is None,'PGlite fixture exited before stop')
        (self.control/'stop').touch(exist_ok=False);self.p.wait(30);self.n.stop(self.p);self.log.finish()
        require(self.p.returncode==0 and 'OPS4B3_PGLITE_CLOSED' in self.log.read_text(),'PGlite closure proof absent')
        return True
def runtime(n,st,flags,fixture):
    api=st/'apps/api';pnum=port()
    ap,al=n.spawn([q.node(),*flags,str(api/'dist/main.js')],{**fixture.environment,'PORT':str(pnum)})
    q.wait_for(lambda:'"event":"orgo.api.ready"' in al.read_text() or ap.poll() is not None,60)
    require(ap.poll() is None,'legacy API exited')
    for path in ('/health/live','/health/ready'):
        status,_=q.http(pnum,'GET',path);require(status==200,'legacy API health failure')
    wp,wl=n.spawn([q.node(),*flags,str(api/'dist/worker.js')],fixture.environment)
    end=time.monotonic()+40
    while time.monotonic()<end:
        require(wp.poll() is None and ap.poll() is None,'legacy runtime exited')
        if fixture.snapshot()['heartbeat']>0:break
        time.sleep(.4)
    else:raise ValueError('legacy worker heartbeat missing')
    for proc,log in [(wp,wl),(ap,al)]:n.stop(proc);log.finish()
    return {'api_live':200,'api_ready':200,'worker_heartbeat':True}
def run(root,candidate,parent):
    key='candidate' if candidate else 'original';r={'checks':{}};parent[key]=r
    check=lambda k,fn:q.check(r,k,fn)
    with q.stage_directory(r) as w:
        st=w/'staged';check('stage',lambda:stage(root,st,candidate))
        with q.dependency_links(root/PREFIX.rstrip('/'),st,r):
            n=q.Native.__new__(q.Native);n.children=[];n.child_logs=[];n.counter=0
            try:
                check('prisma_reviewed_pair',lambda:b.prisma_check(n,root/PREFIX.rstrip('/')));paths=b.resolve(n,st)
                check('architecture',lambda:b.must(n,[q.node(),str(st/'scripts/check-architecture.mjs')],env(st),60) is not None)
                check('compile',lambda:compile_all(n,st,candidate));flags=check('graph',lambda:graph(n,st,candidate))
                if candidate:
                    check('protocol',lambda:r2.core_tests(st/'apps/api/dist/orgo/platform/protected-protocol.js'))
                    check('authority',lambda:r2.authority_tests(st/'apps/api/dist/orgo/platform/protected-protocol.js'))
                check('unit_suite',lambda:suite(n,st,paths,flags,'unit',env(st),r))
                f=Fixture(n,st,w/'integration',flags);check('integration_fixture',f.start)
                check('integration_suite',lambda:suite(n,st,paths,flags,'integration',f.environment,r));check('integration_fixture_closed',f.close)
                f=Fixture(n,st,w/'runtime',flags);check('runtime_fixture',f.start)
                check('legacy_seed',lambda:driver(n,st,paths,flags,'seed',st/'apps/api/prisma/seed.ts',{**f.environment,'ORGO_ADMIN_PASSWORD':'fixture-'+uuid.uuid4().hex,'ORGO_ORGANIZATION':'fixture-legacy-adopt','ORGO_ADMIN_EMAIL':'fixture-seed@example.test'},120) is not None)
                check('seed_verified',lambda:require(f.snapshot()['seed']==1,'legacy seed data missing'))
                check('runtime',lambda:runtime(n,st,flags,f));check('runtime_fixture_closed',f.close)
            finally:
                active=__import__('sys').exc_info()[1]
                try:check('child_cleanup',n.close)
                except Exception:
                    if active is None:raise
    require(all(v['verdict']=='PASS' for v in r['checks'].values()),'regression check failed')
    return {'variant':key,'checks':len(r['checks']),'unit':35,'integration_pass':37,'historical_skip':1}
