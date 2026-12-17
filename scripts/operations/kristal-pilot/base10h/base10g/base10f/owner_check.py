"""Read-only owner pin precheck and narrow divergence export; never adopt sources."""
from __future__ import annotations
import argparse,hashlib,json,os,stat,sys,uuid,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE/'base10e/base10d2'
sys.path.insert(0,str(BASE))
from safe_paths_10d2 import target,clean_path,verify_manifest
import convergence as ksm
PINS=ksm.pins()
ALLOW=frozenset(ksm.FIVE)
LIMIT=2*1024*1024
def digest(data):return hashlib.sha256(data).hexdigest()
def inspect(root,pins=PINS,allowed=ALLOW,subtrees=('apps/api/src','apps/api/prisma','apps/api/test')):
    differences=[];contents={}
    for rel,expected in sorted(pins.items()):
        try:
            path=target(root,rel);raw=path.read_bytes();actual=digest(raw)
            if actual!=expected:
                can_copy=rel in allowed and len(raw)<=LIMIT
                differences.append({'path':rel,'expected_sha256':expected,'actual_sha256':actual,'bytes':len(raw),'captured':can_copy})
                if can_copy:contents[rel]=raw
        except (OSError,ValueError) as err:
            differences.append({'path':rel,'expected_sha256':expected,'error_kind':type(err).__name__,'captured':False})
    prefix='Orgo/Orgo/'
    extras=[];inventory_failures=[]
    for sub in subtrees:
        try:
            loc=root/prefix/sub
            # Verify all ancestor components before enumerating; never follow reparse points.
            p=root;clean_path(p)
            for part in (prefix+sub).strip('/').split('/'):
                p=p/part;st=clean_path(p)
                if not stat.S_ISDIR(st.st_mode):raise ValueError('inventory root not a directory')
            def inaccessible(err):raise err
            for directory,dirs,files in os.walk(loc,followlinks=False,onerror=inaccessible):
                for name in dirs:clean_path(Path(directory)/name)
                for name in files:
                    path=Path(directory)/name;st=clean_path(path)
                    if not stat.S_ISREG(st.st_mode):raise ValueError('nonregular inventory entry')
                    rel=path.relative_to(root).as_posix()
                    if rel not in pins:extras.append(rel)
        except (OSError,ValueError) as err:
            inventory_failures.append({'subtree':sub,'error_kind':type(err).__name__})
    report={'format':'10f-owner-drift/1','status':'DIVERGENT_NO_ADOPTION' if differences or extras or inventory_failures else 'BASELINE_MATCH','expected_pins':len(pins),'differences':differences,'extra_paths':sorted(extras),'inventory_failures':inventory_failures,'owner_modified':False,'export_scope':sorted(allowed)}
    return report,contents
def write_report(out,report,contents):
    dest=out/('Kristal_Operations_Lot10F_Owner_Divergences_'+uuid.uuid4().hex[:12]+'.zip')
    out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('owner_drift.json',json.dumps(report,indent=2,ensure_ascii=False))
        for rel,raw in sorted(contents.items()):z.writestr('current/'+rel,raw)
    return dest
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));parser.add_argument('--out',type=Path,default=Path.home()/'Downloads');args=parser.parse_args()
    verify_manifest(HERE);ksm.validate()
    report,contents=inspect(args.workspace.absolute())
    print(report['status'],flush=True)
    if report['status']!='BASELINE_MATCH':
        print('Divergences:',len(report['differences']),'; extra:',len(report['extra_paths']),'; inventory errors:',len(report['inventory_failures']),flush=True)
        for f in report['differences']:print(f['path'],flush=True)
        print(write_report(args.out,report,contents),flush=True)
        return 3
    print('542 / 542 owner references match; qualification may start.',flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
