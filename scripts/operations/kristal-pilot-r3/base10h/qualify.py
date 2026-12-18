"""10H qualification, original 10G R2 kept verbatim; no production activation."""
from __future__ import annotations
import argparse,ast,contextlib,importlib.util,json,os,shutil,sys,time,traceback,uuid,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent;BASE=HERE/'base10g'
sys.path.insert(0,str(BASE))
spec=importlib.util.spec_from_file_location('base10g_qualify',BASE/'qualify.py')
g=importlib.util.module_from_spec(spec);sys.modules[spec.name]=g;spec.loader.exec_module(g)
sys.path.insert(0,str(HERE))
import persistent_cycle as pc
import test_custody
import custody_common
f=g.f;q=g.q;enc=g.enc
PASS_PREFLIGHT='KRISTAL_PERSISTENT_CUSTODY_PREFLIGHT_PASS_NATIVE_NOT_RUN'
PASS_NATIVE='KRISTAL_PERSISTENT_CUSTODY_FIXTURE_PASS_PRODUCTION_BLOCKED'
PROOF=HERE/'proofs/Kristal_Operations_Lot10G_Result_f722ec4c94d7.zip'
def need(ok,label):
    if not ok:raise q.ProbeFailure(label)
for module in (pc,custody_common):
    for n in ast.walk(ast.parse(Path(module.__file__).read_text(encoding='utf8'))):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='need' and len(n.args)==2 and isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str):q.SAFE_MESSAGES.add(n.args[1].value)
def previous():
    need(enc.digest(PROOF.read_bytes())=='ff37df63f9122484cd6b9215873776dc9df2d5fed4da2f3a3caa2cc1aa2295fd','10g_evidence_sha')
    with zipfile.ZipFile(PROOF) as z:
        need(z.testzip() is None,'10g_evidence_corrupt');r=json.loads(z.read('report.json'))
    groups=[r['checks'],r['graceful']['checks'],r['emergency']['checks']]
    need(r['revision']=='R2' and r['status']==g.PASS_NATIVE and [len(x) for x in groups]==[38,58,44] and all(v['verdict']=='PASS' for x in groups for v in x.values()),'10g_evidence_scope')
    need(r['checks']['pack_integrity']['evidence']==305==f.e.adopt.verify_manifest(BASE) and r['checks']['owner_pins_before']['evidence']==542==r['checks']['owner_pins_after']['evidence'],'10g_exact_pins')
    need(r['checks']['crypto_key_publication_and_crash_tests']['evidence']['passed']==39 and r['checks']['fence_retry_policy_tests']['evidence']['passed']==13 and r['checks']['native_10f_with_secure_publication']['evidence']['secure_native_captures']==1,'10g_security_evidence')
    need(r['emergency']['checks']['capture_gate']['evidence']['fixture_capture_eligible'] is False,'10g_emergency_evidence')
    return {'checks':140,'owner_pins':542,'pack_pins':305,'revision':'R2','status':r['status']}
def run_custody(aead):
    ev=test_custody.run(aead)
    if ev['tests']!=31 or ev['passed']!=31 or ev['failures'] or ev['skips'] or ev['joint_rollback']!='LIMIT_OBSERVED':
        raise q.ProbeFailure('persistent_custody_tests_failed',**ev)
    ev['functional_pass']=30;ev['expected_limit_observations']=1
    return ev
def security_evidence(v):
    ev=v['security'];c=ev['custody']
    need(v['original_archive_and_authoring_removed_before_import'] is True and v['restoration_input']=='AUTHENTICATED_ROTATED_PUBLICATION','secure_import_missing')
    need(ev['scheme']=='AES-256-GCM' and ev['key_storage']=='ENCRYPTED_PERSISTENT_FIXTURE' and ev['archive_sha256']==v['archive_sha256'],'persistent_evidence_binding')
    need(all(ev[k] is True for k in ('per_archive_dek','binding_external_to_envelope','old_decrypt_only_tested','retired_key_refused','old_envelope_preserved','new_envelope_decrypted_after_retirement')),'secure_rotation_missing')
    for key in ('initial','rotated'):
        p=ev[key]
        need(p['create_only'] is True and p['file_fsync'] is True and p['readback'] is True and p['directory_fsync']==('NOT_QUALIFIED_WINDOWS_DIRECTORY_FLUSH' if os.name=='nt' else 'FSYNC_OBSERVED'),'publication_evidence_missing')
    need(ev['initial']['envelope_sha256']!=ev['rotated']['envelope_sha256'],'publication_rotation_equal')
    need(c['ring_revision']==5 and enc.hexmatch(enc.HEX,c['witness_head']) and c['one_shot_custodian_calls']>=19,'persistent_revision')
    need(all(c[k] is True for k in ('fresh_process_recovery','old_publication_refused_before_retirement','separate_witness_process','separate_fixture_credentials','master_key_fixture_file')) and c['physical_independence'] is False and c['target_activation'] is False,'persistent_scope_evidence')
    need(c['real_archive_negative_checks']=={k:True for k in ('missing_master','missing_witness','ring_rollback','witness_rollback')},'persistent_negative_evidence')
    return ev
@contextlib.contextmanager
def persistent():
    old=g.secure.protect;original=g.security_evidence
    g.secure.protect=pc.protect;g.security_evidence=security_evidence
    try:yield
    finally:g.secure.protect=old;g.security_evidence=original
def secure_vector(w,toolroot,env):
    with persistent():return g.secure_vector(w,toolroot,env)
def bridge_vector(w,toolroot,env):
    with persistent():return g.bridge_vector(w,toolroot,env)
def native(r,root,st,w,toolroot,env):
    with persistent():out=g.native(r,root,st,w,toolroot,env)
    v=r['graceful']['checks']['kristal_roundtrip']['evidence'];ev=security_evidence(v)
    need(out['secure_native_captures']==1 and out['emergency_capture'] is False and out['target_activation'] is False,'native_custody_scope')
    return {**out,'persistent_custody':ev['custody']}
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');a=p.parse_args()
    a.workspace=a.workspace.absolute();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10h/1','revision':'R1','status':'BLOCKED_OR_INCOMPLETE','started_at':f.e.r2.utc(),'checks':{},'full_owner_gates':'NOT_RUN_FULL_OWNER_SCOPE','limits':['fixture only; no owner code, live deployment or production secrets','encrypted persistent KEKs; randomly generated master and witness MAC credentials in separate local files, not OS KMS, HSM or physically isolated identities','same host and OS principal trusted; no protection against hostile privileged or same-user process','independent process and local state, no independently durable external root; matching joint rollback of ring and witness demonstrated as a limitation','single checkpoint and one admitted publication per active key; not a general backup catalog','strict unresolved INTENT refusal; manual recovery/repair protocol not implemented','local pipe responses with request nonce, not an authenticated remote protocol; no guarantee against concurrent hostile process','public metadata and plaintext temporary construction/import/database; no secure erasure','file sync and local SQLite EXTRA; no power-loss qualification or Windows directory flush','no production provider reconciliation, active KSM or target activation']}
    start=time.monotonic();verified=False;ck=lambda name,fn:q.check(r,name,fn)
    try:
        ck('pack_integrity',lambda:f.e.adopt.verify_manifest(HERE))
        ck('base10g_integrity',lambda:f.e.adopt.verify_manifest(BASE));ck('base10f_integrity',lambda:f.e.adopt.verify_manifest(g.BASE));ck('base10e_integrity',lambda:f.e.adopt.verify_manifest(f.e.HERE))
        ck('10g_native_evidence',previous);ck('10f_native_evidence',g.previous);ck('10e_native_evidence',f.previous);ck('ksm_candidate_provenance',f.ksm.validate)
        ck('owner_pins_before',lambda:g.owners(a.workspace));verified=True
        ck('direct_node_crypto_runtime',q.node_runtime_facts)
        env=q.clean_env();f.ksm.fixture_environment(env)
        aead=enc.Aead(q.node(),env);g.secure.AEAD=aead
        ck('fence_retry_policy_tests',g.fence_retry_tests)
        ck('crypto_key_publication_and_crash_tests',lambda:g.run_tests(aead,env))
        ck('persistent_custody_and_witness_tests',lambda:run_custody(aead))
        with q.stage_directory(r) as w:
            st=w/'staged';ck('stage_owner_runtime',lambda:f.stage(a.workspace,st))
            toolroot=w/'tools';ck('pinned_kristal_tools',lambda:f.c.stage_tools(a.workspace,f.ksm.pins(),toolroot))
            env={**env,'PYTHONPATH':os.pathsep.join(str(toolroot/'Kristal'/repo) for repo in ('KristalDiag','Kristal-Manager'))}
            ck('ksm_static_and_environment_review',lambda:f.ksm_static(st));ck('owner_drift_collector_tests',f.owner_drift_tests)
            ck('reconciliation_r3_tests',lambda:f.reconciliation_tests(a.workspace));ck('inherited_08_codec_vector',lambda:f.legacy_codec_vector(w/'legacy-vector'));ck('inherited_kristal_codec_and_effect_policy',lambda:f.vector(w/'vector',toolroot,env))
            ck('persistent_secure_kristal_vector',lambda:secure_vector(w/'secure-vector',toolroot,env))
            ck('persistent_bridge_transport_vector',lambda:bridge_vector(w/'bridge-vector',toolroot,env))
            if not a.preflight:
                ck('docker_cli',lambda:f.e.require(shutil.which('docker'),'Docker CLI absent'))
                ck('native_10g_with_persistent_custody',lambda:native(r,a.workspace,st,w,toolroot,env))
        r['status']=PASS_PREFLIGHT if a.preflight else PASS_NATIVE
    except (Exception,KeyboardInterrupt) as err:
        r['error']=q.error_facts(err)
        if isinstance(err,f.c.ToolFailure):r['error'].update({'tool_stage':err.stage,'exit_code':err.exit_code})
        r['error']['location']=[{'file':Path(t.filename).name,'line':t.lineno,'function':t.name} for t in traceback.extract_tb(err.__traceback__)[-5:]]
    finally:
        if verified:
            try:ck('owner_pins_after',lambda:g.owners(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        groups=[r['checks']]+[r[n]['checks'] for n in ('graceful','emergency') if n in r]
        if any(v.get('verdict')=='FAIL' for group in groups for v in group.values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=f.e.r2.utc()
        dest=a.out/('Kristal_Operations_Lot10H_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
            z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False))
            z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return int(r['status']=='BLOCKED_OR_INCOMPLETE')
if __name__=='__main__':raise SystemExit(main())
