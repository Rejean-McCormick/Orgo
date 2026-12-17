"""Draft fixture codec ONLY. No production or arbitrary archive extraction."""
from pathlib import Path
import json, hashlib, stat, re
from datetime import datetime
import jsonschema
HERE=Path(__file__).resolve().parent
CONTRACT={'id':'orgo.recovery-point','version':'0.1-draft'}
PROFILE='kristal.materialization/native-blob/1'
ITEMS={'attachments/email-a.bin':('email-attachment','application/octet-stream'),'attachments/email-b.bin':('email-attachment','application/octet-stream'),'database/orgo.dump':('postgres-custom','application/octet-stream'),'evidence/source.json':('source-evidence','application/json')}
BASE='materializations/v9/blobs/recovery/'
LIMIT=67108864
SCHEMA=json.loads((HERE/'orgo.recovery-point.schema.json').read_text())
def require(v,msg):
    if not v: raise ValueError(msg)
def unique(pairs):
    d={}
    for k,v in pairs:
        require(k not in d,'duplicate JSON key'); d[k]=v
    return d
def load(b): return json.loads(b.decode('utf-8'),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
def canon(x):
    # Strict manifest schema restricts all object keys, strings and integer values to the JCS-compatible ASCII subset.
    return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def digest(b):return hashlib.sha256(b).hexdigest()
def validate(m):
    jsonschema.Draft202012Validator(SCHEMA).validate(m)
    datetime.strptime(m['captured_at'],'%Y-%m-%dT%H:%M:%SZ')
    require(all(ord(c)<128 for c in json.dumps(m,ensure_ascii=False)), 'non-ASCII manifest')
    return m
def member(p,b):
    role,media=ITEMS[p]; return {'path':p,'role':role,'media_type':media,'size':len(b),'sha256':digest(b)}
def make(meta,payloads):
    require(set(payloads)==set(ITEMS),'wrong member set'); return validate(dict(meta,members=[member(p,payloads[p]) for p in sorted(ITEMS)]))
def checked(root,rel):
    require(rel in [BASE+'manifest.json',*(BASE+p for p in ITEMS)],'unrecognized locator')
    p=root/rel
    for q in (p,*p.parents):
        s=q.lstat(); require(not q.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400,'link/reparse point')
    require(p.is_file() and 0<p.stat().st_size<=LIMIT,'missing/oversized file'); return p.read_bytes()
def descriptor(m,payloads,ref):
    validate(m); require(ref['logical_contract']==CONTRACT,'wrong source contract')
    files={'manifest.json':canon(m),**payloads}
    require(m['members']==[member(p,payloads[p]) for p in sorted(ITEMS)],'member inventory mismatch')
    if m['payload_kind']=='postgres-custom-fixture': require(payloads['database/orgo.dump'].startswith(b'PGDMP'),'missing PostgreSQL custom header')
    else: require(payloads['database/orgo.dump'].startswith(b'NOT A PG DUMP:'),'not a declared codec vector')
    return {'schema_version':'9.0','artifact_type':'kristal_materialization_manifest','materialization_id':'urn:fixture:orgo:materialization:'+m['checkpoint_id'],'source':ref,'profile':PROFILE,'segments':[{'segment_key':p,'blob':{'media_type':'application/json' if p=='manifest.json' else ITEMS[p][1],'digest':'sha256:'+digest(b),'size':len(b),'locator':BASE+p}} for p,b in sorted(files.items())],'reconstructability':{'lossless':True,'profile':'orgo.recovery-point/0.1-draft'}}
def decode(root,desc,expected_ref,expected_manifest):
    # expected_ref/manifest are independent trusted capture evidence, NOT inferred from imported files.
    validate(expected_manifest)
    require(desc.get('source')==expected_ref,'wrong source binding')
    segments=desc.get('segments',[]); expected={'manifest.json',*ITEMS}
    require(len(segments)==len(expected) and {s.get('segment_key') for s in segments}==expected,'missing/extra/duplicate segment')
    payloads={}
    for s in segments:
        p=s['segment_key']; b=s['blob']; require(b.get('locator')==BASE+p,'unsafe or mismatched locator')
        data=checked(root,BASE+p); require(b.get('size')==len(data) and b.get('digest')=='sha256:'+digest(data),'physical mismatch');payloads[p]=data
    m=validate(load(payloads.pop('manifest.json')))
    require(m==expected_manifest,'manifest scope/version/identity mismatch')
    require(desc==descriptor(m,payloads,expected_ref),'descriptor or member mismatch')
    base=root/BASE; actual=set()
    for p in base.rglob('*'):
        require(not p.is_symlink() and not getattr(p.lstat(),'st_file_attributes',0)&0x400,'link/reparse point')
        if p.is_file():actual.add(p.relative_to(base).as_posix())
    require(actual==expected,'unexpected physical member')
    return m,payloads
