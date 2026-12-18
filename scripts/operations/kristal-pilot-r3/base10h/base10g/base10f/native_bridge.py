"""Bridge frozen authority to imported bytes. No activation, no source writes."""
import json,os,uuid
from conservation import *
# Configured by qualify after exact tool staging.
base=None;tools=None;environment=None;current_pins=None
def checkpoint(facts):return base.d.native_d.checkpoint(facts)
def binding(x):
    s=x.durable.command('status');w=x.durable.witness('status',{})
    need(s['phase']=='FROZEN' and w['phase']=='COMMITTED' and w['current']['revision']==s['revision'] and s['freeze']['revision']==s['revision'],'frozen_anchor_missing')
    return {'instance':s['instance'],'generation':s['generation'],'epoch':s['epoch'],'revision':s['revision'],'witness_digest':w['current']['digest'],'facts_digest':s['freeze']['facts_digest']}
def frozen_after(x,report):
    now=binding(x);need(now==report['frozen_anchor'],'frozen_anchor_changed')
    return {'same_anchor':True,'target_activation':False}
def capture(pg,x,w,external,snapshot,backup):
    anchor=binding(x)
    checkpoint_data={**anchor,'checkpoint_id':uuid.uuid4().hex,'utc':base.r2.utc()}
    dump=pg.exec('cat','/tmp/10a.dump').stdout
    need(dump.startswith(b'PGDMP') and len(dump)==backup['bytes'] and sha(dump)==backup['sha256'],'dump_capture_mismatch')
    blobs={'database.dump':dump,'snapshot.json':encode(snapshot)}
    need(len(snapshot['email_dependencies'])==2,'external_inventory')
    for key,n,h in snapshot['email_dependencies']:
        need(key in MEMBERS and key.startswith('attachments/'),'external_path')
        data=safe(external,key).read_bytes();need(len(data)==n and sha(data)==h,'external_integrity');blobs[key]=data
    prefix='Orgo/Orgo/apps/api/'
    need(isinstance(current_pins,dict) and len(current_pins)==542,'ksm_current_capture_pins')
    versions={'postgres':pg.versions,'prisma':'5.14.0','application_version':'0.2.0','schema_sha256':current_pins[prefix+'prisma/schema.prisma'],'migrations':{k.rsplit('/',2)[1]:v for k,v in current_pins.items() if k.startswith(prefix+'prisma/migrations/') and k.endswith('/migration.sql')},'reviewed_owner_pins_sha256':sha(encode(current_pins))}
    rebuilt,expected,imported,evidence=build_roundtrip(w/'kristal',tools,checkpoint_data,blobs,versions,environment)
    need(json.loads(rebuilt['snapshot.json'])==snapshot,'snapshot_reconstruction')
    need(binding(x)==anchor,'frozen_anchor_changed')
    # Remove original dump and rewrite ONLY from imported decoder output. Retain native
    # role readability (same container OS user as inherited pg_dump).
    pg.exec('rm','/tmp/10a.dump')
    need(pg.exec('test','!','-e','/tmp/10a.dump',ok=False).returncode==0,'original_dump_not_removed')
    pg.exec('sh','-c','umask 022; cat > /tmp/10a.dump',data=rebuilt['database.dump'])
    need(pg.exec('cat','/tmp/10a.dump').stdout==rebuilt['database.dump'],'reconstructed_dump_transport')
    target=w/'external-target';target.mkdir()
    for key in sorted(rebuilt):
        if key.startswith('attachments/'):put(target/key,rebuilt[key])
    return {**evidence,'frozen_anchor':anchor,'dump_bytes':len(dump),'dump_sha256':sha(dump),'original_removed_before_restore':True,'logical_commitment':expected['artifact']['digest'],'state_commitment':expected['state']['digest'],'external_members':2}
def external_verified(w,external,snapshot):
    for key,n,h in snapshot['email_dependencies']:
        a=safe(external,key).read_bytes();b=safe(w/'external-target',key).read_bytes()
        need(a==b and len(b)==n and sha(b)==h,'external_reconstruction')
    return {'members':2,'source_preserved':True,'materialized_in_isolated_target_store':True,'live_storage_integration':False}
