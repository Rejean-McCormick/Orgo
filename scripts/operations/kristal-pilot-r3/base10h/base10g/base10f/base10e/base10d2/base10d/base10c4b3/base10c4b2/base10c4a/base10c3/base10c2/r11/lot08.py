"""Lot 08: isolated fixture qualification only, never operates on owner databases."""
from __future__ import annotations
import argparse, copy, hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, uuid, zipfile, time, re
from codec import *
from native_helpers import ROOTS, read, write, safe, sha, run
from pg_fixture import PG, ATTACHMENTS, utc
P=pathlib.Path; HERE=P(__file__).resolve().parent

def check(r,label,fn):
    try:
        value=fn();r['checks'][label]={'verdict':'PASS'}
        if value is not None:r['checks'][label]['evidence']=value
        print(label,'PASS',flush=True);return value
    except Exception as e:
        r['checks'][label]={'verdict':'FAIL','detail':str(e)[-2500:]};print(label,'FAIL',flush=True);raise

def stage(workspace,st):
    total=0; pins=read(HERE/'pins.json');pins['Orgo']=read(HERE/'orgo-pins.json'); roots=dict(ROOTS,Orgo='Orgo/Orgo')
    for role in ('Framework','Kit','Manager','Diag','Arketype','Integration','Orgo'):
        for rel,h in pins[role].items():
            src=workspace/roots[role]/rel;dst=st/role/rel
            require(safe(src) and sha(src)==h,'source pin missing or divergent: '+role+'/'+rel)
            dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);require(sha(dst)==h,'copy integrity');total+=1
    # Only supplement pinned examiner JSON resources per lot 06, never executable source.
    resource=st/'Diag/kristaldiag/resources';manifest=read(resource/'contract-manifest.json')['files']
    for rel,h in manifest.items():
        require(not P(rel).is_absolute() and '..' not in P(rel).parts,'unsafe resource locator');dst=resource/rel
        if dst.is_file():require(sha(dst)==h,'Diag resource drift: '+rel);continue
        require(P(rel).suffix=='.json','missing non-JSON pinned resource: '+rel)
        src=workspace/roots['Diag']/'kristaldiag/resources'/rel;require(safe(src) and sha(src)==h,'Diag resource missing or divergent: '+rel);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);require(sha(dst)==h,'resource copy integrity')
    # Exact migration inventory: no silently ignored forward migrations.
    live=workspace/roots['Orgo']/'apps/api/prisma/migrations';actual={p.relative_to(workspace/roots['Orgo']).as_posix() for p in live.rglob('migration.sql')}; expected={p for p in pins['Orgo'] if p.endswith('/migration.sql')};require(actual==expected,'migration inventory changed')
    prof=read(st/'Arketype/inventaires/profils-usage.json')['profiles'];require(len([p for p in prof if p['id']=='PRF-25' and p['slug']=='organisation-operations'])==1,'PRF25 not admitted')
    return {'pinned_files':total,'diag_resources':len(manifest),'migration_count':len(expected)}

def native_cmd(args,cwd,timeout=180):
    x=run(args,cwd,timeout);require(x.returncode==0,'native command failure: '+(x.stdout+x.stderr)[-2500:]);return x.stdout

def meta(versions,at,revision,vector=False):
    return {'contract_id':CONTRACT['id'],'contract_version':CONTRACT['version'],'fixture_only':True,'owner':'orgo','instance_id':'fictional-orgo-lot08','scope':'full-instance-fixture','checkpoint_id':uuid.uuid4().hex,'captured_at':at,'capture_protocol':'offline-synthetic/1','source_revision':revision,'application_version':'0.2.0','postgres_major':16,'server_version':versions['server'],'pg_dump_version':versions['pg_dump'],'pg_restore_version':versions['pg_restore'],'payload_kind':'binary-codec-vector' if vector else 'postgres-custom-fixture','coverage':['binary-codec-vector-only'] if vector else ['all-fixture-database-tables','fixture-email-attachment-bytes'],'exclusions':['production-data','application-runtime','cluster-roles-and-credentials','activation','production-encryption'],'prerequisites':['pinned-orgo-migrations','postgresql-16','isolated-empty-target','trusted-local-checkpoint-reference']}

def negatives(rr,desc,ref,m,files):
    tests={}
    def reject(name,fn):
        try:fn()
        except (ValueError,OSError,jsonschema.ValidationError,KeyError,TypeError):tests[name]='PASS';return
        raise ValueError('negative accepted: '+name)
    for k,v in [('owner','konnaxion'),('instance_id','other'),('scope','tenant-only'),('contract_version','9'),('postgres_major',17)]:
        x=dict(m,**{k:v});reject(k,lambda:validate(x))
    x=copy.deepcopy(desc);x['segments'].append(x['segments'][0]);reject('duplicate',lambda:decode(rr,x,ref,m))
    x=copy.deepcopy(desc);x['segments'].pop();reject('missing_segment',lambda:decode(rr,x,ref,m))
    x=copy.deepcopy(desc);x['segments'][0]['blob']['locator']='../../elsewhere';reject('unsafe_path',lambda:decode(rr,x,ref,m))
    x=copy.deepcopy(desc);x['source']['artifact_id']='other';reject('wrong_source',lambda:decode(rr,x,ref,m))
    p=rr/BASE/'database/orgo.dump';b=p.read_bytes();p.write_bytes(b[:-1]+bytes([b[-1]^1]));reject('corrupt_blob',lambda:decode(rr,desc,ref,m));p.write_bytes(b)
    p=rr/BASE/'attachments/email-a.bin';b=p.read_bytes();p.unlink();reject('missing_external_attachment',lambda:decode(rr,desc,ref,m));p.write_bytes(b)
    p=rr/BASE/'unrecognized.bin';p.write_bytes(b'x');reject('extra_file',lambda:decode(rr,desc,ref,m));p.unlink()
    x=copy.deepcopy(m);x['members'][0]['sha256']='0'*64;reject('logical_inventory_mismatch',lambda:descriptor(x,files,ref))
    reject('duplicate_json_key',lambda:load(b'{"owner":"orgo","owner":"orgo"}'))
    return tests

def native_roundtrip(r,st,w,m,files):
    kit=st/'Kit';manager=st/'Manager';diag=st/'Diag';fw=st/'Framework';py=sys.executable;ws=w/'fixture-orgo';cli=[py,'-B',kit/'tools/kristal.py']
    def cli_step(label,*args):return check(r,label,lambda:native_cmd(cli+list(args),kit) and None)
    cli_step('kit_init','init',ws,'--title','Synthetic Orgo recovery point')
    aid='urn:fixture:orgo:recovery:'+m['checkpoint_id'];p=ws/'canon/domain/recovery-manifest.json';p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(canon(m))
    cli_step('kit_register','register-artifact',ws,'--file','canon/domain/recovery-manifest.json','--artifact-id',aid,'--contract-id',CONTRACT['id'],'--contract-version',CONTRACT['version'])
    cli_step('kit_initial_build','build-v9',ws);state=read(ws/'build/v9/state-snapshot.json');ref=next(x for x in state['members'] if x['artifact_id']==aid)
    desc=descriptor(m,files,ref);mp=w/'materialization.json';write(mp,desc)
    for p,b in {'manifest.json':canon(m),**files}.items():
        f=ws/BASE/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
    cli_step('kit_native_blob','register-materialization',ws,'--manifest',mp);cli_step('kit_build','build-v9',ws)
    check(r,'state_commitment_stability',lambda:require(read(ws/'build/v9/state-snapshot.json')['logical_commitment']==state['logical_commitment'],'state commitment changed'))
    archive=w/'fixture.zip';restored=w/'imported'
    check(r,'manager_archive',lambda:native_cmd([py,'-B','-m','kristal_manager.verified_local_archive',ws,archive],manager) and None)
    check(r,'manager_import',lambda:native_cmd([py,'-B','-c','from kristal_manager.core import import_local; import sys; print(import_local(sys.argv[1],sys.argv[2]))',archive,restored],manager) and None)
    rr=restored/ws.name
    check(r,'manager_inventory',lambda:native_cmd([py,'-B','-c','from kristal_manager.verified_local_archive import inventory; import json,sys; from pathlib import Path; assert inventory(Path(sys.argv[1]))==json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["entries"]',rr,archive.with_name(archive.name+'.verification.json')],manager) and None)
    # Read imported descriptor, not a convenient copy of original.
    manifests=list((rr/'materializations/v9/manifests').glob('*.materialization.json'));require(len(manifests)==1,'wrong registered manifest inventory');imported_desc=load(manifests[0].read_bytes());require(imported_desc==desc,'imported descriptor changed')
    rebuilt,parts=decode(rr,imported_desc,ref,m);check(r,'member_byte_equality',lambda:require(parts==files and rebuilt==m,'rebuilt bytes mismatch'))
    artifact_path=next((rr/'build/v9/artifacts').glob('*.logical-artifact.json'));artifact=load(artifact_path.read_bytes());require(artifact['payload']==m,'imported artifact payload mismatch');artifact['payload']=rebuilt;ap=w/'reconstructed.json';write(ap,artifact)
    check(r,'independent_commitment',lambda:native_cmd([py,'-B',HERE/'verify_native.py',fw,ap,rr/'build/v9/state-snapshot.json',manifests[0]],diag).strip())
    check(r,'negative_codec',lambda:negatives(rr,imported_desc,ref,m,parts))
    target=w/'diag-target';target.mkdir()
    for p in (rr/'build/v9').rglob('*.json'):
        d=target/p.relative_to(rr/'build/v9');d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,d)
    check(r,'diag_v9_materializer',lambda:json.loads(native_cmd([py,'-B',HERE/'run_diag.py',target,w/'diag-evidence'],diag)))
    # Independently reconstruct all members into a fresh stage, never the source directory.
    dest=w/'reconstructed-members';dest.mkdir()
    for rel,b in parts.items():
        p=dest/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    actual={p.relative_to(dest).as_posix():p.read_bytes() for p in dest.rglob('*') if p.is_file()};require(actual==parts,'reconstructed stage bytes differ')
    r['metrics']['archive_bytes']=archive.stat().st_size;return actual

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',type=P,default=P(r'C:\mycode'));ap.add_argument('--out',type=P,default=P.home()/'Downloads');ap.add_argument('--image',default='postgres:16');ap.add_argument('--codec-only',action='store_true');a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot08-fixture/1','utc':utc(),'checks':{},'metrics':{},'limits':['Only offline synthetic fixture; no real data or activation','PRF-25 descriptive, owner contract draft, not registered production','No live writer freeze, actual Prisma migration history, full populated domain coverage, provider reconciliation, confidentiality, durable publication or RPO/RTO qualification','Two DBs in one disposable isolated container, no application or dispatch','Schema/data comparison covers application schemas public and insights; no cluster-level recovery','No Da’at operation']};start=time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix='ops08-') as td:
            t=P(td);st=t/'sources';w=t/'fixture';w.mkdir();check(r,'source_pins',lambda:stage(a.workspace,st));orgo=st/'Orgo'
            revision=digest(canon(read(HERE/'orgo-pins.json')))
            if a.codec_only:
                # Deliberately not a pg_dump. Codec-only qualification must never imply DB success.
                m=meta({'server':'16.0','pg_dump':'16.0','pg_restore':'16.0'},utc(),revision,vector=True);files={**ATTACHMENTS,'database/orgo.dump':b'NOT A PG DUMP: codec vector\x00\xff','evidence/source.json':b'{"codec_vector_only":true}'};native_roundtrip(r,st,w,make(m,files),files);r['status']='CODEC_VECTOR_PASS_DB_NOT_RUN'
            else:
                with PG(a.image,w) as pg:
                    r['docker']={'image_id':pg.image_id,'versions':pg.versions,'isolated_network':'none','host_ports':0,'data_mount':'tmpfs'}
                    paths=check(r,'migrations_and_fixture',lambda:pg.setup(orgo));before=check(r,'source_inventory',lambda:pg.inventory('fixture_source')); expected_tables={a+'.'+b for p in paths for a,b in re.findall(r'CREATE TABLE "([^"]+)"\."([^"]+)"',p.read_text(encoding='utf-8-sig'))};check(r,'physical_table_coverage',lambda:require(len(expected_tables)==78 and set(before['tables'])==expected_tables,'physical table inventory mismatch'));dump,at=check(r,'native_pg_dump',lambda:pg.dump(orgo));check(r,'capture_unchanged',lambda:require(pg.inventory('fixture_source')==before,'source changed during checkpoint'))
                    evidence={'inventory':before,'migration_sql':[{'path':p.relative_to(orgo).as_posix(),'sha256':sha(p)} for p in paths],'migration_mode':'SQL applied directly; not Prisma migration history'};files={**ATTACHMENTS,'database/orgo.dump':dump,'evidence/source.json':canon(evidence)}
                    m=make(meta(pg.versions,at,revision),files);r['metrics']['dump_bytes']=len(dump);r['metrics']['source_tables']=len(before['tables']);r['metrics']['populated_tables']=sum(x['rows']>0 for x in before['tables'].values());r['metrics']['source_rows']=sum(x['rows'] for x in before['tables'].values());parts=native_roundtrip(r,st,w,m,files)
                    tick=time.monotonic();check(r,'postgres_restore_empty',lambda:pg.restore(orgo,parts['database/orgo.dump']));after=check(r,'restored_inventory',lambda:pg.inventory('fixture_restore'));check(r,'logical_database_equality',lambda:require(after==before,'source and restore differ'));check(r,'tenant_constraint_refusal',pg.tenant_negative);check(r,'restore_unchanged_after_refusal',lambda:require(pg.inventory('fixture_restore')==before,'negative test mutated data'))
                    r['metrics']['restore_and_compare_seconds']=round(time.monotonic()-tick,3)
                r['checks']['fixture_container_removed']={'verdict':'PASS'};r['status']='POSTGRES_FIXTURE_ROUNDTRIP_PASS'
    except Exception as e:r['status']='BLOCKED_OR_INCOMPLETE';r['error']={'kind':type(e).__name__,'detail':str(e)[-2500:]}
    r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=a.out/('Kristal_Operations_Lot08_Result_'+uuid.uuid4().hex[:12]+'.zip')
    # No fixture archive, dump or row contents exported. Report evidence consists of hashes/counts, synthetic output only.
    def scrub(x):
        if isinstance(x,dict):return {k:scrub(v) for k,v in x.items()}
        if isinstance(x,(list,tuple)):return [scrub(v) for v in x]
        if isinstance(x,P):return x.name
        if isinstance(x,bytes):return {'bytes':len(x),'sha256':digest(x)}
        if isinstance(x,str):
            for s in (str(P.home()),str(a.workspace),str(tempfile.gettempdir()),str(HERE)):
                if len(s)>3:x=x.replace(s,'<local>')
        return x
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(scrub(r),indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
    print(r['status']);print(dest);return 0 if r['status'] in ('POSTGRES_FIXTURE_ROUNDTRIP_PASS','CODEC_VECTOR_PASS_DB_NOT_RUN') else 1
if __name__=='__main__':raise SystemExit(main())
