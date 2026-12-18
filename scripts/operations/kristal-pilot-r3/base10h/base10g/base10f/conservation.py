"""Fixture-only recovery manifest and independent strict decoder. No production publication."""
from pathlib import Path
import hashlib,json,os,re,shutil,stat,subprocess,sys,uuid
CONTRACT={'id':'orgo.recovery-point','version':'0.1-draft'}
PROFILE='kristal.materialization/native-blob/1'
MANIFEST='recovery.json'
LIMIT=64*1024*1024
class ToolFailure(RuntimeError):
    def __init__(self,stage,exit_code):
        super().__init__(stage);self.stage=stage;self.exit_code=exit_code
MEMBERS={'database.dump':('database','application/octet-stream'),'snapshot.json':('logical-inventory','application/json'),'attachments/email-a.bin':('external-attachment','application/octet-stream'),'attachments/email-b.bin':('external-attachment','application/octet-stream')}
def need(ok,label):
    if not ok:raise ValueError(label)
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
def _unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,'duplicate_json_key');d[k]=v
    return d
def read(p):return json.loads(p.read_bytes(),object_pairs_hook=_unique)
def put(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b)
def safe(root,rel):
    need(isinstance(rel,str) and re.fullmatch(r'[a-z0-9._/-]+',rel) and all(x not in ('','.','..') for x in rel.split('/')),'unsafe_locator')
    # Every component must be a real directory/file, not a symlink or Windows reparse point.
    p=root
    need(not p.is_symlink() and not getattr(p.lstat(),'st_file_attributes',0)&0x400,'link_refused')
    for x in rel.split('/'):
        p=p/x;s=p.lstat()
        need(not p.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400,'link_refused')
    need(p.is_file() and p.resolve().is_relative_to(root.resolve()) and 0<p.stat().st_size<=LIMIT,'not_local_file')
    return p
def ref(artifact):return {k:artifact[k] for k in ('artifact_id','logical_contract','logical_commitment')}
def descriptor(key,raw,media):
    return {'segment_key':key,'record_count':1,'blob':{'media_type':media,'digest':'sha256:'+sha(raw),'size':len(raw),'locator':'payload/'+key}}
def make_manifest(binding,blobs,versions):
    need(set(blobs)==set(MEMBERS) and all(type(raw) is bytes and 0<len(raw)<=LIMIT for raw in blobs.values()),'member_inventory')
    return {'contract':CONTRACT,'checkpoint_id':binding['checkpoint_id'],'owner':'orgo','fixture_only':True,'instance_id':binding['instance'],'scope':'full-instance','source':binding,'versions':versions,'capture_protocol':'10e-frozen/10f-fixture-1','coverage':['public','insights','migration-history','two-fixture-external-attachments'],'exclusions':['cluster-roles','old-acl','fence_guard','secrets-store','real-provider-state'],'prerequisites':['reviewed Orgo application','PostgreSQL 16','separate deployment credentials','external effect reconciliation'],'members':[{'path':p,'role':MEMBERS[p][0],'media_type':MEMBERS[p][1],'size':len(blobs[p]),'sha256':sha(blobs[p])} for p in sorted(blobs)]}
def decode(root,expected):
    from kristaldiag.v9 import logical_artifact_commitment,state_commitment
    root=root.resolve()
    state=read(safe(root,'build/v9/state-snapshot.json'))
    need(state_commitment(state)==state['logical_commitment']==expected['state'],'state_commitment')
    need(len(state['members'])==1,'state_inventory')
    arts=list((root/'build/v9/artifacts').glob('*.json'));need(len(arts)==1,'artifact_inventory')
    art=read(safe(root,arts[0].relative_to(root).as_posix()))
    need(art['logical_contract']==CONTRACT and art['artifact_id']==expected['artifact_id'],'artifact_identity')
    need(logical_artifact_commitment(art)==art['logical_commitment']==expected['artifact'] and state['members']==[ref(art)],'artifact_commitment')
    files=list((root/'materializations/v9/manifests').glob('*.json'));need(len(files)==1,'manifest_inventory')
    mat=read(safe(root,files[0].relative_to(root).as_posix()))
    built=[read(p) for p in (root/'build/v9/materializations').glob('*.json')]
    need(len(built)==2 and mat in built and sum(x.get('profile')=='kristal.materialization/inline-json/1' for x in built)==1,'built_manifest_inventory')
    need(mat['profile']==PROFILE and mat['source']==ref(art) and mat['reconstructability']=={'lossless':True,'profile':'orgo.recovery-point/0.1-draft'},'materialization_binding')
    need(not mat.get('dictionaries') and mat.get('partition_spec')=={'strategy':'single'},'materialization_shape')
    keys=[s['segment_key'] for s in mat['segments']];need(len(keys)==len(set(keys)) and set(keys)==set(MEMBERS)|{MANIFEST},'segment_inventory')
    decoded={}
    for s in mat['segments']:
        key=s['segment_key'];media='application/json' if key==MANIFEST else MEMBERS[key][1]
        p=safe(root,s['blob']['locator']);raw=p.read_bytes()
        need(s==descriptor(key,raw,media),'segment_descriptor');decoded[key]=raw
    files=set()
    for p in (root/'payload').rglob('*'):
        st=p.lstat();need(not p.is_symlink() and not getattr(st,'st_file_attributes',0)&0x400,'link_refused')
        if p.is_file():files.add(p.relative_to(root/'payload').as_posix())
    need(files==set(decoded),'payload_inventory')
    doc=json.loads(decoded.pop(MANIFEST),object_pairs_hook=lambda pairs: _unique(pairs));need(doc==art['payload'] and doc['source']==expected['binding'],'manifest_binding')
    need(doc==make_manifest(expected['binding'],decoded,expected['versions']),'manifest_member_inventory')
    need(read(safe(root,'canon/operations/recovery.json'))==doc,'canonical_manifest_mismatch')
    return decoded
def stage_tools(root,pins,stage):
    subset={p:h for p,h in pins.items() if p.startswith('Kristal/')}
    for rel,h in subset.items():
        p=stage/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/rel,p);need(sha(p.read_bytes())==h,'tool_pin')
    for repo in ('KristalDiag','Kristal-Manager'):
        sys.path.insert(0,str(stage/'Kristal'/repo))
    return len(subset)
def run_cli(args,env,code):
    p=subprocess.run(args,env=env,capture_output=True,timeout=180)
    if p.returncode:
        # Only fixed categorization; never capture payload-bearing output in reports.
        raise ToolFailure(code,p.returncode)
    return p.stdout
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
    imported=w/'imported';imported.mkdir();restored=import_local(archive,imported);need(len(restored)==1,'manager_import')
    # Destroy original authoring workspace before reconstruction to prove independence.
    shutil.rmtree(root)
    rebuilt=decode(restored[0],expected);need(rebuilt==blobs,'decoded_bytes')
    ev=run_cli([sys.executable,'-B','-m','kristaldiag','conform',str(restored[0]/'build/v9'),'--control-dir',str(w/'diag-control'),'--profile','V9-Materializer','--json'],env,'diag_v9')
    diag=json.loads(ev)
    need(diag['verdict']=='PASS' and diag['profile']=='V9-Materializer' and diag['counts']=={'PASS':15} and len({x['id'] for x in diag['levels']})==15,'diag_profile')
    diag={'profile':diag['profile'],'counts':diag['counts'],'levels':[{k:x[k] for k in ('id','verdict')} for x in diag['levels']]}
    return rebuilt,expected,restored[0],{'archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive.read_bytes()),'members':len(rebuilt),'reconstructed_bytes':sum(map(len,rebuilt.values())),'manager_verified':True,'diag':diag}
