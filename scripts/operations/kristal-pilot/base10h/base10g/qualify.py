"""10G batch; 10F R3K remains immutable. No adoption or production activation."""
from __future__ import annotations
import argparse,ast,importlib.util,json,os,shutil,sys,time,traceback,uuid,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE/'base10f'
sys.path.insert(0,str(BASE))
spec=importlib.util.spec_from_file_location('base10f_qualify',BASE/'qualify.py')
f=importlib.util.module_from_spec(spec);sys.modules[spec.name]=f;spec.loader.exec_module(f)
sys.path.insert(0,str(HERE))
import envelope as enc
import publication
import security_cycle
import secure_conservation as secure
import test_security as tests
import owner_check
import fence_resume
import test_fence_resume
import unittest,io
q=f.q
PROOF=HERE/'proofs/Kristal_Operations_Lot10F_Result_07dd31387e25.zip'
PROOF_SHA='a1b6ce97e7e8a0eeda038397e5d9c6e9f2e34e467d4c4c29cc8bbd314d0da15d'
PASS_BASE='KRISTAL_RECONCILIATION_FIXTURE_PASS_PRODUCTION_BLOCKED'
PASS_NATIVE='KRISTAL_SECURE_PUBLICATION_FIXTURE_PASS_PRODUCTION_BLOCKED'
PASS_PREFLIGHT='KRISTAL_SECURE_PUBLICATION_PREFLIGHT_PASS_NATIVE_NOT_RUN'
for m in (enc,publication,security_cycle,secure,fence_resume):
    for n in ast.walk(ast.parse(Path(m.__file__).read_text(encoding='utf8'))):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in ('need','require') and len(n.args)==2 and isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str):
            q.SAFE_MESSAGES.add(n.args[1].value)
def need(ok,label):
    if not ok:raise q.ProbeFailure(label)
def previous():
    need(enc.digest(PROOF.read_bytes())==PROOF_SHA,'10f_evidence_hash')
    with zipfile.ZipFile(PROOF) as z:
        need(z.testzip() is None,'10f_evidence_corrupt');r=json.loads(z.read('report.json'))
    groups=[r['checks'],r['graceful']['checks'],r['emergency']['checks']]
    need(r['status']==PASS_BASE and r['revision']=='R3K' and [len(g) for g in groups]==[30,58,44] and all(v['verdict']=='PASS' for g in groups for v in g.values()),'10f_evidence_scope')
    need(r['checks']['owner_pins_before']['evidence']==542==r['checks']['owner_pins_after']['evidence'],'10f_evidence_pins')
    need(r['checks']['pack_integrity']['evidence']==f.e.adopt.verify_manifest(BASE)==284,'10f_exact_pack')
    need(r['graceful']['checks']['kristal_roundtrip']['evidence']['original_removed_before_restore'] and r['graceful']['checks']['target_identity_and_effect_reconciliation']['evidence']['target_closed'] and r['emergency']['checks']['capture_gate']['evidence']['fixture_capture_eligible'] is False,'10f_evidence_capture')
    return {'status':PASS_BASE,'checks':132,'owner_pins':542,'pack_pins':284}
def prior_r1():
    path=HERE/'proofs/Kristal_Operations_Lot10G_Result_8bfce8824947.zip'
    need(enc.digest(path.read_bytes())=='89e0074697aedf82d52c31678aa4dcfae6eb819775cbb92a0ea3e596cb0ea153','r1_evidence_hash')
    with zipfile.ZipFile(path) as z:
        need(z.testzip() is None,'r1_evidence_corrupt');r=json.loads(z.read('report.json'))
    need(r['revision']=='R1' and r['status']=='BLOCKED_OR_INCOMPLETE','r1_evidence_scope')
    need(r['checks']['owner_pins_before']['evidence']==r['checks']['owner_pins_after']['evidence']==542,'r1_evidence_pins')
    need(len(r['graceful']['checks'])==58 and all(x['verdict']=='PASS' for x in r['graceful']['checks'].values()),'r1_graceful_incomplete')
    need(r['checks']['crypto_key_publication_and_crash_tests']['evidence']['passed']==39,'r1_security_incomplete')
    e=r['emergency']['checks']['emergency_committed_fence']['error']
    need(e['reason']=='fence_step_failed' and e['role']=='fixture_api' and e['action']=='finish' and e['sqlstates']==['55000'] and e['fence_reason']=='fence termination incomplete','r1_failure_differs')
    return {'graceful_pass':58,'security_tests':39,'emergency':'BLOCKED','cause':e,'owner_pins':542}
def fence_retry_tests():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(test_fence_resume.ResumeTests)
    names=[t.id().rsplit('.',1)[-1] for t in suite]
    result=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    if result.testsRun!=13 or not result.wasSuccessful() or result.skipped:
        raise q.ProbeFailure('fence_retry_tests_failed',tests_run=result.testsRun,failures=[t.id().rsplit('.',1)[-1] for t,_ in result.failures+result.errors])
    return {'passed':13,'names':names,'kind':'DETERMINISTIC_MOCKED_EXECUTOR','max_finish_attempts':fence_resume.MAX_ATTEMPTS}
def owners(root):
    report,_=owner_check.inspect(root)
    if report['status']!='BASELINE_MATCH':
        raise q.ProbeFailure('owner_inventory_changed',differences=len(report['differences']),extra=len(report['extra_paths']),inventory_errors=len(report['inventory_failures']))
    return f.owners(root)
def run_tests(aead,env):
    obs=tests.run(aead,env)
    if obs['tests']!=39 or obs['passed']!=39 or obs['skips'] or obs['failures']:
        raise q.ProbeFailure('security_tests_failed',**obs)
    return obs
def security_evidence(v):
    ev=v['security']
    need(v['original_archive_and_authoring_removed_before_import'] is True and v['restoration_input']=='AUTHENTICATED_ROTATED_PUBLICATION','secure_import_missing')
    need(ev['scheme']=='AES-256-GCM' and ev['key_storage']=='EPHEMERAL_MEMORY_FIXTURE' and ev['archive_sha256']==v['archive_sha256'],'secure_evidence_binding')
    need(all(ev[k] is True for k in ('per_archive_dek','binding_external_to_envelope','old_decrypt_only_tested','retired_key_refused','old_envelope_preserved','new_envelope_decrypted_after_retirement')),'secure_rotation_missing')
    for key in ('initial','rotated'):
        p=ev[key]
        need(p['create_only'] is True and p['file_fsync'] is True and p['readback'] is True and p['directory_fsync']==('NOT_QUALIFIED_WINDOWS_DIRECTORY_FLUSH' if os.name=='nt' else 'FSYNC_OBSERVED'),'publication_evidence_missing')
    need(ev['initial']['envelope_sha256']!=ev['rotated']['envelope_sha256'],'publication_rotation_equal')
    return ev

def secure_vector(w,toolroot,env):
    binding={'checkpoint_id':'10g-secure-vector','instance':'synthetic','generation':1,'revision':1,'utc':'2026-12-16T00:00:00Z'}
    blobs={k:b'NOT POSTGRES\x00\xff' if k!='snapshot.json' else b'{"synthetic":true}' for k in f.c.MEMBERS}
    rebuilt,expected,imported,v=secure.build_roundtrip(w,toolroot,binding,blobs,{'postgres':'NON_POSTGRES_VECTOR'},env)
    need(rebuilt==blobs and v['diag']['counts']=={'PASS':15},'secure_vector_bytes')
    security_evidence(v)
    need(not (w/'recovery.zip').exists() and not (w/'decrypted-for-import.zip').exists(),'secure_vector_plaintext_archive_cleanup')
    return {'vector':'NON_POSTGRES_BINARY','roundtrip':v}
def bridge_vector(w,toolroot,env):
    # Real inherited bridge, real Kristal tools and cryptography; mocked PG
    # transport, not a real dump or native SQL test.
    from types import SimpleNamespace
    w.mkdir()
    raw=b'PGDMP SYNTHETIC VECTOR\x00\xff'
    external=w/'external';external.mkdir()
    dependencies=[]
    for key in ('attachments/email-a.bin','attachments/email-b.bin'):
        data=('synthetic '+key).encode()
        f.c.put(external/key,data)
        dependencies.append([key,len(data),enc.digest(data)])
    snapshot={'email_dependencies':dependencies,'tables':{},'fixture':True}
    class PG:
        versions={'server':'NON_POSTGRES_VECTOR'}
        data=raw
        removed=False
        restored=False
        def exec(self,*args,data=None,ok=True):
            if args==('cat','/tmp/10a.dump'):
                need(self.data is not None,'bridge_mock_missing_dump')
                return SimpleNamespace(stdout=self.data,returncode=0)
            if args==('rm','/tmp/10a.dump'):
                self.data=None;self.removed=True
            elif args==('test','!','-e','/tmp/10a.dump'):
                return SimpleNamespace(returncode=0 if self.data is None else 1)
            elif args==('sh','-c','umask 022; cat > /tmp/10a.dump'):
                need(self.data is None and self.removed and data==raw,'bridge_mock_wrong_transport')
                self.data=data;self.restored=True
            else:raise q.ProbeFailure('bridge_mock_unknown_command')
            return SimpleNamespace(stdout=b'',returncode=0)
    b=f.bridge
    saved={k:getattr(b,k) for k in ('base','tools','environment','current_pins','binding','build_roundtrip')}
    anchor={'instance':'fixture-vector','generation':1,'epoch':1,'revision':2,'witness_digest':'a'*64,'facts_digest':'b'*64}
    pg=PG()
    try:
        b.base=f.e;b.tools=toolroot;b.environment=env;b.current_pins=f.ksm.pins()
        b.binding=lambda x:dict(anchor);b.build_roundtrip=secure.build_roundtrip
        ev=b.capture(pg,None,w,external,snapshot,{'bytes':len(raw),'sha256':enc.digest(raw)})
        need(pg.removed and pg.restored and pg.data==raw,'bridge_mock_transport')
        need(ev['frozen_anchor']==anchor and ev['original_removed_before_restore'] is True,'bridge_mock_anchor')
        security_evidence(ev)
        dep=b.external_verified(w,external,snapshot)
        return {'kind':'MOCKED_POSTGRES_TRANSPORT_REAL_KRISTAL_AND_CRYPTO','original_dump_removed':True,'decoded_only_restore_input':True,'external_reconstruction':dep,'roundtrip':ev}
    finally:
        for k,v in saved.items():setattr(b,k,v)

def native(r,root,st,w,toolroot,env):
    original=f.bridge.build_roundtrip
    original_fence=f.native_f.fence_pair
    calls=[]
    def secured(*args,**kwargs):
        result=secure.build_roundtrip(*args,**kwargs)
        security_evidence(result[3]);calls.append(result[3]['security']['archive_sha256'])
        return result
    f.bridge.build_roundtrip=secured
    f.native_f.fence_pair=fence_resume.fence_pair
    try:out=f.native(r,root,st,w,toolroot,env)
    finally:
        f.bridge.build_roundtrip=original
        f.native_f.fence_pair=original_fence
    for key,count in [('graceful',58),('emergency',44)]:
        group=r[key]['checks']
        need(len(group)==count and all(v['verdict']=='PASS' for v in group.values()),'native_inventory_differs')
    g=r['graceful']['checks'];m=r['emergency']['checks']
    v=g['kristal_roundtrip']['evidence'];security_evidence(v)
    need(calls==[v['archive_sha256']] and v['dump_bytes']>0 and v['original_removed_before_restore'] is True,'native_transport_not_proven')
    need(g['restore_equal']['verdict']=='PASS' and g['frozen_authority_retained']['evidence']['target_activation'] is False and g['target_identity_and_effect_reconciliation']['evidence']['target_closed'] is True,'native_restore_gate')
    need(m['capture_gate']['evidence']['fixture_capture_eligible'] is False and m['no_emergency_kristal_or_reconciliation']['verdict']=='PASS','emergency_publication_not_refused')
    for facts in (g['independent_committed_fence']['evidence'],m['emergency_committed_fence']['evidence']):
        for role in fence_resume.ROLES:
            a=facts[role]['finish_attempts']
            need(1<=len(a)<=3 and a[-1]['outcome']=='FENCED' and all(x['outcome']=='TERMINATION_NOT_CONFIRMED' for x in a[:-1]) and facts[role]['sessions_after']==0,'retry_evidence_missing')
        need(facts['audit']['events']==4 and facts['audit']['subjects']==2 and facts['audit']['prepared_transactions']==0,'retry_audit_missing')
    return {'inherited_durable_adapter':out,'secure_native_captures':len(calls),'emergency_capture':False,'target_activation':False,'scoped_finish_retry_policy':True}
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');a=p.parse_args()
    a.workspace=a.workspace.absolute();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10g/1','revision':'R2','status':'BLOCKED_OR_INCOMPLETE','started_at':f.e.r2.utc(),'checks':{},'full_owner_gates':'NOT_RUN_FULL_OWNER_SCOPE','limits':['fixture only, no owner code or live deployment modified','keyring process memory only, no KMS or persistent custody; no restart recovery of keys','random nonces; no production per-key usage limits or durable nonce accounting','public metadata and ciphertext length visible; plaintext in isolated temporary authoring/import/database; no secure erasure','trusted local filesystem root, fixed local names, no hostile same-user filesystem writer','atomic visibility/no overwrite tested with process exits, not power loss; Windows directory flush not qualified','no physically independent witness or protection against simultaneous authority and key rollback','no production wire format, real external provider reconciliation, active KSM or target activation']}
    start=time.monotonic();verified=False;ck=lambda name,fn:q.check(r,name,fn)
    try:
        ck('pack_integrity',lambda:f.e.adopt.verify_manifest(HERE))
        ck('base10f_integrity',lambda:f.e.adopt.verify_manifest(BASE));ck('base10e_integrity',lambda:f.e.adopt.verify_manifest(f.e.HERE))
        ck('r1_partial_evidence',prior_r1);ck('fence_retry_policy_tests',fence_retry_tests);ck('10f_native_evidence',previous);ck('10e_native_evidence',f.previous);ck('ksm_candidate_provenance',f.ksm.validate)
        ck('owner_pins_before',lambda:owners(a.workspace));verified=True
        ck('direct_node_crypto_runtime',q.node_runtime_facts)
        env=q.clean_env();f.ksm.fixture_environment(env)
        aead=enc.Aead(q.node(),env);secure.AEAD=aead
        ck('crypto_key_publication_and_crash_tests',lambda:run_tests(aead,env))
        with q.stage_directory(r) as w:
            st=w/'staged';ck('stage_owner_runtime',lambda:f.stage(a.workspace,st))
            toolroot=w/'tools';ck('pinned_kristal_tools',lambda:f.c.stage_tools(a.workspace,f.ksm.pins(),toolroot))
            env={**env,'PYTHONPATH':os.pathsep.join(str(toolroot/'Kristal'/repo) for repo in ('KristalDiag','Kristal-Manager'))}
            ck('ksm_static_and_environment_review',lambda:f.ksm_static(st));ck('owner_drift_collector_tests',f.owner_drift_tests)
            ck('reconciliation_r3_tests',lambda:f.reconciliation_tests(a.workspace))
            ck('inherited_08_codec_vector',lambda:f.legacy_codec_vector(w/'legacy-vector'))
            ck('inherited_kristal_codec_and_effect_policy',lambda:f.vector(w/'vector',toolroot,env))
            ck('secure_kristal_vector',lambda:secure_vector(w/'secure-vector',toolroot,env))
            ck('secure_bridge_transport_vector',lambda:bridge_vector(w/'bridge-vector',toolroot,env))
            if not a.preflight:
                ck('docker_cli',lambda:f.e.require(shutil.which('docker'),'Docker CLI absent'))
                ck('native_10f_with_secure_publication',lambda:native(r,a.workspace,st,w,toolroot,env))
        r['status']=PASS_PREFLIGHT if a.preflight else PASS_NATIVE
    except (Exception,KeyboardInterrupt) as err:
        r['error']=q.error_facts(err)
        if isinstance(err,f.c.ToolFailure):r['error'].update({'tool_stage':err.stage,'exit_code':err.exit_code})
        r['error']['location']=[{'file':Path(t.filename).name,'line':t.lineno,'function':t.name} for t in traceback.extract_tb(err.__traceback__)[-5:]]
    finally:
        if verified:
            try:ck('owner_pins_after',lambda:owners(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        groups=[r['checks']]+[r[n]['checks'] for n in ('graceful','emergency') if n in r]
        if any(v.get('verdict')=='FAIL' for g in groups for v in g.values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=f.e.r2.utc()
        dest=a.out/('Kristal_Operations_Lot10G_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
            z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False))
            z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return int(r['status']=='BLOCKED_OR_INCOMPLETE')
if __name__=='__main__':raise SystemExit(main())
