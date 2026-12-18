"""Lot 09A — isolated synthetic recovery services, never a production recovery command."""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, uuid, zipfile
from pathlib import Path
from codec import canon, digest, make, require
from native_helpers import read, sha, safe
from pg_fixture import PG, ATTACHMENTS, utc
from lot08 import check, stage, native_roundtrip, meta
HERE=Path(__file__).resolve().parent
RUNTIME_PINS=read(HERE/'runtime-pins.json')
CAPTURE_CHECKS={'fresh_database_identity','owner_tenant_boundary','concurrent_idempotent_owner_command','owner_transaction_rollback','external_effect_without_ack_observed','native_skip_locked','capture_prepared_no_worker_loop'}
RESTORE_CHECKS={'fresh_database_identity','restored_old_session_still_valid_observed','restored_owner_tenant_boundary','restored_owner_idempotency','restored_process_plan_revision_deadline','expired_uncertain_lease_reclaim_observed','missing_receipt_held_by_fixture_gate','receipt_reconciled_without_duplicate_mock_effect','restored_external_process_completes','explicit_human_approval_revision','future_timer_not_restarted','restored_session_logout_refusal','explicit_release_pending_mock_only','no_real_activation_or_provider_dispatch'}

def runtime_pins(root):
    actual={p.relative_to(root).as_posix() for p in (root/'apps/api/src').rglob('*') if p.is_file()}
    require(actual=={x for x in RUNTIME_PINS if x.startswith('apps/api/src/')},'runtime source inventory changed')
    for rel,h in RUNTIME_PINS.items():
        p=root/rel;require(safe(p) and sha(p)==h,'runtime pin missing or divergent: '+rel)
    return {'files':len(RUNTIME_PINS),'revision':digest(canon(RUNTIME_PINS))}

class LocalPG(PG):
    """Separate fixture container, random localhost port for the owner Prisma client.
    Not the no-network mode of lot08. Never uses any configured URL or existing database.
    """
    def __init__(self,image,root):
        super().__init__(image,root);self.name='ops09-'+uuid.uuid4().hex;self.password=uuid.uuid4().hex+uuid.uuid4().hex;self.marker=uuid.uuid4().hex
    def __enter__(self):
        ctx=json.loads(self.cmd('context','inspect').stdout)[0]['Endpoints']['docker']['Host'];require(ctx.startswith(('npipe://','unix://')),'remote Docker refused')
        info=json.loads(self.cmd('image','inspect',self.image).stdout)[0];iid=info['Id'];require(re.fullmatch(r'sha256:[a-f0-9]{64}',iid),'invalid image id');self.image_id=iid
        try:
            x=self.cmd('run','-d','--pull=never','--name',self.name,'--label','koa.operations.fixture=lot09','--network','bridge','--publish','127.0.0.1::5432/tcp','--tmpfs','/var/lib/postgresql/data:rw,size=768m','--tmpfs','/tmp:rw,size=256m','--env','POSTGRES_USER=fixture','--env','POSTGRES_DB=fixture_source','--env','POSTGRES_PASSWORD='+self.password,'--env','POSTGRES_HOST_AUTH_METHOD=scram-sha-256',iid,'-c','listen_addresses=*','-c','timezone=UTC',timeout=90)
            self.cid=x.stdout.decode().strip();require(re.fullmatch(r'[0-9a-f]{64}',self.cid),'invalid container id')
            obj=json.loads(self.cmd('inspect',self.cid).stdout)[0];h=obj['HostConfig'];ports=obj['NetworkSettings']['Ports'];binding=ports.get('5432/tcp') or []
            require(h['NetworkMode']=='bridge' and set(ports)=={'5432/tcp'} and len(binding)==1 and binding[0]['HostIp']=='127.0.0.1' and not h.get('Binds') and not h.get('Privileged') and not h.get('VolumesFrom') and set(h.get('Tmpfs') or {})=={'/var/lib/postgresql/data','/tmp'} and not any(m['Type']!='tmpfs' for m in obj['Mounts']),'fixture isolation configuration mismatch')
            self.port=int(binding[0]['HostPort']);require(0<self.port<65536,'invalid fixture port')
            for _ in range(60):
                if self.exec('pg_isready','-U','fixture','-d','fixture_source',ok=False).returncode==0 and self.exec('sh','-c','test "$(cat /proc/1/comm)" = postgres',ok=False).returncode==0:break
                time.sleep(1)
            else:raise RuntimeError('PostgreSQL readiness timeout')
            require(int(self.sql('fixture_source','SHOW server_version_num'))//10000==16,'PostgreSQL major mismatch')
            self.versions={k:re.search(r'\b16\.\d+\b',self.exec(k,'--version').stdout.decode()).group() for k in ('pg_dump','pg_restore')};self.versions['server']=re.search(r'\b16\.\d+\b',self.sql('fixture_source','SHOW server_version')).group()
            return self
        except BaseException:self.close();raise
    def mark(self,db):
        require(db in ('fixture_source','fixture_restore'),'invalid fixture target');self.sql(db,f"COMMENT ON DATABASE {db} IS 'ops09-{self.marker}'")
    def unmark(self,db):
        require(db in ('fixture_source','fixture_restore'),'invalid fixture target');self.sql(db,f'COMMENT ON DATABASE {db} IS NULL')
    def url(self,db):
        require(db in ('fixture_source','fixture_restore'),'invalid fixture target');return f'postgresql://fixture:{self.password}@127.0.0.1:{self.port}/{db}?connection_limit=4&connect_timeout=5'
    def no_other_clients(self,db):
        require(self.sql(db,'SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()').strip()=='0','fixture clients still connected')

def child_env(pg,db,root):
    env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','TMPDIR','HOME','USERPROFILE','LOCALAPPDATA','APPDATA','SYSTEMDRIVE','HOMEDRIVE','HOMEPATH','LANG','LC_ALL')}
    env.update(DATABASE_URL=pg.url(db),NODE_ENV='test',TSX_TSCONFIG_PATH=str(root/'apps/api/tsconfig.json'),TSX_DISABLE_CACHE='1',NO_PROXY='*')
    return env

def parse_evidence(stdout,expected):
    rows=[l.removeprefix('OPS09_EVIDENCE ') for l in stdout.splitlines() if l.startswith('OPS09_EVIDENCE ')]
    require(len(rows)==1,'service evidence absent or duplicated');d=json.loads(rows[0]);require(set(d)==expected and all(v is True for v in d.values()),'service evidence incomplete');return d

def failure_summary(stdout,stderr,returncode):
    # Scan the full captured output; never export raw error bodies, tokens or URLs.
    boots=[l.removeprefix('OPS09_BOOT ') for l in stdout.splitlines() if re.fullmatch(r'OPS09_BOOT [a-z_]{1,80}',l)]
    completed=[l.removeprefix('CHECK ').removesuffix(' PASS') for l in stdout.splitlines() if re.fullmatch(r'CHECK [a-z_]+ PASS',l)]
    combined=stderr+'\n'+stdout
    categories=[(r'OPS09_SCHEMA_MISMATCH|generated Prisma schema differs','schema_mismatch'),(r'OPS09_PRISMA_VERSION_MISMATCH|generated Prisma version differs','prisma_version_mismatch'),(r'ERR_MODULE_NOT_FOUND|Cannot find (?:module|package)','dependency_resolution'),(r'AssertionError','assertion')]
    category=next((c for pat,c in categories if re.search(pat,combined)),'unclassified')
    result={'returncode':returncode,'last_boot':boots[-1] if boots else 'before_bootstrap','completed':completed,'category':category,
            'locations':sorted(set(re.findall(r'(?:runtime_(?:probe|bootstrap)\.mjs|[A-Za-z0-9_.-]+\.service\.ts|database\.ts):\d+:\d+',combined)))[:12],
            'codes':sorted(set(re.findall(r'\b(?:P\d{4}|ERR_[A-Z_]+|OPS09_(?:SCHEMA|PRISMA_VERSION)_MISMATCH|ENOENT|EACCES|EPERM)\b',combined)))[:12]}
    for l in stdout.splitlines():
        if l.startswith('OPS09_ERROR '):
            try:
                e=json.loads(l.removeprefix('OPS09_ERROR '))
                if e.get('category') in {'schema_mismatch','prisma_version_mismatch','dependency_resolution','prisma_not_initialized','export_or_constructor','database_connection','assertion','other'}:result['category']=e['category']
                if re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,80}',e.get('name') or ''):result['error_name']=e['name']
            except (ValueError,TypeError,AttributeError):pass
        if l.startswith('OPS09_SCHEMA_HASHES '):
            try:
                h=json.loads(l.removeprefix('OPS09_SCHEMA_HASHES '))
                if set(h)=={'generated','owner'} and all(isinstance(v,str) and re.fullmatch(r'[a-f0-9]{64}',v) for v in h.values()):result['schema_hashes']=h
            except (ValueError,TypeError,AttributeError):pass
    return result

def prisma_preflight(root):
    for rel in ('apps/api/prisma/schema.prisma','package.json'):
        p=root/rel;require(safe(p) and sha(p)==read(HERE/'orgo-pins.json')[rel],'owner schema or command pin divergent: '+rel)
    node=shutil.which('node');require(node,'Node.js absent')
    # No database URL, no user NODE_OPTIONS, no inherited credentials.
    env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','TMPDIR','HOME','USERPROFILE','LOCALAPPDATA','APPDATA','SYSTEMDRIVE','HOMEDRIVE','HOMEPATH','LANG','LC_ALL')}
    x=subprocess.run([node,str(HERE/'prisma_check.mjs'),str(root)],cwd=root/'apps/api',env=env,capture_output=True,encoding='utf-8',errors='replace',timeout=60)
    rows=[l.removeprefix('OPS09_PRISMA_CHECK ') for l in x.stdout.splitlines() if l.startswith('OPS09_PRISMA_CHECK ')]
    info=json.loads(rows[0]) if len(rows)==1 else {}
    require(all(k in ('mode','owner','generated','owner_lexical','generated_lexical') and (v in ('exact_normalized','horizontal_spacing_only','reviewed_prisma_514_pair','content_or_layout_mismatch') if k=='mode' else isinstance(v,str) and re.fullmatch(r'[a-f0-9]{64}',v)) for k,v in info.items()),'invalid Prisma preflight evidence')
    if x.returncode:
        print('PRISMA_PREFLIGHT_BLOCKED '+json.dumps(info))
        if x.returncode==42:raise PrismaSchemaMismatch('Prisma schema mismatch: '+json.dumps(info))
        codes=[l for l in x.stdout.splitlines() if re.fullmatch(r'OPS09_PREFLIGHT_ERROR [A-Z_]+',l)]
        raise RuntimeError('Prisma preflight failed: '+str(codes))
    require(info.get('mode') in ('exact_normalized','horizontal_spacing_only','reviewed_prisma_514_pair'),'Prisma evidence missing')
    return info

class PrismaSchemaMismatch(RuntimeError):pass

def service_phase(pg,root,phase,statefile):
    require(phase in ('capture','restore'),'invalid phase');db='fixture_source' if phase=='capture' else 'fixture_restore';expected=CAPTURE_CHECKS if phase=='capture' else RESTORE_CHECKS
    pg.mark(db)
    # All owner .ts modules are read-only, loaded using already installed local deps. No npm install/generate.
    node=shutil.which('node');require(node,'Node.js absent');env=child_env(pg,db,root)
    # Explicit local dependency resolution from owner root. Use same tsx as owner test suite.
    ver=subprocess.run([node,'--version'],cwd=root,env=env,capture_output=True,text=True,timeout=20);require(ver.returncode==0 and re.match(r'v(2[2-9]|[3-9]\d)\.',ver.stdout),'Node >=22 required')
    # Match the owner's npm workspace test/worker invocation directory.
    x=subprocess.run([node,'--import','tsx',str(HERE/'runtime_bootstrap.mjs'),str(root),phase,str(statefile),pg.marker],cwd=root/'apps/api',env=env,capture_output=True,encoding='utf-8',errors='replace',timeout=240)
    if x.returncode:
        raise RuntimeError(phase+': '+json.dumps(failure_summary(x.stdout,x.stderr,x.returncode),ensure_ascii=True))
    facts=parse_evidence(x.stdout,expected);pg.no_other_clients(db);pg.unmark(db);return facts

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));ap.add_argument('--out',type=Path,default=Path.home()/'Downloads');ap.add_argument('--image',default='postgres:16');ap.add_argument('--prisma-preflight',action='store_true');a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot09a-service-fixture/1','utc':utc(),'checks':{},'metrics':{},'limits':['Synthetic only; no owner runtime or existing DB','Fixture PostgreSQL container uses ephemeral loopback port (not network-none); host Node has no configured provider credentials; all integration adapters replaced, fetch denied; not an OS egress sandbox','Only specific owner classes exercised; not actual HTTP or worker loop; no live writer admission/freeze, no real provider reconciliation, no bulk session/token/challenge policy, no operational activation, no production protection/publication/RPO guarantee','Lot08 schema unchanged; original fixture identity retained','No Da’at operation or owner repo writes']};start=time.monotonic()
    if a.prisma_preflight:
        try:
            root=a.workspace/'Orgo/Orgo';runtime_pins(root);print(json.dumps(prisma_preflight(root),indent=2));return 0
        except PrismaSchemaMismatch:return 42
        except Exception as e:print('PRISMA_PREFLIGHT_ERROR '+type(e).__name__);return 1
    try:
        root=a.workspace/'Orgo/Orgo';pins=check(r,'runtime_source_pins',lambda:runtime_pins(root))
        check(r,'prisma_preflight',lambda:prisma_preflight(root))
        with tempfile.TemporaryDirectory(prefix='ops09-') as td:
            t=Path(td);st=t/'sources';w=t/'fixture';w.mkdir();check(r,'native_source_pins',lambda:stage(a.workspace,st));orgo=st/'Orgo';statefile=w/'private-fixture-control.json'
            with LocalPG(a.image,w) as pg:
                r['docker']={'image_id':pg.image_id,'versions':pg.versions,'bind':'127.0.0.1:ephemeral','tmpfs':True,'host_mounts':0}
                paths=check(r,'migrations_and_fixture',lambda:pg.setup(orgo));check(r,'capture_owner_services',lambda:service_phase(pg,root,'capture',statefile));before=check(r,'source_inventory',lambda:pg.inventory('fixture_source'))
                expected={a+'.'+b for p in paths for a,b in re.findall(r'CREATE TABLE "([^\"]+)"\."([^\"]+)"',p.read_text(encoding='utf-8-sig'))};check(r,'physical_table_coverage',lambda:require(len(expected)==78 and set(before['tables'])==expected,'physical table inventory mismatch'))
                check(r,'offline_checkpoint_clients_disconnected',lambda:pg.no_other_clients('fixture_source'));dump,at=check(r,'native_pg_dump',lambda:pg.dump(orgo));check(r,'capture_unchanged',lambda:require(pg.inventory('fixture_source')==before,'source changed during checkpoint'))
                evidence={'inventory':before,'runtime_revision':pins['revision'],'owner_service_checks':r['checks']['capture_owner_services']['evidence'],'migration_sql':[{'path':p.relative_to(orgo).as_posix(),'sha256':sha(p)} for p in paths],'migration_mode':'SQL directly applied; not Prisma migration history'}
                files={**ATTACHMENTS,'database/orgo.dump':dump,'evidence/source.json':canon(evidence)};m=make(meta(pg.versions,at,pins['revision']),files);r['metrics'].update(dump_bytes=len(dump),source_tables=len(before['tables']),source_rows=sum(x['rows'] for x in before['tables'].values()),populated_tables=sum(x['rows']>0 for x in before['tables'].values()))
                parts=native_roundtrip(r,st,w,m,files)
                check(r,'postgres_restore_empty',lambda:pg.restore(orgo,parts['database/orgo.dump']));after=check(r,'restored_inventory',lambda:pg.inventory('fixture_restore'));check(r,'logical_database_equality_before_reconciliation',lambda:require(after==before,'source and restore differ'))
                check(r,'tenant_constraint_refusal',pg.tenant_negative);check(r,'restore_unchanged_after_refusal',lambda:require(pg.inventory('fixture_restore')==before,'negative test mutated target'))
                check(r,'restore_owner_services',lambda:service_phase(pg,root,'restore',statefile));check(r,'source_unchanged_after_reconciliation',lambda:require(pg.inventory('fixture_source')==before,'reconciliation affected source'))
            r['checks']['fixture_container_removed']={'verdict':'PASS'}
            check(r,'runtime_source_pins_after',lambda:runtime_pins(root));r['status']='OWNER_SERVICE_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except Exception as e:r['status']='BLOCKED_OR_INCOMPLETE';r['error']={'kind':type(e).__name__,'detail':str(e)[-2200:]}
    r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=utc();dest=a.out/('Kristal_Operations_Lot09_Result_'+uuid.uuid4().hex[:12]+'.zip')
    def scrub(x):
        if isinstance(x,dict):return {k:scrub(v) for k,v in x.items()}
        if isinstance(x,(list,tuple)):return [scrub(v) for v in x]
        if isinstance(x,Path):return x.name
        if isinstance(x,bytes):return {'bytes':len(x),'sha256':digest(x)}
        if isinstance(x,str):
            for s in (str(Path.home()),str(a.workspace),str(tempfile.gettempdir()),str(HERE)):
                if len(s)>3:x=x.replace(s,'<local>')
        return x
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',json.dumps(scrub(r),indent=2,ensure_ascii=False));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
    print(r['status']);print(dest);return 0 if r['status']=='OWNER_SERVICE_FIXTURE_PASS_PRODUCTION_BLOCKED' else 1
if __name__=='__main__':raise SystemExit(main())
