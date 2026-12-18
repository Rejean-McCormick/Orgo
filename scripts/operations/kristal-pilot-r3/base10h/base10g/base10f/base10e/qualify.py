"""10E batch: durable local witness tests and exact adopted runtime native integration."""
from __future__ import annotations
import argparse,ast,hashlib,json,os,re,shutil,subprocess,sys,time,uuid,zipfile,tempfile,unittest
from result_collector import run_suite,validate,safe_facts
from pathlib import Path
from harness import *
HERE=Path(__file__).resolve().parent
require=adopt.require
PINS=adopt.AFTER
PROOF=HERE/'preuves/Kristal_Operations_Lot10D2_Result_cdde7903bfa6.zip'
PROOF_SHA='417eb9a625d27702c3a260d063fab2fbc23b62efd91e9489deafa308129996d1'
for n in ast.walk(ast.parse(Path(__file__).read_text())):
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='require' and len(n.args)==2 and isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str):q.SAFE_MESSAGES.add(n.args[1].value)
def previous():
    require(adopt.sha(PROOF)==PROOF_SHA,'10D2 proof hash differs')
    with zipfile.ZipFile(PROOF) as z:
        require(z.testzip() is None,'10D2 proof corrupt');r=json.loads(z.read('report.json'))
    require(r['status']=='FIXTURE_DRAIN_CODE_ADOPTION_PASS_PRODUCTION_BLOCKED' and r['initial_state']=='BASELINE' and r['final_state']=='ADOPTED','10D2 adoption missing')
    require(len(r['checks'])==20 and len(r['candidate']['checks'])==30 and all(x['verdict']=='PASS' for g in (r['checks'],r['candidate']['checks']) for x in g.values()),'10D2 evidence incomplete')
    require(r['checks']['adoption']['evidence']==540 and r['checks']['backup_integrity']['evidence']==13 and r['owner_full_gates']=='NOT_RUN_FULL_OWNER_SCOPE','10D2 evidence scope differs')
    return {'checks':50,'pins':540,'state':'ADOPTED'}
def owners(root):
    require(len(PINS)==540,'owner pin count differs')
    return adopt.verify_state(root,PINS)
def stage(root,st):
    # Exact adopted 10D source, no overlay and no owner changes.
    old=d.PINS;d.PINS=PINS
    try:return d.stage(root,st,False)
    finally:d.PINS=old
def collector_tests():
    suite=unittest.defaultTestLoader.loadTestsFromName('test_result_collector.CollectorTests')
    names=[t.id() for t in suite]
    require(len(names)==10,'collector test inventory differs')
    result=run_suite(suite)
    try:validate(result,names,0)
    except ValueError as e:raise q.ProbeFailure('10e_collector_test_failure',tests=safe_facts(result,names),category=str(e))
    return 10
def service_tests(core):
    env={**q.clean_env(),'OPS10E_CORE':str(core.resolve())}
    # Exact reviewed test definitions, not a count derived from stdout.
    source=ast.parse((HERE/'test_10e.py').read_text(encoding='utf8'))
    classes=[n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='Qualification']
    require(len(classes)==1,'service class inventory differs')
    expected=sorted('test_10e.Qualification.'+n.name for n in classes[0].body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_'))
    require(len(expected)==19 and len(set(expected))==19,'service test inventory differs')
    with tempfile.TemporaryDirectory(prefix='ops10e-r2-') as w:
        report=Path(w)/'service_tests.json'
        result=subprocess.run([sys.executable,'-B',str(HERE/'run_service_tests.py'),str(report)],cwd=HERE,env=env,capture_output=True,timeout=240)
        try:
            if report.stat().st_size>65536:raise ValueError('structured_size')
            payload=json.loads(report.read_text(encoding='utf8'))
        except (OSError,ValueError):
            raise q.ProbeFailure('10e_service_result_missing_or_invalid',exit_code=result.returncode)
        try:times=validate(payload,expected,result.returncode)
        except ValueError as e:
            raise q.ProbeFailure('10e_service_test_failure',tests=safe_facts(payload,expected),exit_code=result.returncode,category=str(e))
    return {'passed':18,'expected_limit_observed':1,'collector':'structured-unittest/1','tests':{k.rsplit('.',1)[1]:{'verdict':'EXPECTED_JOINT_ROLLBACK_LIMIT' if k.endswith('.test_joint_rollback_limitation') else 'PASS','elapsed_ms':times[k]} for k in expected}}
def native(r,root,st,w):
    old=r2.Batch;previous_checkpoint=d.native_d.checkpoint
    DurableBatch.records=[]
    def checkpoint(facts):
        return DurableBatch.current_batch.capture(facts)
    r2.Batch=DurableBatch;d.native_d.checkpoint=checkpoint
    try:d.native(r,root,st,w)
    finally:
        r['durable_adapter_observations']=list(DurableBatch.records)
        r2.Batch=old;d.native_d.checkpoint=previous_checkpoint;DurableBatch.current_batch=None
    require(len(DurableBatch.records)==2 and DurableBatch.records[0]['capture'] is True and DurableBatch.records[0]['witness_committed'] is True and DurableBatch.records[1]=={'capture':False,'witness_loss':True},'durable native capture evidence differs')
    return DurableBatch.records
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');args=p.parse_args()
    args.workspace=args.workspace.absolute();args.out.mkdir(parents=True,exist_ok=True)
    r={'format':'operations-lot10e/1','revision':'R3','status':'BLOCKED_OR_INCOMPLETE','started_at':r2.utc(),'checks':{},'full_gates':{f'R10E-{i:02d}':'NOT_RUN_FULL_OWNER_SCOPE' for i in range(1,11)},'limits':['same host, filesystem and OS identity; no physical witness independence','joint authority+witness rollback undetected; HMAC key accessible to fixture administrator','loopback transport and ephemeral signer; not production key storage or TLS','trusted fixture control supplies SQL observations and capture facts; no autonomous fencing','successor remains RESTORE_CLOSED, never automatically activated','no real external effects reconciliation, no Kristal archive, no production deployment']}
    start=time.monotonic();ck=lambda k,f:q.check(r,k,f);verified=False
    try:
        ck('pack_integrity',lambda:adopt.verify_manifest(HERE));ck('base10d2_integrity',lambda:adopt.verify_manifest(adopt.HERE));ck('base10d_integrity',d.pack);ck('base10d2_plan',adopt.validate_plan);ck('10d2_adoption_evidence',previous)
        ck('owner_pins_before',lambda:owners(args.workspace));verified=True
        ck('result_collector_tests',collector_tests);ck('inherited_drain_harness',d.tests)
        with q.stage_directory(r) as w:
            st=w/'staged';ck('stage_exact_adopted_runtime',lambda:stage(args.workspace,st))
            core=st/'apps/api/src/orgo/platform/protected-protocol.ts'
            ck('protocol_tests_source',lambda:r2.core_tests(core,True));ck('authority_tests_source',lambda:r2.authority_tests(core,True))
            ck('drain_tests_source',lambda:d.drain_tests(st));ck('drain_transport_source',lambda:d.drain_transport(st))
            ck('durable_services',lambda:service_tests(core))
            if not args.preflight:
                ck('docker_cli',lambda:require(shutil.which('docker'),'Docker CLI absent'))
                ck('native_with_durable_authority',lambda:native(r,args.workspace,st,w))
        r['status']='DURABLE_AUTHORITY_PREFLIGHT_PASS_NATIVE_NOT_RUN' if args.preflight else 'DURABLE_AUTHORITY_FIXTURE_PASS_PRODUCTION_BLOCKED'
    except (Exception,KeyboardInterrupt) as e:r['error']=q.error_facts(e)
    finally:
        if verified:
            try:ck('owner_pins_after',lambda:owners(args.workspace))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        groups=[r['checks']]+[r[k]['checks'] for k in ('graceful','emergency') if k in r]
        if any(x.get('verdict')=='FAIL' for g in groups for x in g.values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3);r['ended_at']=r2.utc()
        dest=args.out/('Kristal_Operations_Lot10E_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
            z.writestr('report.json',json.dumps(r,indent=2,ensure_ascii=False))
            z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
    return int(r['status']=='BLOCKED_OR_INCOMPLETE')
if __name__=='__main__':raise SystemExit(main())
