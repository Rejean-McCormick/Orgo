"""Experimental authenticated recovery envelope. No persistent secret store."""
from __future__ import annotations
from pathlib import Path
import hashlib,json,os,re,secrets,struct,subprocess,uuid

HERE=Path(__file__).resolve().parent
MAGIC=b'KOPS10G\x01'
LIMIT=32*1024*1024
MAX_HEADER=4096
MAX_ENVELOPE=LIMIT+MAX_HEADER+128
HEX=re.compile(r'[0-9a-f]{64}\Z')
ID=re.compile(r'[0-9a-f]{32}\Z')
NONCE=re.compile(r'[0-9a-f]{24}\Z')
FIELDS={'format','algorithm','key_id','binding','envelope_id','archive_bytes','wrap_nonce','data_nonce'}

class Refused(ValueError):pass

def need(ok,label):
    if not ok:raise Refused(label)

def digest(raw):return hashlib.sha256(raw).hexdigest()
def canon(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
def unique(pairs):
    result={}
    for k,v in pairs:
        need(k not in result,'duplicate_header_key');result[k]=v
    return result

def hexmatch(p,x):return isinstance(x,str) and p.fullmatch(x) is not None

def binding_digest(scope,archive_hash):
    need(isinstance(scope,dict) and hexmatch(HEX,archive_hash),'invalid_expected_binding')
    return digest(canon({'scope':scope,'archive_sha256':archive_hash}))

class Aead:
    def __init__(self,node,env):
        self.node=str(node);self.env=dict(env)
    def run(self,op,key,nonce,aad,data):
        need(op in (1,2) and type(key) is bytes and len(key)==32 and type(nonce) is bytes and len(nonce)==12,'invalid_cipher_parameters')
        need(type(aad) is bytes and len(aad)<=16384 and type(data) is bytes and len(data)<=LIMIT+(16 if op==2 else 0),'cipher_size')
        request=bytes([op])+key+nonce+struct.pack('>I',len(aad))+aad+data
        try:
            result=subprocess.run([self.node,str(HERE/'aead.cjs')],input=request,capture_output=True,env=self.env,cwd=HERE,timeout=60)
        except (OSError,subprocess.TimeoutExpired):
            raise Refused('cipher_process_failed') from None
        # No raw subprocess output in exception/report, including stderr.
        need(result.returncode==0,'cipher_authentication_or_execution_failed')
        need(not result.stderr and len(result.stdout)==len(data)+(16 if op==1 else -16),'cipher_output_size')
        return result.stdout
    def encrypt(self,key,nonce,aad,data):return self.run(1,key,nonce,aad,data)
    def decrypt(self,key,nonce,aad,data):return self.run(2,key,nonce,aad,data)

class Keyring:
    """Single-process fixture; not a KMS. Only one active KEK; no export API."""
    def __init__(self):self._keys={};self.active=None
    def rotate(self):
        if self.active is not None:
            old,state=self._keys[self.active]
            need(state=='ACTIVE','key_state')
            self._keys[self.active]=(old,'DECRYPT_ONLY')
        kid=uuid.uuid4().hex
        need(kid not in self._keys,'key_id_collision')
        self._keys[kid]=(secrets.token_bytes(32),'ACTIVE');self.active=kid
        return kid
    def encryption_key(self):
        need(self.active is not None,'no_active_key')
        key,state=self._keys[self.active]
        need(state=='ACTIVE','key_not_active')
        return self.active,key
    def decryption_key(self,kid):
        need(kid in self._keys,'unknown_key')
        key,state=self._keys[kid]
        need(state in ('ACTIVE','DECRYPT_ONLY'),'key_disabled')
        return key
    def retire(self,kid):
        need(kid in self._keys and self._keys[kid][1]=='DECRYPT_ONLY','retirement_refused')
        # Policy denial, not a guarantee of memory erasure.
        self._keys[kid]=(None,'RETIRED')

def split(raw):
    need(type(raw) is bytes and len(raw)<=MAX_ENVELOPE and raw.startswith(MAGIC) and len(raw)>=len(MAGIC)+4,'envelope_format')
    start=len(MAGIC)+4
    n=struct.unpack('>I',raw[len(MAGIC):start])[0]
    need(0<n<=MAX_HEADER and len(raw)>=start+n+48+16,'header_size')
    hraw=raw[start:start+n]
    try:header=json.loads(hraw.decode('ascii'),object_pairs_hook=unique)
    except (ValueError,UnicodeError,RecursionError):raise Refused('header_json') from None
    need(isinstance(header,dict) and set(header)==FIELDS and canon(header)==hraw,'header_schema')
    need(header['format']=='kristal-ops-fixture-envelope/1' and header['algorithm']=='AES-256-GCM+AES-256-GCM','algorithm_refused')
    need(hexmatch(ID,header['key_id']) and hexmatch(ID,header['envelope_id']) and hexmatch(HEX,header['binding']) and hexmatch(NONCE,header['wrap_nonce']) and hexmatch(NONCE,header['data_nonce']),'header_fields')
    size=header['archive_bytes']
    need(type(size) is int and 0<size<=LIMIT and len(raw)==start+n+48+size+16,'envelope_size')
    off=start+n
    return header,hraw,raw[off:off+48],raw[off+48:]

def seal(aead,keys,archive,scope):
    need(type(archive) is bytes and 0<len(archive)<=LIMIT,'archive_size')
    kid,kek=keys.encryption_key()
    dek=secrets.token_bytes(32);wn=secrets.token_bytes(12);dn=secrets.token_bytes(12)
    header={'format':'kristal-ops-fixture-envelope/1','algorithm':'AES-256-GCM+AES-256-GCM','key_id':kid,'binding':binding_digest(scope,digest(archive)),'envelope_id':uuid.uuid4().hex,'archive_bytes':len(archive),'wrap_nonce':wn.hex(),'data_nonce':dn.hex()}
    h=canon(header)
    wrap=aead.encrypt(kek,wn,b'KOPS10G/wrap\0'+h,dek)
    data=aead.encrypt(dek,dn,b'KOPS10G/data\0'+h+wrap,archive)
    return MAGIC+struct.pack('>I',len(h))+h+wrap+data

def open_envelope(aead,keys,raw,scope,expected_hash):
    h,hraw,wrap,data=split(raw)
    need(h['binding']==binding_digest(scope,expected_hash),'checkpoint_binding_mismatch')
    kek=keys.decryption_key(h['key_id'])
    dek=aead.decrypt(kek,bytes.fromhex(h['wrap_nonce']),b'KOPS10G/wrap\0'+hraw,wrap)
    need(len(dek)==32,'unwrapped_key_length')
    archive=aead.decrypt(dek,bytes.fromhex(h['data_nonce']),b'KOPS10G/data\0'+hraw+wrap,data)
    need(len(archive)==h['archive_bytes'] and digest(archive)==expected_hash,'archive_commitment_mismatch')
    return archive
