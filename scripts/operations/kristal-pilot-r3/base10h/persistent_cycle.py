"""Persist custody, independently anchor it, and restore only the approved object."""
from custody_common import *
class Client:
    def __init__(self,aead,root,scope,archive_hash):
        self.aead=aead;self.root=root;self.scope=scope;self.expected=archive_hash;self.calls=0
    def call(self,op,**kwargs):
        self.calls+=1
        return request('custodian.py',self.aead.node,self.root,self.aead.env,op,scope=self.scope,archive_sha=self.expected,**kwargs)
    def create(self):
        self.root.mkdir(mode=0o700)
        for name in ('key-credential','witness-credential','key-state','witness-state'):(self.root/name).mkdir(mode=0o700)
        write_new(self.root/'key-credential'/'master.key',secrets.token_bytes(32))
        write_new(self.root/'witness-credential'/'mac.key',secrets.token_bytes(32))
        return self.call('init')
    def seal(self,archive):return unb64(self.call('seal',archive=b64(archive))['envelope'])
    def admit(self,raw):return self.call('admit',envelope=b64(raw))
    def open(self,raw):return self.call('open',envelope=b64(raw))
    def rotate(self,raw,**kw):return self.call('rotate',envelope=b64(raw),**kw)
    def retire(self,raw,kid,**kw):return self.call('retire',envelope=b64(raw),key_id=kid,**kw)
    def witness(self,op,**kwargs):
        return request('witness.py',self.aead.node,self.root,self.aead.env,op,**kwargs)
def protect(aead,root,archive,scope):
    root.mkdir(mode=0o700)
    service=root.parent/'custody-fixture';expected=e.digest(archive)
    client=Client(aead,service,scope,expected);first_key=client.create()['active']
    first=client.seal(archive);name1=e.split(first)[0]['envelope_id']+'.kops'
    receipt1=pub.publish(root,name1,first);client.admit(pub.read_committed(root,name1))
    plain=unb64(client.open(pub.read_committed(root,name1))['archive'],e.LIMIT);need(plain==archive,'first_persistent_readback')
    old_ring=read_regular(service/'key-state/ring.bin',16384);old_ledger=read_regular(service/'witness-state/ledger.db',2*1024*1024)
    next_key=client.rotate(pub.read_committed(root,name1))['active'];need(next_key!=first_key,'persistent_rotation_collision')
    old=client.open(pub.read_committed(root,name1));need(old['key_state']=='DECRYPT_ONLY' and unb64(old['archive'])==archive,'persistent_old_readback')
    second=client.seal(archive);name2=e.split(second)[0]['envelope_id']+'.kops'
    receipt2=pub.publish(root,name2,second);client.admit(pub.read_committed(root,name2))
    need(unb64(client.open(pub.read_committed(root,name2))['archive'])==archive,'persistent_rotated_readback')
    try:client.open(first)
    except e.Refused as ex:need(str(ex)=='publication_not_current','persistent_replay_reason')
    else:raise e.Refused('persistent_replay_accepted')
    client.retire(pub.read_committed(root,name2),first_key)
    # Entirely fresh custodian process reads durable encrypted ring and witness.
    fresh=Client(aead,service,scope,expected)
    try:fresh.open(first)
    except e.Refused as ex:need(str(ex)=='key_disabled','persistent_retired_reason')
    else:raise e.Refused('persistent_retired_accepted')
    recovered=unb64(fresh.open(pub.read_committed(root,name2))['archive'],e.LIMIT)
    # Refuse actual protected bytes when either independent prerequisite is
    # unavailable or reverted. Only fixture-owned files are temporarily moved
    # or replaced; their exact current bytes are restored before final reading.
    failures={}
    def refuse(label,fn,reason=None):
        try:fn()
        except e.Refused as ex:
            need(reason is None or str(ex)==reason,'unexpected_negative_reason')
            failures[label]=True
        else:raise e.Refused('security_negative_accepted')
    for label,relative,reason in [('missing_master','key-credential/master.key',None),('missing_witness','witness-state/ledger.db','witness_missing')]:
        path=service/relative;hold=path.with_name(path.name+'.held')
        path.rename(hold)
        try:refuse(label,lambda:fresh.open(second),reason)
        finally:hold.rename(path)
    for label,relative,previous in [('ring_rollback','key-state/ring.bin',old_ring),('witness_rollback','witness-state/ledger.db',old_ledger)]:
        path=service/relative;current=read_regular(path,2*1024*1024)
        replace(path,previous)
        try:refuse(label,lambda:fresh.open(second),'ring_witness_mismatch')
        finally:replace(path,current)
    status=fresh.call('status')
    recovered=unb64(fresh.open(pub.read_committed(root,name2))['archive'],e.LIMIT)
    need(recovered==archive and status['revision']==5 and status['states']=={first_key:'RETIRED',next_key:'ACTIVE'} and pub.read_committed(root,name1)==first,'persistent_restart_final')
    need(set(p.name for p in root.iterdir())=={name1,name2},'publication_inventory')
    return recovered,{'scheme':'AES-256-GCM','key_wrap':'AES-256-GCM','per_archive_dek':True,'binding_external_to_envelope':True,'initial':receipt1,'rotated':receipt2,'old_decrypt_only_tested':True,'old_envelope_preserved':True,'retired_key_refused':True,'new_envelope_decrypted_after_retirement':True,'archive_sha256':expected,'key_storage':'ENCRYPTED_PERSISTENT_FIXTURE','power_loss':'NOT_TESTED','custody':{'ring_revision':status['revision'],'witness_head':status['head'],'fresh_process_recovery':True,'real_archive_negative_checks':failures,'old_publication_refused_before_retirement':True,'one_shot_custodian_calls':client.calls+fresh.calls,'separate_witness_process':True,'separate_fixture_credentials':True,'physical_independence':False,'master_key_fixture_file':True,'target_activation':False}}
