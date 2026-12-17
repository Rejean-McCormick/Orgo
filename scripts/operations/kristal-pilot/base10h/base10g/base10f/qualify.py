"""Lot 10F: batch qualification; source refs read-only; native target remains closed."""
from __future__ import annotations
import argparse,ast,hashlib,re,importlib.util,json,os,shutil,sys,time,uuid,zipfile,traceback,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'base10e'))
spec=importlib.util.spec_from_file_location('base10e_qualify',HERE/'base10e/qualify.py')
e=importlib.util.module_from_spec(spec);sys.modules[spec.name]=e;spec.loader.exec_module(e)
sys.path.insert(0,str(HERE))
import conservation as c
import reconcile as rec
import native_bridge as bridge
import native_f
import convergence as ksm
q=e.q
for module in (c,rec,bridge,native_f,ksm):
    for node in ast.walk(ast.parse(Path(module.__file__).read_text(encoding='utf8'))):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in ('need','require') and len(node.args)==2 and isinstance(node.args[1],ast.Constant) and isinstance(node.args[1].value,str):
            q.SAFE_MESSAGES.add(node.args[1].value)
PROOF=HERE/'proofs/Kristal_Operations_Lot10E_Result_1004f440e06b.zip'
PROOF_SHA='7c101ebe589da7543c8fefc01636000c30e8151ec6d0c36dcbb7a026a1a1e569'
def previous():
    c.need(c.sha(PROOF.read_bytes())==PROOF_SHA,'10e_proof_hash')
    with zipfile.ZipFile(PROOF) as z:
        c.need(z.testzip() is None,'10e_proof_corrupt');r=json.loads(z.read('report.json'))
    groups=[r['checks'],r['graceful']['checks'],r['emergency']['checks']]
    c.need(r['status']=='DURABLE_AUTHORITY_FIXTURE_PASS_PRODUCTION_BLOCKED' and r['revision']=='R3' and [len(g) for g in groups]==[31,52,43] and all(v['verdict']=='PASS' for g in groups for v in g.values()),'10e_proof_scope')
    c.need(r['checks']['owner_pins_before']['evidence']==540==r['checks']['owner_pins_after']['evidence'],'10e_proof_pins')
    c.need(r['graceful']['checks']['capture_gate']['evidence']['fixture_capture_eligible'] is True and r['emergency']['checks']['capture_gate']['evidence']['fixture_capture_eligible'] is False,'10e_capture_gate')
    return {'status':r['status'],'checks':126,'owner_pins':540}
def legacy_codec_vector(w):
    # Exact original codec/schema, immutable under base10e pack manifest.
    import codec
    w.mkdir()
    blobs={p:b'NOT A PG DUMP:\x00\xff' if p=='database/orgo.dump' else b'{"fixture":true}' if p=='evidence/source.json' else b'fixture\x00\xff' for p in codec.ITEMS}
    meta={'contract_id':'orgo.recovery-point','contract_version':'0.1-draft','fixture_only':True,'owner':'orgo','instance_id':'fictional-orgo-lot08','scope':'full-instance-fixture','checkpoint_id':uuid.uuid4().hex,'captured_at':'2026-12-16T00:00:00Z','capture_protocol':'offline-synthetic/1','source_revision':'0'*64,'application_version':'0.2.0','postgres_major':16,'server_version':'16.13','pg_dump_version':'16.13','pg_restore_version':'16.13','coverage':['binary-codec-vector-only'],'exclusions':['production-data','application-runtime','cluster-roles-and-credentials','activation','production-encryption'],'prerequisites':['pinned-orgo-migrations','postgresql-16','isolated-empty-target','trusted-local-checkpoint-reference'],'payload_kind':'binary-codec-vector'}
    manifest=codec.make(meta,blobs)
    from kristaldiag.v9 import logical_artifact_commitment
    art={'schema_version':'9.0','artifact_type':'kristal_logical_artifact','artifact_id':'urn:fixture:orgo:'+meta['checkpoint_id'],'logical_contract':codec.CONTRACT,'payload':manifest}
    art['logical_commitment']=logical_artifact_commitment(art);ref=c.ref(art)
    desc=codec.descriptor(manifest,blobs,ref)
    for key,raw in {**blobs,'manifest.json':codec.canon(manifest)}.items():c.put(w/(codec.BASE+key),raw)
    m,reconstructed=codec.decode(w,desc,ref,manifest)
    c.need(m==manifest and reconstructed==blobs,'legacy_codec_vector')
    return {'legacy_codec':'unchanged','members':len(blobs),'vector':'NON_POSTGRES_BINARY'}
def vector(w,tools,env):
    binding={'checkpoint_id':'vector-01','instance':'fixture-vector','generation':1,'revision':1,'utc':'2026-12-16T00:00:00Z'}
    blobs={k:b'vector\x00\xff' if k!='snapshot.json' else b'{"opaque-vector":true}' for k in c.MEMBERS}
    data,expected,root,ev=c.build_roundtrip(w,tools,binding,blobs,{'postgres':'NON_POSTGRES_VECTOR'},env)
    c.need(data==blobs,'vector_bytes')
    negatives={}
    def refused(label,mutate):
        dest=w/('negative-'+label);shutil.copytree(root,dest);ex=json.loads(json.dumps(expected))
        try:
            mutate(dest,ex)
            try:c.decode(dest,ex)
            except (ValueError,KeyError,TypeError,OSError):negatives[label]='PASS'
            else:raise ValueError('negative_accepted_'+label)
        finally:shutil.rmtree(dest)
    def mat(dest,change):
        p=next((dest/'materializations/v9/manifests').glob('*.json'));old=c.read(p);change(old);raw=c.encode(old);p.write_bytes(raw)
        # Keep registered and built descriptor consistent to exercise actual decoder checks.
        p=next((dest/'build/v9/materializations').glob('imported-*.json'));p.write_bytes(raw)
    refused('altered_dump',lambda p,e:(p/'payload/database.dump').write_bytes(b'wrong'))
    refused('missing_dump',lambda p,e:(p/'payload/database.dump').unlink())
    refused('extra_member',lambda p,e:(p/'payload/extra.bin').write_bytes(b'x'))
    refused('duplicate_segment',lambda p,e:mat(p,lambda d:d['segments'].append(d['segments'][0])))
    refused('missing_segment',lambda p,e:mat(p,lambda d:d['segments'].pop()))
    refused('extra_segment',lambda p,e:mat(p,lambda d:d['segments'].append({**d['segments'][0],'segment_key':'surplus'})))
    refused('unsafe_locator',lambda p,e:mat(p,lambda d:d['segments'][0]['blob'].update(locator='../secret')))
    refused('wrong_scope_binding',lambda p,e:e['binding'].update(instance='wrong'))
    refused('wrong_artifact_commitment',lambda p,e:e['artifact'].update(digest='sha256:'+'0'*64))
    refused('wrong_state_commitment',lambda p,e:e['state'].update(digest='sha256:'+'0'*64))
    refused('wrong_materialization_profile',lambda p,e:mat(p,lambda d:d.update(profile='kristal.materialization/other/1')))
    refused('altered_canonical_manifest',lambda p,e:(p/'canon/operations/recovery.json').write_bytes(b'{}'))
    refused('altered_external_member',lambda p,e:(p/'payload/attachments/email-a.bin').write_bytes(b'wrong'))
    refused('wrong_segment_size',lambda p,e:mat(p,lambda d:d['segments'][0]['blob'].update(size=0)))
    # Pure planning tests, including uncertain outcomes; no provider call.
    result=rec.effect_plan({'outbox_messages':{'PENDING':2,'PROCESSING':1,'SUCCEEDED':3,'DEAD':1},'integration_operations':{'PENDING':1,'RUNNING':2,'SUCCEEDED':3,'FAILED':1}})
    c.need(result['states']['outbox_messages']['PROCESSING']['action']=='UNCERTAIN_NO_RETRY' and result['states']['integration_operations']['RUNNING']['action']=='UNCERTAIN_NO_RETRY' and result['activation']=='BLOCKED' and not result['auto_retry'],'effect_plan_uncertain')
    for bad in ({'outbox_messages':{'UNKNOWN':1},'integration_operations':{}},{'outbox_messages':{'PENDING':0},'integration_operations':{}},{'outbox_messages':{'PENDING':True},'integration_operations':{}},{}):
        try:rec.effect_plan(bad)
        except ValueError:pass
        else:raise ValueError('invalid_effect_plan_accepted')
    return {'vector':'NON_POSTGRES_BINARY','roundtrip':ev,'negative_codec_tests':negatives,'effect_planning_tests':5}
def owner_drift_tests():
    import test_owner_check as tests
    import io
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(tests.OwnerCheckTests)
    result=unittest.TextTestRunner(stream=io.StringIO(),verbosity=0).run(suite)
    bad_skips=[t.id() for t,_ in result.skipped if not t.id().endswith('.test_link_no_content')]
    if not result.wasSuccessful() or result.testsRun!=5 or bad_skips:
        raise q.ProbeFailure('owner_drift_test_failed',tests_run=result.testsRun,failures=[t.id().rsplit('.',1)[-1] for t,_ in result.failures+result.errors],unexpected_skips=bad_skips)
    return {'passed':result.testsRun-len(result.skipped),'skip_link_creation_unavailable':len(result.skipped)}
def reconciliation_tests(root):
    import test_reconcile as tests
    import io
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(tests.ReconcileTests)
    names=[t.id().rsplit('.',1)[-1] for t in suite]
    result=unittest.TextTestRunner(stream=io.StringIO(),verbosity=0).run(suite)
    if not result.wasSuccessful() or result.testsRun!=len(names):
        raise q.ProbeFailure('reconciliation_r3_test_failed',failures=[t.id().rsplit('.',1)[-1] for t,_ in result.failures+result.errors],tests_run=result.testsRun)
    return {'passed':result.testsRun,'test_names':names,'schema_inventory':tests.schema_inventory(root),'kind':'MOCKED_SQL_TRANSPORT_AND_STATIC_SCHEMA'}
def owners(root):
    return e.adopt.verify_state(root,ksm.pins())
def stage(root,st):
    # Only the current staging inventory changes; the exact inherited code and historical pins stay intact.
    original=e.d.PINS;e.d.PINS=ksm.pins()
    try:return e.d.stage(root,st,False)
    finally:e.d.PINS=original
def ksm_static(st):
    import subprocess
    src=st/'apps/api/src'
    worker=(src/'worker.ts').read_text(encoding='utf8')
    publish=(src/'orgo/modules/integrations/ksm-impact.service.ts').read_text(encoding='utf8')
    c.need("if (process.env.KSM_IK_ROUTES_FILE" in worker and "await runUnit(requireWorker, () =>" in worker and "publishKsmTaskEvents(db, app.get(Commands), app.get(OperationsService))" in worker,'ksm_worker_unit_missing')
    c.need("await requireWorker();" in publish and "await commands.run(ctx,KSM_OPERATION,input,tx=>operations.request(ctx,input,key,tx))" in publish,'ksm_write_gate_missing')
    c.need('DrainClosing || error instanceof AdmissionDenied' in worker and "drain.state === 'UNCERTAIN'" in worker,'ksm_drain_error_gate')
    env=q.clean_env();facts=ksm.fixture_environment(env)
    # Execute the actual pinned architecture checker; no npm or Prisma required here.
    proc=subprocess.run([q.node(),str(st/'scripts/check-architecture.mjs')],cwd=st,env=env,capture_output=True,timeout=40)
    if proc.returncode or b'Architecture checks passed.' not in proc.stdout:
        raise q.ProbeFailure('ksm_architecture_static_failure',exit_code=proc.returncode)
    return {**facts,'architecture':True,'worker_admitted_unit_reviewed':True,'each_command_gate_reviewed':True,'active_ksm_not_qualified':True}
def native(r,root,st,w,toolroot,env):
    import subprocess
    bridge.base=e;bridge.tools=toolroot;bridge.environment=env;bridge.current_pins=ksm.pins()
    original=e.d.native_d.run_scenario;e.d.native_d.run_scenario=native_f.run_scenario
    original_loader=e.r2.loader
    old_make=e.DurableBatch.make;had_make='make' in e.DurableBatch.__dict__
    def checked_make(self,*args,**kwargs):
        value=old_make(self,*args,**kwargs);ksm.fixture_environment(value);return value
    def loader(stage):
        flags=original_loader(stage)
        def inactive_probe():
            clean=q.clean_env();ksm.fixture_environment(clean)
            result=subprocess.run([q.node(),*flags,str(HERE/'ksm_fixture_gate.cjs'),str(stage/'apps/api/dist')],cwd=HERE,env=clean,capture_output=True,timeout=40)
            if result.returncode or b'OPS10F_KSM_INACTIVE_OK' not in result.stdout:
                match=re.search(rb'OPS10F_KSM_INACTIVE_FAIL (environment|module_load|disabled_registry|noop_publication|registry_schema|endpoint_policy|adapter_refusals|network_count)\b',result.stderr)
                raise q.ProbeFailure('ksm_inactive_runtime_failed',exit_code=result.returncode,step=match[1].decode() if match else 'unrecognized')
            return {'compiled_owner_modules':True,'registry_disabled':True,'zero_db_or_commands_access':True,'zero_network_calls':True,'ksm_without_route_refused':True,'legacy_unconfigured_refused':True,'mislabelled_demo_refused':True,'endpoint_validation':True,'active_ksm_not_qualified':True}
        q.check(r,'ksm_compiled_inactive_gate',inactive_probe)
        return flags
    e.r2.loader=loader;e.DurableBatch.make=checked_make
    try:return e.native(r,root,st,w)
    finally:
        e.d.native_d.run_scenario=original;e.r2.loader=original_loader
        if had_make:e.DurableBatch.make=old_make
        else:del e.DurableBatch.make
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');a=p.parse_args()
    a.workspace=a.workspace.absolute();a.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10f/1','revision':'R3K','status':'BLOCKED_OR_INCOMPLETE','started_at':e.r2.utc(),'checks':{},'full_owner_gates':'NOT_RUN_FULL_OWNER_SCOPE','limits':['same fixture host, no production witness independence','owner contract 0.1-draft; refreshed fixture codec, not a registered production wire schema','no real provider calls, credential rotation, live email storage integration or activation','unencrypted ephemeral synthetic fixture only; no durable publication qualified','reconciliation performed as fixture administrator on closed target; minimum privileges not qualified','no real application use of target credentials; SQL reconciliation and source immutability only','KSM reviewed candidate; active KSM routing, HTTP exception and delivery not qualified']}
    start=time.monotonic();verified=False;ck=lambda k,fn:q.check(r,k,fn)
    try:
        ck('pack_integrity',lambda:e.adopt.verify_manifest(HERE));ck('base10e_integrity',lambda:e.adopt.verify_manifest(e.HERE))
        ck('10e_native_evidence',previous);ck('ksm_candidate_provenance',ksm.validate);ck('owner_pins_before',lambda:owners(a.workspace));verified=True
        with q.stage_directory(r) as w:
            st=w/'staged';ck('stage_owner_runtime',lambda:stage(a.workspace,st))
            toolroot=w/'tools';ck('pinned_kristal_tools',lambda:c.stage_tools(a.workspace,ksm.pins(),toolroot))
            env={**q.clean_env(),'PYTHONPATH':os.pathsep.join(str(toolroot/'Kristal'/repo) for repo in ('KristalDiag','Kristal-Manager'))}
            ck('ksm_static_and_environment_review',lambda:ksm_static(st));ck('owner_drift_collector_tests',owner_drift_tests);ck('reconciliation_r3_tests',lambda:reconciliation_tests(a.workspace));ck('inherited_08_codec_vector',lambda:legacy_codec_vector(w/'legacy-vector'));ck('kristal_codec_vector_and_effect_policy',lambda:vector(w/'vector',toolroot,env))
            if not a.preflight:
                ck('docker_cli',lambda:e.require(shutil.which('docker'),'Docker CLI absent'))
                ck('native_10e_with_kristal_and_reconciliation',lambda:native(r,a.workspace,st,w,toolroot,env))
                for name,keys in [('graceful',('kristal_roundtrip','external_reconstruction','target_identity_and_effect_reconciliation','frozen_authority_retained')),('emergency',('no_emergency_kristal_or_reconciliation',))]:
                    c.need(all(r[name]['checks'].get(k,{}).get('verdict')=='PASS' for k in keys),'native_extended_inventory')
        r['status']='KRISTAL_RECONCILIATION_PREFLIGHT_PASS_NATIVE_NOT_RUN' if a.preflight else 'KRISTAL_RECONCILIATION_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except (Exception,KeyboardInterrupt) as err:
        r['error']=q.error_facts(err)
        if isinstance(err,c.ToolFailure):r['error'].update({'tool_stage':err.stage,'exit_code':err.exit_code})
        # Allow only known fixture stage diagnostics and code line; never raw exception strings.
        tb=traceback.extract_tb(err.__traceback__)
        r['error']['location']=[{'file':Path(t.filename).name,'line':t.lineno,'function':t.name} for t in tb[-4:]]
    finally:
        if verified:
            try:ck('owner_pins_after',lambda:owners(a.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        groups=[r['checks']]+[r[n]['checks'] for n in ('graceful','emergency') if n in r]
        if any(v.get('verdict')=='FAIL' for g in groups for v in g.values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=e.r2.utc()
        dest=a.out/('Kristal_Operations_Lot10F_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
            z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False))
            z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return int(r['status']=='BLOCKED_OR_INCOMPLETE')
if __name__=='__main__':raise SystemExit(main())
