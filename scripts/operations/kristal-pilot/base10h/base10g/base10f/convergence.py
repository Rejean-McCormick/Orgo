"""Explicit 10F KSM candidate rebaseline, keeping inherited 10E evidence immutable."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent
HISTORICAL=HERE/'base10e/base10d2/pins_after.json'
NEW=HERE/'pins_10f_ksm.json'
REVIEW=HERE/'KSM_CONVERGENCE.json'
PREFIX='Orgo/Orgo/apps/api/src/'
THREE={PREFIX+x for x in ('orgo/integrations/interaction-kernel/http-bridge.ts','orgo/integrations/konnaxion/konnaxion.adapter.ts','worker.ts')}
TWO={PREFIX+x for x in ('orgo/integrations/konnaxion/ksm-routes.ts','orgo/modules/integrations/ksm-impact.service.ts')}
FIVE=THREE|TWO
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(data):return hashlib.sha256(data).hexdigest()
def need(test,label):
    if not test:raise ValueError(label)
def pins():return read(NEW)
def validate():
    old=read(HISTORICAL);new=pins();review=read(REVIEW);changes=review['changes']
    need(len(old)==540 and len(new)==542 and set(new)-set(old)==TWO and set(old)<=set(new),'ksm_pin_inventory')
    need({p for p in old if old[p]!=new[p]}==THREE,'ksm_modified_inventory')
    need(set(changes)==FIVE and all(changes[p]=={'old':old.get(p),'new':new[p]} for p in FIVE),'ksm_delta_mismatch')
    archive=HERE/'preuves'/review['archive_name'];need(sha(archive.read_bytes())==review['archive_sha256'],'ksm_receipt_hash')
    with zipfile.ZipFile(archive) as z:
        need(z.testzip() is None,'ksm_archive_corrupt')
        manifest=json.loads(z.read('manifest.json').decode('utf-8-sig'))
        captured={'Orgo/Orgo/'+r['path']:r['sha256'].lower() for r in manifest}
        need(len(manifest)==5 and set(captured)==FIVE,'ksm_capture_inventory')
        for p in FIVE:need(sha(z.read(p.removeprefix('Orgo/Orgo/')))==captured[p]==new[p],'ksm_capture_member_hash')
    # Independent R3 drift report observed exactly these paths and earlier hashes.
    with zipfile.ZipFile(HERE/'preuves/Kristal_Operations_Lot10F_Owner_Divergences_662bac8c891c.zip') as z:
        r=json.loads(z.read('owner_drift.json'))
        need(z.testzip() is None and r['status']=='DIVERGENT_NO_ADOPTION' and set(r['extra_paths'])==TWO and len(r['differences'])==3,'ksm_prior_drift_scope')
        need({x['path'] for x in r['differences']}==THREE and all(x['expected_sha256']==old[x['path']] and x['actual_sha256']==new[x['path']] and sha(z.read('current/'+x['path']))==new[x['path']] for x in r['differences']),'ksm_prior_drift_hashes')
    return {'historical':540,'candidate':542,'unchanged':537,'modified':3,'added':2,'historical_facts_not_rewritten':True,'status':'REVIEWED_CANDIDATE_NATIVE_NOT_RUN'}
def fixture_environment(env):
    prohibited=('KSM_IK_ROUTES_FILE','KONNAXION_IK_URL','KONNAXION_IK_TOKEN','ORGO_ALLOW_INSECURE_LOCAL_PROVIDER_HTTP')
    need(not any(k.upper() in prohibited for k in env),'ksm_fixture_environment_contaminated')
    return {'ksm_routes':False,'external_konnaxion_credentials':False,'insecure_provider_override':False}
