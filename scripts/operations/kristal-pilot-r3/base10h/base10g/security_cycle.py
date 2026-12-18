"""Orchestrate authenticated ciphertext publication, rotation and readback."""
from envelope import *
from publication import publish,read_committed

def protect(aead,root,archive,scope):
    """No plaintext on publication filesystem. Rotated copy is a new immutable
    object. Original copy remains; old key is retired only after readback."""
    root.mkdir(mode=0o700)
    expected_hash=digest(archive);keys=Keyring();first_key=keys.rotate()
    first=seal(aead,keys,archive,scope)
    name1=split(first)[0]['envelope_id']+'.kops'
    receipt1=publish(root,name1,first)
    plain=open_envelope(aead,keys,read_committed(root,name1),scope,expected_hash)
    need(plain==archive,'first_publication_roundtrip')
    next_key=keys.rotate();need(next_key!=first_key,'rotation_key_collision')
    need(open_envelope(aead,keys,read_committed(root,name1),scope,expected_hash)==archive,'decrypt_only_old_key')
    second=seal(aead,keys,plain,scope)
    h1,h2=split(first)[0],split(second)[0]
    need(h1['key_id']==first_key and h2['key_id']==next_key and first!=second,'rotation_distinct')
    name2=h2['envelope_id']+'.kops';receipt2=publish(root,name2,second)
    recovered=open_envelope(aead,keys,read_committed(root,name2),scope,expected_hash)
    need(recovered==archive and read_committed(root,name1)==first,'rotation_roundtrip')
    keys.retire(first_key)
    try:open_envelope(aead,keys,read_committed(root,name1),scope,expected_hash)
    except Refused as e:need(str(e)=='key_disabled','retirement_reason')
    else:raise Refused('retired_key_accepted')
    recovered=open_envelope(aead,keys,read_committed(root,name2),scope,expected_hash)
    need(recovered==archive,'post_retirement_readback')
    need(set(p.name for p in root.iterdir())=={name1,name2},'publication_inventory')
    return recovered,{'scheme':'AES-256-GCM','key_wrap':'AES-256-GCM','per_archive_dek':True,'binding_external_to_envelope':True,'initial':receipt1,'rotated':receipt2,'old_decrypt_only_tested':True,'old_envelope_preserved':True,'retired_key_refused':True,'new_envelope_decrypted_after_retirement':True,'archive_sha256':expected_hash,'key_storage':'EPHEMERAL_MEMORY_FIXTURE','power_loss':'NOT_TESTED'}
