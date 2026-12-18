"""Derived from pinned 10F R3K build_roundtrip; only archive transport differs."""
from conservation import *
from security_cycle import protect
from envelope import LIMIT as ENVELOPE_LIMIT
AEAD=None
def build_roundtrip(w,tools,binding,blobs,versions,env):
    from kristaldiag.v9 import logical_artifact_commitment
    from kristal_manager.verified_local_archive import archive_verified
    from kristal_manager.core import import_local
    w.mkdir();root=w/'orgo-recovery';kit=tools/'Kristal/Kristal-Authoring-Kit/tools/kristal.py'
    cmd=lambda verb,*args:run_cli([sys.executable,'-B',str(kit),verb,*map(str,args)],env,'kit_'+verb)
    cmd('init',root,'--slug','orgo-recovery','--title','Orgo Recovery Fixture')
    doc=make_manifest(binding,blobs,versions);raw=encode(doc)
    put(root/'canon/operations/recovery.json',raw)
    aid='urn:kristal:orgo:recovery:'+binding['checkpoint_id']
    cmd('register-artifact',root,'--file','canon/operations/recovery.json','--artifact-id',aid,'--contract-id',CONTRACT['id'],'--contract-version',CONTRACT['version'])
    art={'schema_version':'9.0','artifact_type':'kristal_logical_artifact','artifact_id':aid,'logical_contract':CONTRACT,'payload':doc}
    art['logical_commitment']=logical_artifact_commitment(art)
    parts={**blobs,MANIFEST:raw}
    for key,data in parts.items():put(root/'payload'/key,data)
    mat={'schema_version':'9.0','artifact_type':'kristal_materialization_manifest','materialization_id':'urn:kristal:orgo:native:'+binding['checkpoint_id'],'source':ref(art),'profile':PROFILE,'partition_spec':{'strategy':'single'},'segments':[descriptor(k,v,'application/json' if k==MANIFEST else MEMBERS[k][1]) for k,v in sorted(parts.items())],'coverage':{'included':['recovery-manifest','database','logical-inventory','external-attachments'],'omitted':[]},'reconstructability':{'lossless':True,'profile':'orgo.recovery-point/0.1-draft'}}
    put(w/'native.json',encode(mat));cmd('register-materialization',root,'--manifest',w/'native.json');cmd('build-v9',root)
    state=read(root/'build/v9/state-snapshot.json')
    expected={'binding':binding,'artifact_id':aid,'artifact':art['logical_commitment'],'state':state['logical_commitment'],'versions':versions}
    archive=w/'recovery.zip';report=archive_verified(root,archive)
    need(report['status']=='VERIFIED_FILE_CONTENTS_AND_RELATIVE_PATHS','manager_archive')
    # Capture trusted expectations BEFORE the encrypted object exists.
    need(0<archive.stat().st_size<=ENVELOPE_LIMIT,'secure_archive_size')
    original=archive.read_bytes();original_hash=sha(original);original_size=len(original)
    scope={'binding':binding,'artifact':expected['artifact'],'state':expected['state'],'versions':versions}
    recovered,security=protect(AEAD,w/'published',original,scope)
    # Remove original archive and authoring workspace BEFORE import. Only the
    # authenticated, rotated ciphertext readback is materialized for Manager.
    archive.unlink();shutil.rmtree(root)
    need(not archive.exists() and not root.exists(),'original_plaintext_removed')
    decrypted=w/'decrypted-for-import.zip'
    put(decrypted,recovered);need(sha(decrypted.read_bytes())==original_hash,'decrypted_archive_integrity')
    imported=w/'imported';imported.mkdir()
    restored=import_local(decrypted,imported);need(len(restored)==1,'manager_import')
    decrypted.unlink()
    need(not decrypted.exists(),'decrypted_archive_removed')
    rebuilt=decode(restored[0],expected);need(rebuilt==blobs,'decoded_bytes')
    ev=run_cli([sys.executable,'-B','-m','kristaldiag','conform',str(restored[0]/'build/v9'),'--control-dir',str(w/'diag-control'),'--profile','V9-Materializer','--json'],env,'diag_v9')
    diag=json.loads(ev)
    need(diag['verdict']=='PASS' and diag['profile']=='V9-Materializer' and diag['counts']=={'PASS':15} and len({x['id'] for x in diag['levels']})==15,'diag_profile')
    diag={'profile':diag['profile'],'counts':diag['counts'],'levels':[{k:x[k] for k in ('id','verdict')} for x in diag['levels']]}
    return rebuilt,expected,restored[0],{'archive_bytes':original_size,'archive_sha256':original_hash,'members':len(rebuilt),'reconstructed_bytes':sum(map(len,rebuilt.values())),'manager_verified':True,'diag':diag,'security':security,'original_archive_and_authoring_removed_before_import':True,'restoration_input':'AUTHENTICATED_ROTATED_PUBLICATION'}
