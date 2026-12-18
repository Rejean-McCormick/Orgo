"""10C4B3: conditional adoption of the exact qualified fixture source. No deployment."""
from __future__ import annotations
import argparse, ast, importlib.util, json, os, shutil, sys, tempfile, time, uuid, zipfile
from pathlib import Path
from safe_paths import *
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('batch_r2',HERE/'base10c4b2/qualify.py')
r2=importlib.util.module_from_spec(spec);sys.modules[spec.name]=r2;spec.loader.exec_module(r2)
q=r2.q
if __name__=='__main__':sys.modules['install']=sys.modules[__name__]
for file in (HERE/'install.py',HERE/'regression.py'):
    for node in ast.walk(ast.parse(file.read_text(encoding='utf8'))):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='require' and len(node.args)==2 and isinstance(node.args[1],ast.Constant) and isinstance(node.args[1].value,str):q.SAFE_MESSAGES.add(node.args[1].value)
PREFIX='Orgo/Orgo/'
BACKUP='.koali-update/kristal-operations-10c4b3-20261216'
BEFORE=read(HERE/'pins_before.json');AFTER=read(HERE/'pins_after.json');CHANGES=read(HERE/'changes.json')
PROOF='Kristal_Operations_Lot10C4B2_Result_876b093b3206.zip'
PROOF_SHA='d0f5301c0e41607a653a779a2378ce54a0bbf27b443be0d0e26ab7a096b83ead'
def validate_plan():
    require(BEFORE==r2.PINS and len(BEFORE)==532 and len(AFTER)==539 and len(CHANGES)==16,'plan counts mismatch')
    require(len([v for v in CHANGES.values() if v['old'] is None])==7,'new files mismatch')
    predicted=dict(BEFORE);actual_sources={}
    for rel,d in CHANGES.items():
        require(d['old']==BEFORE.get(rel) and d['new']==sha(target(HERE/'after',rel)),'candidate hash mismatch')
        if d['old'] is not None:require(sha(target(HERE/'before',rel))==d['old'],'baseline payload mismatch')
        if d['kind']=='document':
            require(d['old'] and (HERE/'after'/rel).read_bytes().startswith((HERE/'before'/rel).read_bytes()),'document not append only')
        else:
            require(d['kind']=='source' and rel.startswith(PREFIX),'unexpected source')
            actual_sources[rel.removeprefix(PREFIX)]={k:d[k] for k in ('old','new')}
            require((HERE/'after'/rel).read_bytes()==(r2.HERE/'overlay'/rel.removeprefix(PREFIX)).read_bytes(),'source differs from R2')
        predicted[rel]=d['new']
    require(actual_sources==r2.OVERLAY and predicted==AFTER,'plan differs from R2')
    for folder,expected in [('before',{k for k,v in CHANGES.items() if v['old']}),('after',set(CHANGES))]:
        require({p.relative_to(HERE/folder).as_posix() for p in (HERE/folder).rglob('*') if p.is_file()}==expected,'payload inventory mismatch')
    proof=HERE/'preuves'/PROOF;require(sha(proof)==PROOF_SHA,'R2 proof mismatch')
    with zipfile.ZipFile(proof) as z:
        require(z.testzip() is None,'R2 archive invalid');r=json.loads(z.read('report.json'))
    require(r['revision']=='R2' and r['status']=='PROTECTED_STARTUP_BATCH_FIXTURE_PASS_PRODUCTION_BLOCKED' and len(r['checks'])==122 and all(v['verdict']=='PASS' for v in r['checks'].values()),'R2 evidence not successful')
    require(all(v=='NOT_RUN_FULL_OWNER_SCOPE' for v in r['full_gates'].values()),'R2 scope mismatch')
    return {'baseline':532,'final':539,'changes':16,'originals':9,'new':7,'r2_checks':122}
def ordered():return sorted(CHANGES,key=lambda k:(CHANGES[k]['kind']!='document',k))
def verify_state(root,pins):
    bad=[]
    for rel,h in pins.items():
        try:
            if sha(target(root,rel))!=h:bad.append(rel)
        except (OSError,ValueError):bad.append(rel)
    if bad:raise q.ProbeFailure('owner_pins_divergent',paths=bad)
    for rel in set(AFTER)-set(pins):
        p=target(root,rel,missing=True);require(not os.path.lexists(p),'unexpected new file')
    for subtree in ('apps/api/src/','apps/api/prisma/','apps/api/test/'):
        loc=root/PREFIX/subtree
        actual=set()
        for directory,dirs,files in os.walk(loc,followlinks=False):
            for d in dirs:clean_path(Path(directory)/d)
            for f in files:
                p=Path(directory)/f;clean_path(p);actual.add(p.relative_to(root).as_posix())
        require(actual=={p for p in pins if p.startswith(PREFIX+subtree)},'owner source inventory changed')
    return len(pins)
def state(root):
    first=next(iter(CHANGES));h=sha(target(root,first))
    if h==CHANGES[first]['old']:verify_state(root,BEFORE);return 'BASELINE'
    if h==CHANGES[first]['new']:verify_state(root,AFTER);return 'ADOPTED'
    raise ValueError('unrecognized owner state')
def backup_manifest():return {'originals':{k:d['old'] for k,d in CHANGES.items() if d['old']},'new':{k:d['new'] for k,d in CHANGES.items() if not d['old']}}
def verify_backup(root):
    dest=safe_directory(root,BACKUP)
    require(read(target(dest,'manifest.json'))==backup_manifest(),'backup manifest mismatch')
    require(all(sha(target(dest/'originals',k))==h for k,h in backup_manifest()['originals'].items()),'backup integrity mismatch')
    return 9
def backup(root):
    verify_state(root,BEFORE)
    parent=safe_directory(root,'.koali-update',create=True);dest=parent/Path(BACKUP).name
    require(not os.path.lexists(dest),'existing backup refused')
    dest.mkdir();(dest/'originals').mkdir()
    for k,h in backup_manifest()['originals'].items():
        data=target(root,k).read_bytes();require(digest(data)==h,'owner changed during backup')
        p=dest/'originals'/k;p.parent.mkdir(parents=True,exist_ok=True);write_new(p,data)
    write_new(dest/'manifest.json',json.dumps(backup_manifest(),indent=2).encode())
    return verify_backup(root)
def replace_one(root,rel,old,new,data):
    p=target(root,rel,missing=old is None)
    require((not os.path.lexists(p)) if old is None else sha(p)==old,'owner changed during operation')
    if new is None:
        p.unlink();return
    require(digest(data)==new,'replacement payload mismatch')
    fd,tmp=tempfile.mkstemp(prefix='.ops10c4b3-',dir=p.parent);t=Path(tmp)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        if old is None:os.link(t,p)
        else:
            require(sha(target(root,rel))==old,'owner changed before replace')
            os.chmod(t,p.stat().st_mode & 0o777);os.replace(t,p)
    finally:
        if t.exists():t.unlink()
def transition(root,forward):
    verify_state(root,BEFORE if forward else AFTER);verify_backup(root)
    done=[]
    dest=root/BACKUP/'originals'
    def change(rel,direction):
        x=CHANGES[rel];old=x['old'] if direction else x['new'];new=x['new'] if direction else x['old']
        data=(target(HERE/'after',rel) if direction else target(dest,rel)).read_bytes() if new else None
        replace_one(root,rel,old,new,data)
    try:
        for rel in ordered() if forward else reversed(ordered()):
            change(rel,forward);done.append(rel)
        return verify_state(root,AFTER if forward else BEFORE)
    except BaseException:
        failures=[]
        for rel in reversed(done):
            try:change(rel,not forward)
            except Exception:failures.append(rel)
        if failures:raise q.ProbeFailure('compensation_incomplete_preserve_backup',paths=failures)
        raise
def report(r,output):
    output.mkdir(parents=True,exist_ok=True)
    p=output/('Kristal_Operations_Lot10C4B3_Result_'+uuid.uuid4().hex[:12]+'.zip')
    with zipfile.ZipFile(p,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False))
    print(r['status']);print(p)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(r'C:\mycode'));p.add_argument('--output',type=Path,default=Path.home()/'Downloads')
    g=p.add_mutually_exclusive_group()
    for arg in ('preview','verify','rollback','preflight'):g.add_argument('--'+arg,action='store_true')
    args=p.parse_args();root=args.root.absolute();r={'format':'operations-lot10c4b3/1','status':'BLOCKED_OR_INCOMPLETE','checks':{},'owner_full_gates':'NOT_RUN_FULL_OWNER_SCOPE','limits':['fixture only','no production deployment','no global atomic transaction','no concurrent owner edits']};start=time.monotonic()
    ck=lambda k,f:q.check(r,k,f)
    try:
        ck('pack_integrity',lambda:verify_manifest(HERE));ck('r2_pack_integrity',r2.pack);ck('plan_and_r2_evidence',validate_plan)
        def tests():
            import subprocess
            x=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_install'],cwd=HERE,env=q.clean_env(),capture_output=True,timeout=120)
            m=re.search(rb'Ran (\d+) tests',x.stderr+x.stdout)
            require(x.returncode==0 and m and int(m.group(1))==12,'installer tests failed')
            return 12
        ck('installer_tests',tests)
        current=ck('owner_state',lambda:state(root));r['initial_state']=current
        if args.preview:
            print((HERE/'DIFF_10C4B3.patch').read_text(encoding='utf8'));r['status']='PREVIEW_ONLY'
        elif args.verify:
            require(current=='ADOPTED','not adopted');ck('backup_integrity',lambda:verify_backup(root));r['status']='ADOPTED_INTEGRITY_PASS_RUNTIME_NOT_RERUN'
        elif args.rollback:
            require(current=='ADOPTED','not adopted');ck('backup_integrity',lambda:verify_backup(root))
            if input('Restaurer les 9 originaux et retirer les 7 nouveaux fichiers? O/N: ').strip().upper()!='O':r['status']='DECLINED_NO_CHANGE'
            else:ck('rollback',lambda:transition(root,False));r['status']='ROLLBACK_PASS'
        elif current=='ADOPTED':
            ck('backup_integrity',lambda:verify_backup(root));r['status']='ADOPTED_INTEGRITY_PASS_RUNTIME_NOT_RERUN'
        else:
            import regression
            if args.preflight:
                ck('static_stage_comparison',lambda:regression.static(root));r['status']='ADOPTION_PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                require(not os.path.lexists(root/BACKUP),'existing backup refused')
                ck('baseline_regression',lambda:regression.run(root,False,r))
                ck('candidate_regression',lambda:regression.run(root,True,r))
                ck('owner_pins_before_approval',lambda:verify_state(root,BEFORE))
                print('Diff: '+str(HERE/'DIFF_10C4B3.patch'))
                if input('Adopter les 6 documents et 10 sources? Orgo et editeurs arretes. O/N: ').strip().upper()!='O':r['status']='DECLINED_NO_CHANGE'
                else:
                    ck('backup_integrity',lambda:backup(root));ck('adoption',lambda:transition(root,True));r['status']='FIXTURE_CODE_ADOPTION_PASS_PRODUCTION_BLOCKED'
    except (Exception,KeyboardInterrupt) as e:r['error']=q.error_facts(e)
    finally:
        try:r['final_state']=state(root)
        except Exception as e:r['final_state']='DIVERGENT_OR_MIXED';r['final_state_error']=q.error_facts(e);r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);report(r,args.output)
    return 1 if r['status']=='BLOCKED_OR_INCOMPLETE' else 0
if __name__=='__main__':raise SystemExit(main())
