"""Lot 10D: signed cooperative drain + emergency fence + legacy regression."""
from __future__ import annotations
import argparse,ast,hashlib,json,os,re,shutil,subprocess,sys,time,uuid,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'base10c4b3'))
import install as adopted
import regression as legacy
import native_d
r2,q,b,a,c=adopted.r2,adopted.q,adopted.r2.b,adopted.r2.a,adopted.r2.c
require,sha,utc=r2.require,adopted.sha,r2.utc
PINS=adopted.AFTER;PREFIX='Orgo/Orgo/'
OVERLAY=json.loads((HERE/'overlay.json').read_text())
PROOF=HERE/'preuves/Kristal_Operations_Lot10C4B3_Result_c6ce8af0d569.zip'
PROOF_SHA='a685467eefc4da3c579bdb66fc14a126a875d602b853963d8359365836405a80'
for file in (HERE/'qualify.py',HERE/'native_d.py'):
    for n in ast.walk(ast.parse(file.read_text(encoding='utf8'))):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='require' and len(n.args)==2 and isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str):q.SAFE_MESSAGES.add(n.args[1].value)

def pack():return adopted.verify_manifest(HERE)
def prior():
    require(sha(PROOF)==PROOF_SHA,'10C4B3 evidence hash differs')
    with zipfile.ZipFile(PROOF) as z:
        require(z.testzip() is None,'10C4B3 evidence corrupt');r=json.loads(z.read('report.json'))
    require(r['status']=='FIXTURE_CODE_ADOPTION_PASS_PRODUCTION_BLOCKED' and r['final_state']=='ADOPTED','10C4B3 adoption not qualified')
    require(r['checks']['adoption']['evidence']==539 and len(r['checks'])==10 and len(r['original']['checks'])==28 and len(r['candidate']['checks'])==30,'10C4B3 evidence scope')
    require(all(v['verdict']=='PASS' for checks in (r['checks'],r['original']['checks'],r['candidate']['checks']) for v in checks.values()),'10C4B3 check not passed')
    require(r['owner_full_gates']=='NOT_RUN_FULL_OWNER_SCOPE','10C4B3 owner scope differs')
    return {'checks':68,'pins':539,'state':'ADOPTED'}
def plan():
    require(len(PINS)==539 and len(OVERLAY)==8,'overlay inventory mismatch')
    count=0
    for k,v in OVERLAY.items():
        require(re.fullmatch(r'apps/api/src/[a-zA-Z0-9_./-]+\.ts',k) and v['old']==PINS.get(PREFIX+k),'overlay baseline differs')
        require(sha(adopted.target(HERE/'overlay',k))==v['new'],'overlay hash differs')
        count+=v['old'] is None
    require(count==1 and set(OVERLAY)=={p.relative_to(HERE/'overlay').as_posix() for p in (HERE/'overlay').rglob('*') if p.is_file()},'overlay file count mismatch')
    return {'modified':7,'new':1,'owners_unchanged':539}
def owners(root):
    return adopted.verify_state(root,PINS)
def stage(root,st,candidate=True):
    count=0
    for rel,h in PINS.items():
        if not rel.startswith(PREFIX):continue
        path=rel.removeprefix(PREFIX)
        if not(path.startswith(('apps/api/src/','apps/api/prisma/','apps/api/test/')) or path in r2.STAGE_EXTRA):continue
        dest=st/path;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(adopted.target(root,rel),dest);require(sha(dest)==h,'staged owner hash mismatch');count+=1
    if candidate:
        for rel,d in OVERLAY.items():
            t=st/rel;require((not t.exists()) if d['old'] is None else t.is_file() and sha(t)==d['old'],'overlay baseline mismatch')
            t.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/'overlay'/rel,t);require(sha(t)==d['new'],'overlay candidate mismatch')
    api=st/'apps/api';shutil.copyfile(b.HERE/'resolve.mjs',api/'resolve.mjs')
    (api/'tsconfig.stage.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'rootDir':'src','outDir':'dist','sourceMap':False,'noEmitOnError':True},'include':['src/**/*.ts'],'exclude':['test','prisma','dist']}))
    (api/'tsconfig.typecheck.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'noEmit':True},'include':['src/**/*.ts','test/**/*.ts','prisma/*.ts']}))
    shutil.copyfile(adopted.HERE/'pglite_fixture.mjs',st/'scripts/pglite_fixture.mjs')
    graph=r2.relative_graph(st)
    paths=sorted((api/'prisma/migrations').glob('*/migration.sql'));require(len(paths)==2 and b.catalog_from_sql(paths)==b.CAT,'migration catalog differs')
    return {'copied':count,'modified':7 if candidate else 0,'new':1 if candidate else 0,'relative_imports_checked':graph,'migration_catalog_preserved':True}
def drain_tests(st,compiled=False):
    platform=st/'apps/api'/('dist' if compiled else 'src')/'orgo/platform';ext='.js' if compiled else '.ts'
    args=[q.node(),*([] if compiled else ['--experimental-strip-types','--experimental-require-module']),str(HERE/'test_drain.cjs'),str(platform/('drain'+ext)),str(platform/('protected-protocol'+ext))]
    x=subprocess.run(args,cwd=HERE,env=q.clean_env(),capture_output=True,encoding='utf8',errors='replace',timeout=60);t=x.stdout+x.stderr
    require(x.returncode==0 and re.search(r'(?:#|ℹ) tests 24\b',t) and re.search(r'(?:#|ℹ) pass 24\b',t) and re.search(r'(?:#|ℹ) fail 0\b',t),'drain unit tests failed')
    return 24
def drain_transport(st,compiled=False):
    core=st/'apps/api'/('dist' if compiled else 'src')/'orgo/platform'/('protected-protocol.js' if compiled else 'protected-protocol.ts')
    args=[q.node(),*([] if compiled else ['--experimental-strip-types','--experimental-require-module']),str(HERE/'test_drain_transport.cjs'),str(core),str(r2.HERE/'authority.cjs')]
    x=subprocess.run(args,cwd=HERE,env=q.clean_env(),capture_output=True,timeout=40)
    require(x.returncode==0 and b'OPS10D_TRANSPORT_TESTS 5' in x.stdout,'drain transport tests failed')
    return 5
def tests():
    x=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_native_d'],cwd=HERE,env=q.clean_env(),capture_output=True,text=True,timeout=60)
    m=re.search(r'Ran (\d+) tests? in ',x.stderr+x.stdout);require(x.returncode==0 and m and int(m.group(1))==13,'native drain harness failed')
    return 13
def native(r,root,st,w):
    ck=lambda k,fn:q.check(r,k,fn)
    with q.dependency_links(root/PREFIX.rstrip('/'),st,r):
        n=q.Native.__new__(q.Native);n.children=[];n.child_logs=[];n.counter=0
        try:
            ck('prisma_reviewed_pair',lambda:b.prisma_check(n,root/PREFIX.rstrip('/')))
            paths=b.resolve(n,st)
            ck('architecture',lambda:b.must(n,[q.node(),str(st/'scripts/check-architecture.mjs')],q.clean_env(),60) is not None)
            ck('compile_and_typecheck',lambda:r2.build(st));flags=ck('module_graph',lambda:r2.loader(st))
            ck('protocol_tests_compiled',lambda:r2.core_tests(st/'apps/api/dist/orgo/platform/protected-protocol.js'))
            ck('authority_transport_tests',lambda:r2.authority_tests(st/'apps/api/dist/orgo/platform/protected-protocol.js'))
            ck('drain_tests_compiled',lambda:drain_tests(st,True));ck('drain_transport_compiled',lambda:drain_transport(st,True))
            for name,graceful in [('graceful',True),('emergency',False)]:
                sub={'checks':{}};r[name]=sub
                try:ck(name+'_native',lambda:native_d.run_scenario(sub,st,w/name,flags,paths,r2,graceful))
                finally:
                    if any(sub['checks'].get(k,{}).get('verdict')=='FAIL' for k in ('protected_children_cleanup','held_clients_cleanup','compose_cleanup')):
                        r['checks']['child_cleanup']={'verdict':'FAIL','error':{'reason':'native scenario child cleanup failed'}}
        finally:
            active=sys.exc_info()[1]
            try:
                prior=r['checks'].get('child_cleanup',{}).get('verdict')=='FAIL'
                ck('compiler_children_cleanup',n.close)
                if prior:r['checks']['child_cleanup']={'verdict':'FAIL','error':{'reason':'native scenario child cleanup failed'}}
                else:r['checks']['child_cleanup']={'verdict':'PASS'}
            except Exception:
                r['checks']['child_cleanup']={'verdict':'FAIL','error':{'reason':'compiler child cleanup failed'}}
                if active is None:raise
def legacy_candidate(root,r):
    # The historical runner and test sources remain unmodified. Only stage is
    # redirected to this lot's exact reviewed 539+overlay copy.
    prev=legacy.stage;legacy.stage=stage
    try:return legacy.run(root,True,r)
    finally:legacy.stage=prev
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10d/1','status':'BLOCKED_OR_INCOMPLETE','started_at':utc(),'checks':{},'full_gates':{f'R10D-{i:02d}':'NOT_RUN_FULL_OWNER_SCOPE' for i in range(1,11)},'owner_full_gates':'NOT_RUN_FULL_OWNER_SCOPE','limits':['test-only protected profile and ephemeral authority','cooperative local counters, not a durable external witness or full transaction/side effect barrier','emergency fencing does not confer checkpoint eligibility','real external provider effects disabled; outstanding claims deliberately not reset','no guarantee for arbitrary SQL or untracked asynchronous work, no real deployment or adoption','25s local drain budget is an experimental monotonic limit, not a guaranteed wall-clock fence','no Kristal archive construction in this lot; native frozen dump/closed restore only']}
    ck=lambda k,fn:q.check(r,k,fn);start=time.monotonic();verified=False
    try:
        ck('pack_integrity',pack);ck('base10c4b3_integrity',lambda:adopted.verify_manifest(adopted.HERE));ck('base10c4b2_integrity',r2.pack)
        ck('prior_adoption_evidence',prior);ck('overlay_plan',plan)
        ck('owner_pins_before',lambda:owners(args.workspace));verified=True
        ck('harness_tests',tests);r['node_runtime']=q.node_runtime_facts()
        with q.stage_directory(r) as w:
            st=w/'staged';ck('stage',lambda:stage(args.workspace,st));platform=st/'apps/api/src/orgo/platform'
            ck('protocol_tests_source',lambda:r2.core_tests(platform/'protected-protocol.ts',True))
            ck('authority_tests_source',lambda:r2.authority_tests(platform/'protected-protocol.ts',True))
            ck('drain_tests_source',lambda:drain_tests(st));ck('drain_transport_source',lambda:drain_transport(st))
            if args.preflight:r['status']='DRAIN_FENCING_PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                ck('docker_cli',lambda:require(shutil.which('docker'),'Docker CLI absent'))
                native(r,args.workspace,st,w)
        if not args.preflight:
            ck('legacy_pglite_regression',lambda:legacy_candidate(args.workspace,r));r['status']='DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except (Exception,KeyboardInterrupt) as e:r['status']='BLOCKED_OR_INCOMPLETE';r['error']=q.error_facts(e)
    finally:
        if verified:
            try:ck('owner_pins_after',lambda:owners(args.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        groups=[r['checks']]+[r[k]['checks'] for k in ('graceful','emergency','candidate') if k in r]
        if any(v.get('verdict')=='FAIL' for g in groups for v in g.values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc()
        dest=args.out/('Kristal_Operations_Lot10D_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return 1 if r['status']=='BLOCKED_OR_INCOMPLETE' else 0
if __name__=='__main__':raise SystemExit(main())
