"""One-shot custodian, distinct from witness. Keys never returned in IPC responses."""
from custody_common import *
RING_LIMIT=16384
def encode_ring(aead,master,domain,rev,ring):
    obj={'domain':domain,'revision':rev,'active':ring.active,'keys':{k:{'state':s,'key':b64(v) if v else None} for k,(v,s) in ring._keys.items()}}
    nonce=secrets.token_bytes(12);return nonce+aead.encrypt(master,nonce,b'10H/keyring/v1',e.canon(obj))
def decode_ring(aead,master,raw,domain,rev):
    need(len(raw)>28,'ring_size')
    o=json_bytes(aead.decrypt(master,raw[:12],b'10H/keyring/v1',raw[12:]))
    need(set(o)=={'domain','revision','active','keys'} and o['domain']==domain and o['revision']==rev and e.hexmatch(e.ID,o['active']) and isinstance(o['keys'],dict) and 1<=len(o['keys'])<=32,'ring_schema')
    r=e.Keyring();r.active=o['active']
    for kid,v in o['keys'].items():
        need(e.hexmatch(e.ID,kid) and isinstance(v,dict) and set(v)=={'state','key'} and v['state'] in ('ACTIVE','DECRYPT_ONLY','RETIRED'),'ring_key_schema')
        state=v['state'];k=None if state=='RETIRED' else unb64(v['key'],32)
        need((state=='RETIRED' and v['key'] is None) or (isinstance(k,bytes) and len(k)==32),'ring_key_size')
        r._keys[kid]=(k,state)
    need(r.active in r._keys and [k for k,(_,s) in r._keys.items() if s=='ACTIVE']==[r.active],'ring_active')
    return r
def handle(root,node,req):
    op=req['op'];master=key(root/'key-credential'/'master.key')
    aead=e.Aead(node,os.environ)
    w=lambda op,**data:request('witness.py',node,root,os.environ,op,**data)
    ringpath=root/'key-state'/'ring.bin'
    scope=req['scope'];expected=req['archive_sha'];binding=e.binding_digest(scope,expected)
    if op=='init':
        domain=uuid.uuid4().hex;r=e.Keyring();r.rotate()
        raw=encode_ring(aead,master,domain,1,r);write_new(ringpath,raw)
        h=w('init',state={'domain':domain,'binding':binding,'ring_rev':1,'ring_sha':e.digest(raw),'publication':None})
        return {'revision':1,'head':h['head'],'active':r.active}
    h=w('status')
    need(h['phase']=='COMMITTED','witness_unresolved_intent');s=h['state']
    need(s['binding']==binding,'witness_binding_mismatch')
    raw=read_regular(ringpath,RING_LIMIT)
    need(e.digest(raw)==s['ring_sha'],'ring_witness_mismatch')
    r=decode_ring(aead,master,raw,s['domain'],s['ring_rev'])
    def stable():
        now=w('status');need(now==h,'witness_changed_during_operation')
    def transition(next_state,next_raw=None):
        intent=w('begin',expected=h['head'],state=next_state)
        if req.get('crash')=='after_intent':os._exit(91)
        if next_raw is not None:replace(ringpath,next_raw)
        if req.get('crash')=='after_ring':os._exit(92)
        done=w('commit',expected=intent['head'],state=next_state)
        if req.get('crash')=='after_commit':os._exit(93)
        return done
    def key_update(publication=None, change_publication=False):
        rev=s['ring_rev']+1;data=encode_ring(aead,master,s['domain'],rev,r)
        return transition({**s,'ring_rev':rev,'ring_sha':e.digest(data),'publication':publication if change_publication else s['publication']},data)
    def parse_raw():
        data=unb64(req['envelope']);header=e.split(data)[0]
        need(header['binding']==binding,'envelope_binding_mismatch')
        return data,header
    def record(data,header):return {'envelope_sha':e.digest(data),'key_id':header['key_id'],'binding':binding}
    def checked_open():
        data,header=parse_raw()
        # Retired key denial remains independently tested, before replay denial.
        r.decryption_key(header['key_id'])
        need(record(data,header)==s['publication'],'publication_not_current')
        return e.open_envelope(aead,r,data,scope,expected),header
    if op=='status':
        stable();return {'revision':s['ring_rev'],'head':h['head'],'active':r.active,'accepted':s['publication'],'states':{k:v[1] for k,v in r._keys.items()}}
    if op=='seal':
        archive=unb64(req['archive'],e.LIMIT);need(e.digest(archive)==expected,'archive_expected_mismatch')
        data=e.seal(aead,r,archive,scope);stable();return {'envelope':b64(data)}
    if op=='admit':
        data,header=parse_raw();need(header['key_id']==r.active,'publication_not_active_key')
        e.open_envelope(aead,r,data,scope,expected)
        need(s['publication'] is None or s['publication']['key_id']!=r.active,'publication_already_admitted_for_key')
        done=key_update(record(data,header),True)
        return {'head':done['head'],'accepted':record(data,header)}
    if op=='open':
        plain,header=checked_open();stable();return {'archive':b64(plain),'key_state':r._keys[header['key_id']][1],'head':h['head']}
    if op=='rotate':
        need(s['publication'] is not None and s['publication']['key_id']==r.active,'rotation_without_current_publication')
        # Verify current ciphertext before creating a new KEK.
        checked_open()
        r.rotate();done=key_update();return {'active':r.active,'revision':done['state']['ring_rev'],'head':done['head']}
    if op=='retire':
        plain,header=checked_open();need(header['key_id']==r.active,'retirement_without_active_publication')
        r.retire(req['key_id']);done=key_update();return {'retired':True,'revision':done['state']['ring_rev'],'head':done['head']}
    raise e.Refused('custody_operation')
if __name__=='__main__':
    root=Path(sys.argv[1]);node=sys.argv[2];serve(lambda req:handle(root,node,req))
