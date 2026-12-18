"""Owner-operated Orgo local pilot: fresh persistent DB, actual API/worker, frozen Kristal, closed restore.
No adoption of production authority or existing data. Never removes a DB/volume.
"""
from __future__ import annotations
import argparse,contextlib,hashlib,importlib.util,json,os,re,secrets,shutil,sys,time,traceback,uuid,zipfile
from pathlib import Path
if __name__=='__main__':sys.modules.setdefault('pilot',sys.modules[__name__])
HERE=Path(__file__).resolve().parent
BASE=HERE/'base10h'
sys.path.insert(0,str(BASE))
spec=importlib.util.spec_from_file_location('retained_10h',BASE/'qualify.py')
h=importlib.util.module_from_spec(spec);sys.modules[spec.name]=h;spec.loader.exec_module(h)
g,f,q=h.g,h.f,h.q
e=f.e;r2=e.r2;a,b,c=r2.a,r2.b,r2.c
cons,secure,pc=f.c,g.secure,h.pc
from custody_common import write_new,replace,read_regular,unb64
from envelope import Aead, digest, split, LIMIT
import publication as pub
from native_helpers import sha
from reconcile import readiness, classifications, effect_plan, apply as reconcile_apply, MUTABLE
NEEDS='ORGO_CURRENT_LOCAL_PILOT_PASS_PRODUCTION_BLOCKED'
HISTORICAL_12_PINS=json.loads((HERE/'pins_12.json').read_text())
REVIEWED_PINS=json.loads((HERE/'pins_14.json').read_text())
PINS=dict(REVIEWED_PINS)
# Only these two owner-editable paths may vary; the reviewed baseline is never rewritten.
EDITABLE=frozenset({
    'Orgo/Orgo/apps/api/src/orgo/modules/education/education.contract.ts',
    'Orgo/Orgo/apps/api/test/integration/education-session-e2e.test.ts',
})
BACKUP_EXCLUSIONS=frozenset({
    'Orgo/Orgo/apps/api/src/orgo/modules/education/education.contract.ts.phase4.bak',
    'Orgo/Orgo/apps/api/test/integration/education-session-e2e.test.ts.rate-limit.bak',
})
SNAPSHOT={}

HISTORICAL_CATALOG=b.CAT
CAT=json.loads((HERE/'catalog_12.json').read_text())
# Current runtime only. Original catalog.json and historical manifests remain immutable.
b.CAT=CAT
ROLES, HISTORY, SCHEMAS=b.ROLES,b.HISTORY,a.SCHEMAS
require=b.require
grants=b.grants
def need(v,reason):
    if not v:raise q.ProbeFailure(reason)
def dumpjson(v):return json.dumps(v,indent=2,sort_keys=True,ensure_ascii=True).encode('utf-8')
def receipt(path,value):replace(path,dumpjson(value))
def strict_dir(p):
    need(p.is_dir() and not p.is_symlink() and not getattr(p.lstat(),'st_file_attributes',0)&0x400,'private_directory_required')
    return p
def fresh_run(root):
    root=root.absolute()
    need(root.exists(),'data_root_must_exist')
    strict_dir(root)
    # Reject links/junctions in ancestors. No old state ever reused.
    for p in (root,*root.parents):strict_dir(p)
    x=root/('orgo-pilot-'+uuid.uuid4().hex);x.mkdir(mode=0o700)
    return x
def prior():
    path=HERE/'Kristal_Operations_Lot10H_Result_045bff75974a.zip'
    with zipfile.ZipFile(path) as z:
        need(z.testzip() is None,'prior_report_crc')
        r=json.loads(z.read('report.json'))
    groups=[r['checks'],r['graceful']['checks'],r['emergency']['checks']]
    need(r['status']==h.PASS_NATIVE and [len(x) for x in groups]==[40,58,44] and all(v['verdict']=='PASS' for x in groups for v in x.values()),'prior_report_scope')
    need(r['checks']['owner_pins_before']['evidence']==r['checks']['owner_pins_after']['evidence']==542,'prior_owner_pins')
    return {'status':r['status'],'report_sha256':digest(path.read_bytes()),'prior_native_checks':102}
def pack():
    data=json.loads((HERE/'pack_pins.json').read_bytes())
    for k,v in data.items():
        p=HERE/k;need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(HERE) and digest(p.read_bytes())==v,'pack_integrity')
    return len(data)
class PersistentPG(b.ProvisionPG):
    def __init__(self,root,run):
        super().__init__(root)
        self.run=run;self.name=run.name;self.volume=run.name+'-data';self.label=run.name
        self.cid=None
    def verify_container(self):
        obj=json.loads(self.cmd('inspect',self.cid).stdout)[0]
        host=obj['HostConfig'];bind=(obj['NetworkSettings']['Ports'].get('5432/tcp') or [])
        mounts=[x for x in obj['Mounts'] if x['Type']!='tmpfs']
        need(obj['Id']==self.cid and obj['Name']=='/'+self.name and obj['Config']['Labels'].get('koa.operations.pilot')==self.label
             and obj['Image']==self.image_id and host['NetworkMode']=='bridge' and not host.get('Binds') and not host.get('Privileged') and not host.get('VolumesFrom')
             and host['RestartPolicy']['Name']=='no' and len(bind)==1 and bind[0]['HostIp']=='127.0.0.1'
             and len(mounts)==1 and mounts[0]['Type']=='volume' and mounts[0]['Name']==self.volume and mounts[0]['Destination']=='/var/lib/postgresql/data'
             and set(obj['NetworkSettings']['Ports'])=={'5432/tcp'},'pilot_container_scope')
        self.port=int(bind[0]['HostPort']);need(0<self.port<65536,'pilot_port')
    def start(self):
        ctx=json.loads(self.cmd('context','inspect').stdout)[0]['Endpoints']['docker']['Host'];need(ctx.startswith(('npipe://','unix://')),'remote_docker_refused')
        self.image_id=json.loads(self.cmd('image','inspect','postgres:16').stdout)[0]['Id']
        need(re.fullmatch('sha256:[a-f0-9]{64}',self.image_id),'image_identity')
        need(self.cmd('container','inspect',self.name,ok=False).returncode!=0 and self.cmd('volume','inspect',self.volume,ok=False).returncode!=0,'pilot_resource_already_exists')
        self.cmd('volume','create','--label','koa.operations.pilot='+self.label,self.volume)
        vi=json.loads(self.cmd('volume','inspect',self.volume).stdout)[0]
        need(vi['Name']==self.volume and vi['Labels'].get('koa.operations.pilot')==self.label,'pilot_volume_scope')
        secretfile=self.run/'bootstrap.env';write_new(secretfile,('POSTGRES_PASSWORD='+self.password+'\n').encode())
        try:
            result=self.cmd('run','-d','--pull=never','--name',self.name,'--label','koa.operations.pilot='+self.label,'--network','bridge','--restart=no','--publish','127.0.0.1::5432/tcp','--mount','type=volume,source='+self.volume+',target=/var/lib/postgresql/data','--tmpfs','/tmp:rw,size=256m','--env-file',str(secretfile),'--env','POSTGRES_USER=fixture','--env','POSTGRES_DB=fixture_source','--env','POSTGRES_HOST_AUTH_METHOD=scram-sha-256',self.image_id,'-c','timezone=UTC','-c','max_prepared_transactions=0',timeout=90)
            self.cid=result.stdout.decode().strip()
            need(re.fullmatch(r'[0-9a-f]{64}',self.cid),'container_identity')
            self.verify_container()
            receipt(self.run/'resources.json',{'container':self.cid,'name':self.name,'volume':self.volume,'label':self.label,'image':self.image_id})
        finally:secretfile.unlink(missing_ok=True)
        for _ in range(60):
            if self.exec('pg_isready','-U','fixture','-d','fixture_source',ok=False).returncode==0 and self.exec('sh','-c','test "$(cat /proc/1/comm)" = postgres',ok=False).returncode==0:break
            time.sleep(1)
        else:need(False,'postgres_readiness')
        need(int(self.sql('fixture_source','SHOW server_version_num'))//10000==16,'postgres_version')
        self.versions={k:re.search(r'\b16\.\d+\b',self.exec(k,'--version').stdout.decode()).group() for k in ('pg_dump','pg_restore')}
        self.versions['server']=re.search(r'\b16\.\d+\b',self.sql('fixture_source','SHOW server_version')).group()
        return {'persistent_volume':True,'loopback_only':True,'server':self.versions['server'],'restart_disabled':True}
    def close(self):
        # Preserve the container and volume. Stop exact ID only; no removal.
        if not self.cid:return {'created':False}
        obj=json.loads(self.cmd('inspect',self.cid).stdout)[0]
        need(obj['Id']==self.cid and obj['Config']['Labels'].get('koa.operations.pilot')==self.label,'stop_scope_refused')
        if obj['State']['Running']:self.cmd('stop','--time','15',self.cid,timeout=40)
        obj=json.loads(self.cmd('inspect',self.cid).stdout)[0]
        need(not obj['State']['Running'],'postgres_still_running')
        need(self.cmd('volume','inspect',self.volume,ok=False).returncode==0,'persistent_volume_missing')
        return {'container_stopped':True,'volume_retained':True}
    def history_expected(self,st):
        h=self.history();paths=sorted((st/'apps/api/prisma/migrations').glob('*/migration.sql'));expected=[[p.parent.name,b.sha(p)] for p in paths]
        require(len(h)==len(paths)==3 and [r[:2] for r in h]==expected and all(r[2] is True and r[3] is True and r[4]>=1 for r in h),'actual migration history mismatch');return h
    def policy(self,db,writers,backup=None):
        self.sql(db,grants(writers,backup))
        for role in writers:
            for privilege in ('SELECT','INSERT','UPDATE','DELETE'):
                require(self.sql(db,f"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND c.relname<>'_prisma_migrations' AND has_table_privilege('{role}',c.oid,'{privilege}')").strip()==str(len(CAT['tables'])),'writer ACL missing')
            require(self.sql(db,f"SELECT has_table_privilege('{role}','{HISTORY}','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_schema_privilege('{role}','public','CREATE') OR has_schema_privilege('{role}','insights','CREATE')").strip()=='f','unexpected writer ACL')
            require(self.sql(db,f"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND (has_table_privilege('{role}',c.oid,'TRUNCATE,REFERENCES,TRIGGER') OR has_table_privilege('{role}',c.oid,'SELECT WITH GRANT OPTION,INSERT WITH GRANT OPTION,UPDATE WITH GRANT OPTION,DELETE WITH GRANT OPTION'))").strip()=='0','excess table privilege')
        for role in writers:
            for seq in CAT['sequences']:
                require(self.sql(db,f"SELECT has_sequence_privilege('{role}','{seq}','USAGE') AND has_sequence_privilege('{role}','{seq}','SELECT') AND NOT has_sequence_privilege('{role}','{seq}','UPDATE,USAGE WITH GRANT OPTION,SELECT WITH GRANT OPTION')").strip()=='t','sequence ACL mismatch')
            require(self.sql(db,f"SELECT has_database_privilege('{role}',current_database(),'CONNECT') AND NOT has_database_privilege('{role}',current_database(),'CREATE,TEMPORARY,CONNECT WITH GRANT OPTION')").strip()=='t','database ACL mismatch')
            for schema in ('public','insights'):
                require(self.sql(db,f"SELECT has_schema_privilege('{role}','{schema}','USAGE') AND NOT has_schema_privilege('{role}','{schema}','CREATE,USAGE WITH GRANT OPTION')").strip()=='t','schema ACL mismatch')
            require(self.sql(db,f"SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname IN ('public','insights') AND t.typtype='e' AND has_type_privilege('{role}',t.oid,'USAGE') AND NOT has_type_privilege('{role}',t.oid,'USAGE WITH GRANT OPTION')").strip()==str(len(CAT['types'])),'enum ACL mismatch')
            require(self.sql(db,f"SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname IN ('public','insights') AND has_function_privilege('{role}',p.oid,'EXECUTE') AND NOT has_function_privilege('{role}',p.oid,'EXECUTE WITH GRANT OPTION')").strip()==str(len(CAT['functions'])),'routine ACL mismatch')
        require(self.sql(db,"SELECT count(*) FROM pg_namespace n CROSS JOIN LATERAL aclexplode(COALESCE(n.nspacl,acldefault('n',n.nspowner))) a WHERE n.nspname IN ('public','insights') AND a.grantee=0").strip()=='0','PUBLIC schema privilege remains')
        require(self.sql(db,"SELECT count(*) FROM pg_database d CROSS JOIN LATERAL aclexplode(COALESCE(d.datacl,acldefault('d',d.datdba))) a WHERE d.datname=current_database() AND a.grantee=0").strip()=='0','PUBLIC database privilege remains')
        # PUBLIC ACL checked via grantee zero in the actual object ACL; NULL ACL is evaluated using acldefault.
        for sql in ("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl,acldefault(CASE WHEN c.relkind='S' THEN 's' ELSE 'r' END::\"char\",c.relowner))) a WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p','S') AND a.grantee=0", "SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE n.nspname IN ('public','insights') AND a.grantee=0", "SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace CROSS JOIN LATERAL aclexplode(COALESCE(t.typacl,acldefault('T',t.typowner))) a WHERE n.nspname IN ('public','insights') AND t.typtype='e' AND a.grantee=0"):
            require(self.sql(db,sql).strip()=='0','PUBLIC object privilege remains')
        if backup:
            require(self.sql(db,f"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND has_table_privilege('{backup}',c.oid,'SELECT') AND NOT has_table_privilege('{backup}',c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,SELECT WITH GRANT OPTION')").strip()==str(len(CAT['tables'])+1),'backup ACL mismatch')
        if backup:
            for seq in CAT['sequences']:
                require(self.sql(db,f"SELECT has_sequence_privilege('{backup}','{seq}','SELECT') AND NOT has_sequence_privilege('{backup}','{seq}','USAGE,UPDATE,SELECT WITH GRANT OPTION')").strip()=='t','backup sequence ACL mismatch')
        require(self.sql(db,"SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member WHERE r.rolname IN ("+','.join("'"+r+"'" for r in ROLES)+")").strip()=='0','role membership unexpected')
        require(self.sql(db,"SELECT count(*) FROM pg_roles WHERE rolname IN ("+','.join("'"+r+"'" for r in ROLES)+") AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)").strip()=='0','role attributes unexpected')
        return {'writers':list(writers),'backup':backup,'history_writer_access':False,'memberships':0}
    def inventory(self,db):
        # Real, variable table/row inventory, not 2 synthetic organizations.
        names=self.sql(db,"SELECT json_build_array(n.nspname,c.relname)::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') ORDER BY n.nspname,c.relname")
        tables={}
        for line in names.splitlines():
            schema,table=json.loads(line);name=schema+'.'+table
            need(name in set(b.CAT['tables'])|{b.HISTORY},'unknown_table')
            rows=self.sql(db,f'SELECT to_jsonb(t)::text FROM {b.ident(name)} t ORDER BY to_jsonb(t)::text COLLATE "C"').encode()
            tables[name]={'rows':len(rows.splitlines()),'sha256':digest(rows)}
        need(set(tables)==set(b.CAT['tables'])|{b.HISTORY},'table_inventory')
        seq={}
        for name in b.CAT['sequences']:seq[name]=self.sql(db,'SELECT last_value,is_called FROM '+b.ident(name)).strip()
        need(self.sql(db,'SELECT count(*) FROM pg_largeobject_metadata').strip()=='0','large_objects_unsupported')
        # Do not silently omit external payloads. First operable profile is DB-only.
        need(self.sql(db,'SELECT count(*) FROM public.email_attachments').strip()=='0','external_attachments_require_owner_storage_adapter')
        return {'tables':tables,'sequences':seq,'email_dependencies':[]}
class PilotBatch(e.DurableBatch):
    def __init__(self,pg,stage,work,flags,paths,password):
        super().__init__(pg,stage,work,flags,paths);self.admin_password=password
    def make(self,*args,**kw):
        env=super().make(*args,**kw);f.ksm.fixture_environment(env);return env
    def seed_owner(self):
        env=self.make('seed',operation=uuid.uuid4().hex)
        env.update(ORGO_ADMIN_PASSWORD=self.admin_password,ORGO_ORGANIZATION='pilot-orgo',ORGO_ADMIN_EMAIL='pilot-admin@example.test',ORGO_ORGANIZATION_NAME='Orgo Pilot')
        args=[q.node(),*self.loader_flags,str(b.HERE/'driver.cjs'),'--import',self.paths['tsx'],str(self.api/'prisma/protected-seed.ts')]
        code,log=self.one(args,env,150);ev=r2.observed_events(log)
        need(code==0 and ev.count(('orgo.protected.maintenance_consumed','seed'))==1 and ev.count(('orgo.protected.maintenance_complete','seed'))==1,'protected_seed_failed')
        need(self.pg.sql('fixture_source',"SELECT count(*) FROM user_accounts WHERE email='pilot-admin@example.test'").strip()=='1','seed_absent')
        return True
    def start_real_worker(self):
        before=self.hb();self.wp,self.wlog=self.spawn(self.entry_args('worker'),self.env('worker'))
        def observed():need(self.wp.poll() is None,'worker_exit');return self.hb()>before
        q.wait_for(observed,40)
        need(self.count("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND usename='fixture_worker'")>0,'worker_identity_absent')
        return {'heartbeat':True,'worker_session':True}
def get_manifest(binding,blobs,versions):
    need(set(blobs)=={'database.dump','snapshot.json'} and all(type(raw) is bytes and 0<len(raw)<=cons.LIMIT for raw in blobs.values()),'member_inventory')
    return {'contract':cons.CONTRACT,'checkpoint_id':binding['checkpoint_id'],'owner':'orgo','fixture_only':True,'instance_id':binding['instance'],'scope':'database-only-pilot','source':binding,'versions':versions,'capture_protocol':'10e-frozen/11-local-pilot','coverage':['public','insights','migration-history','inline-work-attachments'],'exclusions':['cluster-roles','old-acl','fence_guard','secrets-store','external-attachments-refused','real-provider-state'],'prerequisites':['reviewed Orgo application','PostgreSQL 16','separate deployment credentials','external effect reconciliation'],'members':[{'path':p,'role':cons.MEMBERS[p][0],'media_type':cons.MEMBERS[p][1],'size':len(blobs[p]),'sha256':cons.sha(blobs[p])} for p in sorted(blobs)]}
@contextlib.contextmanager
def database_only_codec():
    # Preserve exact 10H code; explicitly narrow codec membership to DB-only.
    original=cons.MEMBERS.copy();old=cons.make_manifest;old2=secure.make_manifest
    cons.MEMBERS.clear();cons.MEMBERS.update({k:v for k,v in original.items() if k in ('database.dump','snapshot.json')})
    cons.make_manifest=secure.make_manifest=get_manifest
    try:yield
    finally:
        cons.MEMBERS.clear();cons.MEMBERS.update(original);cons.make_manifest=old;secure.make_manifest=old2
def publish_once(run,aead,archive,scope):
    expected=digest(archive);root=run/'published';root.mkdir(mode=0o700)
    client=pc.Client(aead,run/'custody',scope,expected);client.create()
    raw=client.seal(archive);name=split(raw)[0]['envelope_id']+'.kops'
    result=pub.publish(root,name,raw);client.admit(pub.read_committed(root,name))
    fresh=pc.Client(aead,run/'custody',scope,expected)
    decoded=unb64(fresh.open(pub.read_committed(root,name))['archive'],LIMIT)
    need(decoded==archive,'archive_readback')
    write_new(run/'checkpoint.json',dumpjson({'scope':scope,'archive_sha256':expected,'publication':name}))
    return decoded,{'initial':result,'archive_sha256':expected,'persistent_readback':True,'physical_independence':False,'rotation_not_required_for_first_publication':True}
def build_capture(pg,x,run,tools,env,before,archive):
    f.bridge.base=e
    anchor=f.bridge.binding(x);binding={**anchor,'checkpoint_id':uuid.uuid4().hex,'utc':r2.utc()}
    data=pg.exec('cat','/tmp/10a.dump').stdout
    need(data.startswith(b'PGDMP') and digest(data)==archive['sha256'],'dump_digest')
    pins=PINS;prefix='Orgo/Orgo/apps/api/'
    versions={'postgres':pg.versions,'prisma':'5.14.0','application_version':'0.2.0','source_snapshot_sha256':snapshot_id(),'schema_sha256':pins[prefix+'prisma/schema.prisma'],'migrations':{k.rsplit('/',2)[1]:v for k,v in pins.items() if k.startswith(prefix+'prisma/migrations/') and k.endswith('/migration.sql')}}
    aead=Aead(q.node(),env);old=secure.protect;old_aead=secure.AEAD
    secure.AEAD=aead;secure.protect=lambda _a,_root,raw,scope:publish_once(run,aead,raw,scope)
    work=run/'private-construction'
    try:
        with database_only_codec():rebuilt,expected,_,facts=secure.build_roundtrip(work,tools,binding,{'database.dump':data,'snapshot.json':cons.encode(before)},versions,env)
        need(rebuilt['database.dump']==data and json.loads(rebuilt['snapshot.json'])==before and f.bridge.binding(x)==anchor,'reconstruction_or_anchor')
        pg.exec('rm','/tmp/10a.dump');pg.exec('sh','-c','umask 077; cat > /tmp/10a.dump',data=rebuilt['database.dump'])
        need(pg.exec('cat','/tmp/10a.dump').stdout==data,'decoded_dump_transport')
        # pg_restore runs via docker exec as OS root, same as inherited fixture.
        shutil.rmtree(work)
        return {'archive_bytes':facts['archive_bytes'],'archive_sha256':facts['archive_sha256'],'diag':facts['diag']['counts'],'authenticated_reconstruction':True,'original_removed':True,'external_attachments':0}
    finally:secure.protect=old;secure.AEAD=old_aead
def current_provenance():
    old=f.ksm.pins()
    proof=HERE/'Kristal_Operations_Lot11_Result_aad2db421ac4.zip'
    delta=HERE/'Kristal_Lot12_Orgo_Delta_f57e5c3bc858.zip'
    need(digest(proof.read_bytes())=='d5bdcc772918b8691514b99adfcd2f0983cc0f605dd5db12330d350b93bd1088' and digest(delta.read_bytes())=='3d6bfa4542096d1268bd4966111d65574009b9dfb44c8ff3204e7a82fa29fc97','current_proof_hash')
    with zipfile.ZipFile(proof) as z:
        need(z.testzip() is None,'lot11_crc');r=json.loads(z.read('report.json'))
    checks=r['checks']
    need(r['status']=='PILOT_RESTORE_CLOSED_OWNER_DRIFT_PENDING' and len(checks)==25 and all(v['verdict']=='PASS' for v in checks.values()) and r['target_activation'] is False,'lot11_receipt')
    need(checks['restore_equal']['evidence'] is True and checks['restore_closed']['evidence']['target_business_tables']==78,'lot11_restore_facts')
    observed=checks['owner_observation_after']['evidence']
    with zipfile.ZipFile(delta) as z:
        need(z.testzip() is None,'delta_crc');dr=json.loads(z.read('owner_drift.json'));exported=dr['exported_sha256']
        changes={x['path']:x['actual_sha256'] for x in dr['differences']}
        expected={x['path']:x['actual_sha256'] for x in observed['non_tool_differences']}
        need(changes==expected and len(changes)==5 and set(dr['extra_paths'])==set(observed['extra_paths']) and len(dr['extra_paths'])==8 and not dr['inventory_failures'],'delta_scope')
        need(set(exported)==set(changes)|set(dr['extra_paths']) and len(exported)==13 and all(exported[k]==v for k,v in changes.items()),'delta_member_inventory')
        need(set(z.namelist())=={'owner_drift.json'}|{'current/'+k for k in exported},'delta_archive_inventory')
        need(all(digest(z.read('current/'+k))==h for k,h in exported.items()),'delta_hash')
        need(HISTORICAL_12_PINS=={**old,**exported} and len(HISTORICAL_12_PINS)==550,'reviewed_lot12_pins')
    need(CAT=={**HISTORICAL_CATALOG,'tables':sorted(HISTORICAL_CATALOG['tables']+['public.tandem_education_sessions'])},'reviewed_catalog')
    delta14=HERE/'Kristal_Lot14_Orgo_Delta_dba9faafcb58.zip'
    need(digest(delta14.read_bytes())=='d1fd3931a19217585ca624939618d48cf687361d87691aac270df3700a542174','lot14_delta_hash')
    with zipfile.ZipFile(delta14) as z:
        need(z.testzip() is None,'lot14_delta_crc')
        dr=json.loads(z.read('owner_drift.json'))
        changes={x['path']:x['actual_sha256'] for x in dr['differences']}
        extras=set(dr['extra_paths'])-BACKUP_EXCLUSIONS
        exported=dr['exported_sha256']
        need(len(changes)==6 and len(extras)==3 and dr['expected_pins']==550 and not dr['inventory_failures'] and not dr['owner_modified'],'lot14_delta_scope')
        need(all(HISTORICAL_12_PINS[x['path']]==x['expected_sha256'] for x in dr['differences']) and not extras&set(HISTORICAL_12_PINS),'lot14_delta_original')
        need(set(exported)==set(changes)|extras and all(exported[k]==v for k,v in changes.items()),'lot14_delta_members')
        need(set(z.namelist())=={'owner_drift.json'}|{'current/'+k for k in exported} and len(z.namelist())==10,'lot14_delta_inventory')
        need(all(digest(z.read('current/'+k))==h for k,h in exported.items()),'lot14_delta_bytes')
        need(REVIEWED_PINS=={**HISTORICAL_12_PINS,**exported} and len(REVIEWED_PINS)==553,'lot14_reviewed_pins')
    return {'lot11_pass':25,'lot12_pins':550,'current_pins':553,'modified':5,'added':8,'lot14_modified':6,'lot14_added':3,'business_tables':79,'historical_reports_unchanged':True}

def inspect_current(root,pins):
    report,_=g.owner_check.inspect(root,pins=pins,allowed=frozenset())
    changes=report['differences']
    allowed={x['path']:x.get('actual_sha256') for x in changes if x.get('path') in EDITABLE and x.get('actual_sha256') and 'error_kind' not in x}
    bad=[x['path'] for x in changes if x.get('path') not in allowed]
    extra=set(report['extra_paths'])
    if bad or extra-BACKUP_EXCLUSIONS or report['inventory_failures']:
        raise q.ProbeFailure('owner_inventory_changed',differences=len(changes),extra=len(extra),inventory_errors=len(report['inventory_failures']),paths=sorted(set(bad)|(extra-BACKUP_EXCLUSIONS)))
    return {'live_editable_hashes':{k:allowed.get(k,pins[k]) for k in sorted(EDITABLE)},'excluded_backup_paths':sorted(extra&BACKUP_EXCLUSIONS),'strict_pins':len(REVIEWED_PINS)-len(EDITABLE)}

def snapshot_id():
    return digest(dumpjson(PINS))

def capture_snapshot(root):
    # Freeze bytes, not the live repository. A subsequent edit of either file
    # cannot change the staged runtime or its checkpoint version binding.
    observed=inspect_current(root,REVIEWED_PINS)
    captured={}
    for rel,expected in observed['live_editable_hashes'].items():
        path=g.owner_check.target(root,rel)
        need(path.stat().st_size<=2*1024*1024,'editable_snapshot_too_large')
        raw=path.read_bytes()
        need(digest(raw)==expected and len(raw)<=2*1024*1024,'editable_changed_during_snapshot')
        captured[rel]=raw
    PINS.clear();PINS.update(REVIEWED_PINS);PINS.update({k:digest(v) for k,v in captured.items()})
    SNAPSHOT.clear();SNAPSHOT.update(captured)
    return current_owners(root)

def current_owners(root):
    observed=inspect_current(root,PINS)
    return {**observed,'snapshot_pins':len(PINS),'source_snapshot_sha256':snapshot_id(),
            'snapshot_editable_hashes':{k:PINS[k] for k in sorted(EDITABLE)},
            'live_editable_matches_snapshot':all(observed['live_editable_hashes'][k]==PINS[k] for k in EDITABLE),
            'editable_files_reviewed_by_assistant':False,'no_rebaseline':True}

def prisma_current(n,root,st,paths):
    folder=st/'prisma-pair';folder.mkdir()
    owner=folder/'owner.prisma';generated=folder/'generated.prisma'
    staged=st/'apps/api/prisma/schema.prisma'
    shutil.copyfile(staged,owner)
    need(b.sha(owner)==PINS['Orgo/Orgo/apps/api/prisma/schema.prisma'],'schema_pin_mismatch')
    env={**q.clean_env(),'DATABASE_URL':'postgresql://test:test@127.0.0.1:1/format_only','PRISMA_HIDE_UPDATE_MESSAGE':'1','CHECKPOINT_DISABLE':'1'}
    output=b.must(n,[q.node(),str(HERE/'prisma_pair.mjs'),str(root),str(generated)],env,60)
    need(output.count('LOT12_PRISMA_PAIR_STAGED')==1 and generated.is_file(),'prisma_pair_missing')
    # Format both isolated copies with the installed version already checked by resolve.mjs.
    # No semantic difference is accepted, and the installed client is never regenerated.
    for path in (owner,generated):
        b.must(n,[q.node(),str(HERE/'format_driver.cjs'),paths['cli'],'format','--schema',str(path)],env,90,True)
    normalize=lambda path:path.read_text(encoding='utf-8-sig').replace('\r\n','\n').strip()
    need(normalize(owner)==normalize(generated),'current_generated_prisma_schema_differs')
    need(b.sha(staged)==PINS['Orgo/Orgo/apps/api/prisma/schema.prisma'],'stage_schema_changed')
    return {'mode':'both_formatted_by_prisma_5_14_0','match':True,'generated_client_untouched':True,'schema_pin_verified':True}

def education_fixture(pg):
    # A structurally valid, cancelled synthetic storage row only, not a domain flow.
    # All identifiers apart from the seeded teacher/organization are synthetic.
    actor=pg.val('fixture_seed',"SELECT json_build_array(id,organization_id)::text FROM user_accounts WHERE email='pilot-admin@example.test'")
    teacher,org=json.loads(actor)
    for x in (teacher,org):need(str(uuid.UUID(x))==x,'education_fixture_identity')
    world,release,learner,session=[str(uuid.uuid4()) for _ in range(4)]
    plan={'format':'koa.education-plan/1','mission_id':'storage-pilot','source_version':'1','title':'Synthetic conservation only','fiction':'Synthetic conservation only','pattern':'storage','course_id':None,'roles':['learner'],'steps':[{'id':'step','role':'learner','instruction':'Synthetic conservation only','kind':'task','depends_on':[],'curriculum_ids':[],'validation':'human_review'}],'fragments':[],'joins':[],'activities':[],'offers':[],'help_enabled':False}
    state={'assignments':{'learner':learner},'tasks':{},'submissions':{},'shared':[],'offers':{},'help':[]}
    encoded=lambda v:json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    fingerprint=digest(encoded({'plan':plan,'assignments':state['assignments'],'world_id':world,'release_id':release}).encode())
    # Payload uses only fixed literals and canonical validated/generated UUIDs.
    pg.role_sql('fixture_seed',f"""INSERT INTO public.tandem_education_sessions
      (id,organization_id,teacher_id,world_id,release_id,status,revision,plan_hash,plan,state,updated_at)
      VALUES ('{session}','{org}','{teacher}','{world}','{release}','cancelled',0,'{fingerprint}',
      '{encoded(plan)}'::jsonb,'{encoded(state)}'::jsonb,now());""")
    need(pg.val('fixture_seed','SELECT count(*) FROM public.tandem_education_sessions')=='1','education_fixture_row_missing')
    return {'rows':1,'status':'cancelled','synthetic_storage_only':True,'worlds_peer_contacted':False,'identity':'fixture_seed'}


def stage_current(root,st):
    count=0
    for rel,h in PINS.items():
        if not rel.startswith("Orgo/Orgo/"):continue
        path=rel.removeprefix("Orgo/Orgo/")
        if not(path.startswith(('apps/api/src/','apps/api/prisma/','apps/api/test/')) or path in r2.STAGE_EXTRA):continue
        dest=st/path;dest.parent.mkdir(parents=True,exist_ok=True)
        if rel in EDITABLE:
            need(rel in SNAPSHOT,'editable_snapshot_missing')
            dest.write_bytes(SNAPSHOT[rel])
        else:shutil.copyfile(g.owner_check.target(root,rel),dest)
        require(b.sha(dest)==h,'staged owner hash mismatch');count+=1
    api=st/'apps/api';shutil.copyfile(b.HERE/'resolve.mjs',api/'resolve.mjs')
    (api/'tsconfig.stage.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'rootDir':'src','outDir':'dist','sourceMap':False,'noEmitOnError':True},'include':['src/**/*.ts'],'exclude':['test','prisma','dist']}))
    (api/'tsconfig.typecheck.json').write_text(json.dumps({'extends':'./tsconfig.json','compilerOptions':{'noEmit':True},'include':['src/**/*.ts','test/**/*.ts','prisma/*.ts']}))
    shutil.copyfile(e.d.adopted.HERE/'pglite_fixture.mjs',st/'scripts/pglite_fixture.mjs')
    graph=r2.relative_graph(st)
    paths=sorted((api/'prisma/migrations').glob('*/migration.sql'));require(len(paths)==3 and b.catalog_from_sql(paths)==b.CAT,'migration catalog differs')
    return {'copied':count,'modified':0,'new':0,'migrations':3,'relative_imports_checked':graph,'migration_catalog_preserved':True,'source_snapshot_sha256':snapshot_id(),'editable_files_frozen':len(SNAPSHOT)}

def business_snapshot(pg,db):
    inv=pg.inventory(db)
    schema=pg.exec('pg_dump','-U','fixture','-d',db,'--schema-only','--no-owner','--no-acl',*SCHEMAS).stdout.decode()
    schema='\n'.join(l for l in schema.splitlines() if not l.startswith(('\\restrict ','\\unrestrict ')))
    inv['schema_sha256']=hashlib.sha256(schema.encode()).hexdigest()
    require(set(inv['tables'])==set(CAT['tables'])|{HISTORY} and set(inv['sequences'])==set(CAT['sequences']),'business inventory mismatch')
    return inv

def validate_toc(toc):
    require(not re.search(r'(?m)^[^;\n].*\bfence_guard\b',toc),'control schema present in archive')
    names=['.'.join(pair) for pair in re.findall(r'(?m)^\d+; \d+ \d+ TABLE DATA (public|insights) (\w+) ',toc)]
    require(len(names)==len(set(names)) and set(names)==set(CAT['tables'])|{HISTORY},'archive table inventory mismatch')
    return len(names)

def scoped_backup(pg):
    pg.role_cmd('fixture_backup','fixture_source','pg_dump','--format=custom','--no-owner','--no-acl',*SCHEMAS,'--file=/tmp/10a.dump')
    data=pg.exec('cat','/tmp/10a.dump').stdout;require(data.startswith(b'PGDMP'),'invalid dump')
    toc=pg.exec('pg_restore','--list','/tmp/10a.dump').stdout.decode()
    return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'table_data_entries':validate_toc(toc),'control_schema_excluded':True}

def restore_persistent_target(self,plan,report):
    # Scope checked against exact local pilot container and fresh named volume, not Compose.
    need(isinstance(self,PersistentPG) and self.provisioned and re.fullmatch(r'orgo-pilot-[0-9a-f]{32}',self.name) and re.fullmatch(r'[0-9a-f]{64}',self.cid or ''),'restore_persistent_scope')
    self.verify_container()
    need(self.sql('fixture_source',"SELECT count(*) FROM pg_database WHERE datname='fixture_restore'").strip()=='0','target_already_exists')
    self.exec('createdb','-U','fixture','-T','template0','-O','fixture_restore_owner','fixture_restore')
    self.sql('fixture_restore','REVOKE CONNECT,TEMPORARY ON DATABASE fixture_restore FROM PUBLIC; REVOKE ALL ON SCHEMA public FROM PUBLIC;'+b.defaults('fixture_restore_owner'))
    need(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p','v','m','S','f')").strip()=='0','target not empty')
    self.open('fixture_restore_owner');need(self.val('fixture_restore_owner','SELECT current_user','fixture_restore')=='fixture_restore_owner','target identity mismatch')
    self.deny_connect('fixture_restore_owner','fixture_source')
    q.check(report,'restore_public_schema_preparation',lambda:a.prepare_public_schema(self,plan))
    q.check(report,'native_pg_restore',lambda:a.run_scoped_restore(self))
    self.catalog('fixture_restore','fixture_restore_owner')
    need(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') AND (has_table_privilege('fixture_api',c.oid,'SELECT') OR has_table_privilege('fixture_worker',c.oid,'SELECT') OR has_table_privilege('fixture_backup',c.oid,'SELECT'))").strip()=='0','source ACL imported')
    self.sql('fixture_restore','REASSIGN OWNED BY fixture_restore_owner TO fixture_target_owner; ALTER DATABASE fixture_restore OWNER TO fixture_target_owner; GRANT CONNECT ON DATABASE fixture_restore TO fixture_target_api,fixture_target_worker;'+b.defaults('fixture_target_owner'))
    self.catalog('fixture_restore','fixture_target_owner');self.policy('fixture_restore',('fixture_target_api','fixture_target_worker'))
    self.fence('fixture_restore_owner');self.deny_connect('fixture_restore_owner','fixture_restore')
    need(self.sql('fixture_restore',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_api','fixture_worker','fixture_migrate','fixture_seed','fixture_backup','fixture_control','fixture_restore_owner') AND has_database_privilege(rolname,'fixture_restore','CONNECT')").strip()=='0','source or restore role retains target CONNECT')
    need(self.sql('fixture_source',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_target_api','fixture_target_worker','fixture_target_owner') AND has_database_privilege(rolname,'fixture_source','CONNECT')").strip()=='0','target retains source CONNECT')
    self.deny_connect('fixture_backup','fixture_restore')
    for r in ('fixture_target_api','fixture_target_worker'):self.deny_connect(r,'fixture_restore');self.deny_connect(r,'fixture_source')
    return {'target_business_tables':len(CAT['tables']),'target_history':1,'source_acl_imported':False,'target_generation_closed':True}


def reconcile_closed(pg,before):
    readiness(pg,q);effects=effect_plan(classifications(pg));changes=reconcile_apply(pg,q)
    after=business_snapshot(pg,'fixture_restore')
    need(set(after['tables'])==set(before['tables']) and all(after[k]==before[k] for k in before if k!='tables'),'non_table_change')
    need(all(after['tables'][t]['rows']==before['tables'][t]['rows'] for t in before['tables']),'row_counts')
    need(all(after['tables'][t]==before['tables'][t] for t in before['tables'] if t not in MUTABLE),'unrelated_mutation')
    need(reconcile_apply(pg,q)=={k:0 for k in changes},'reconciliation_not_idempotent')
    need(business_snapshot(pg,'fixture_restore')==after,'reconcile_second_change')
    need(business_snapshot(pg,'fixture_source')==before,'source_mutated')
    readiness(pg,q)
    return {'identity_changes':changes,'effects':effects,'target_closed':True,'source_preserved':True}
def local_drained(x):
    q.wait_for(lambda:x.ap.poll() is not None and x.wp.poll() is not None,40)
    events=[]
    for purpose,p,log in [('api',x.ap,x.aplog),('worker',x.wp,x.wlog)]:
        x.stop(p);log.finish();ev=f.native_f.events(log);events+=ev
        need(p.returncode==0 and sum(z['event']=='orgo.drain.local_drained' and z['purpose']==purpose and z['active']==0 for z in ev)==1 and not any(z['event']=='orgo.drain.uncertain' for z in ev),'drain_receipt_missing')
    return events
def run_runtime(r,root,st,run,tools,env,hold):
    ck=lambda k,fn:q.check(r,k,fn)
    pg=PersistentPG(HERE,run);x=None
    try:
        with q.dependency_links(root/'Orgo/Orgo',st,r):
            n=q.Native.__new__(q.Native);n.children=[];n.child_logs=[];n.counter=0
            try:
                paths=b.resolve(n,st);ck('prisma_current_pair',lambda:prisma_current(n,root/'Orgo/Orgo',st,paths))
                ck('architecture',lambda:b.must(n,[q.node(),str(st/'scripts/check-architecture.mjs')],q.clean_env(),60) is not None)
                ck('compile_and_typecheck',lambda:r2.build(st));flags=ck('module_graph',lambda:r2.loader(st))
                ck('persistent_postgres',pg.start)
                ck('auth_configuration',pg.auth_configuration);ck('provision_closed',pg.provision);ck('scram_verifiers',pg.scram_verifiers)
                pg.mark('fixture_source');pg.sql('fixture_source','REVOKE EXECUTE ON FUNCTION pg_catalog.pg_control_system() FROM PUBLIC; GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO fixture_migrate,fixture_seed,fixture_api,fixture_worker;')
                password='pilot-'+secrets.token_hex(20)
                runtime=run/'private-runtime';runtime.mkdir(mode=0o700)
                x=PilotBatch(pg,st,runtime,flags,paths,password)
                try:
                    ck('authority',x.start_authority);ck('maintenance_writers_closed',lambda:r2.maintenance_scope(pg))
                    pg.open('fixture_migrate');ck('protected_migrate',lambda:x.maintenance_success('migrate',uuid.uuid4().hex))
                    history=ck('migration_history',lambda:pg.history_expected(st));ck('catalog',lambda:pg.catalog('fixture_source','fixture_migrate'));ck('acl',lambda:pg.policy('fixture_source',b.WRITERS,'fixture_backup'))
                    ck('migration_fenced',lambda:pg.fence('fixture_migrate'));pg.open('fixture_seed');ck('protected_seed',x.seed_owner);ck('education_fixture_row',lambda:education_fixture(pg));ck('seed_fenced',lambda:pg.fence('fixture_seed'))
                    x.phase='active';x.write_registry();fencer=c.Fixture(pg);fencer.instance=uuid.UUID(hex=x.instance)
                    ck('scoped_fencer',lambda:a.install_fence(pg,fencer));pg.open('fixture_backup','fixture_control','fixture_api','fixture_worker')
                    ck('control_boundary',lambda:a.boundary(pg,fencer));ck('actual_api',x.start_api);ck('actual_worker',x.start_real_worker)
                    def login():
                        code,result=q.http(x.port,'POST','/api/v3/auth/login',{'organization':'pilot-orgo','email':'pilot-admin@example.test','password':password})
                        need(code in (200,201) and result.get('ok') is True,'pilot_login')
                        need(q.http(x.port,'GET','/api/v3/tasks',token=result['data']['token'])[0]==200,'pilot_http_read')
                        return {'login':True,'authenticated_read':True}
                    ck('real_http',login)
                    write_new(run/'pilot-access.json',dumpjson({'api':f'http://127.0.0.1:{x.port}','email':'pilot-admin@example.test','organization':'pilot-orgo','password':password}))
                    receipt(run/'status.json',{'phase':'ACTIVE_PILOT','api_port':x.port,'hold_seconds':hold,'production':False})
                    print(f'API locale: http://127.0.0.1:{x.port}\nAcces de test: {run/"pilot-access.json"}\nCapture dans {hold} secondes.',flush=True)
                    deadline=time.monotonic()+hold
                    while time.monotonic()<deadline:
                        need(x.ap.poll() is None and x.wp.poll() is None and x.durable.command('status',{})['phase']=='ACTIVE','pilot_authority_or_process_lost')
                        time.sleep(min(1,max(0,deadline-time.monotonic())))
                    ck('draining',lambda:x.durable.command('drain',{}));events=ck('local_drained',lambda:local_drained(x))
                    ck('independent_committed_fence',lambda:g.fence_resume.fence_pair(pg,fencer,q,r2.require))
                    ck('control_fenced',lambda:pg.fence('fixture_control'));ck('no_other_sessions',lambda:pg.no_other_clients('fixture_source'))
                    facts={'api_receipt':True,'worker_receipt':True,'processes_exited':x.ap.poll()==0 and x.wp.poll()==0,'no_uncertainty':not any(v['event']=='orgo.drain.uncertain' for v in events),'fence_audit':all(fencer.phase(role)=='FENCED' and fencer.state(role)=='false,false' for role in ('fixture_api','fixture_worker')),'no_sessions':x.writers()==0,'no_prepared':pg.sql('fixture_source','SELECT count(*) FROM pg_prepared_xacts').strip()=='0','no_processing':pg.sql('fixture_source',"SELECT count(*) FROM outbox_messages WHERE status='PROCESSING'").strip()=='0','no_running_integration':pg.sql('fixture_source',"SELECT count(*) FROM integration_operations WHERE status='RUNNING'").strip()=='0','history_unchanged':pg.history()==history}
                    ck('capture_gate',lambda:need(x.capture(facts),'capture_gate_refused') or True)
                    before=ck('source_inventory',lambda:business_snapshot(pg,'fixture_source'))
                    # Report only counts, not row fingerprints or actual data.
                    r['checks']['source_inventory']['evidence']={'tables':len(before['tables']),'sequences':len(before['sequences']),'external_attachments':0,'education_rows':before['tables']['public.tandem_education_sessions']['rows']}
                    ck('education_in_capture',lambda:need(before['tables']['public.tandem_education_sessions']['rows']==1,'education_fixture_not_preserved') or True)
                    archive=ck('read_only_dump',lambda:scoped_backup(pg))
                    ck('authenticated_kristal',lambda:build_capture(pg,x,run,tools,env,before,archive))
                    plan=ck('restore_schema_plan',lambda:a.inspect_restore_archive(pg,archive))
                    ck('restore_closed',lambda:restore_persistent_target(pg,plan,r))
                    ck('restore_equal',lambda:need(business_snapshot(pg,'fixture_restore')==before,'restored_inventory_differs') or True)
                    ck('reconciliation_closed',lambda:reconcile_closed(pg,before));ck('education_row_unchanged',lambda:need(business_snapshot(pg,'fixture_restore')['tables']['public.tandem_education_sessions']==before['tables']['public.tandem_education_sessions'],'education_restore_changed') or True)
                    ck('backup_fenced',lambda:pg.fence('fixture_backup'))
                    pg.exec('rm','/tmp/10a.dump')
                    ck('frozen_authority',lambda:need(x.durable.command('status',{})['phase']=='FROZEN','authority_not_frozen') or True)
                    receipt(run/'status.json',{'phase':'FROZEN_AND_RESTORED_CLOSED','production':False,'target_activation':False})
                except BaseException:
                    # No reactivation after uncertainty. Never issue a clean receipt here.
                    try:x.durable.command('quarantine',{})
                    except Exception:pass
                    if pg.provisioned:
                        try:ck('emergency_roles_closed',lambda:pg.fence(*b.ROLES))
                        except Exception:pass
                    raise
                finally:
                    # Stop DB in outer finally even if fencing or child cleanup fails.
                    try:ck('runtime_children_cleanup',x.close)
                    except Exception:r['checks']['child_cleanup']={'verdict':'FAIL'};raise
            finally:
                try:ck('compiler_children_cleanup',n.close)
                except Exception:r['checks']['child_cleanup']={'verdict':'FAIL'};raise
    finally:
        ck('persistent_db_stopped',pg.close)
def verify(run):
    strict_dir(run);cp=json.loads(read_regular(run/'checkpoint.json',128*1024))
    need(set(cp)=={'scope','archive_sha256','publication'},'checkpoint_shape')
    raw=pub.read_committed(run/'published',cp['publication'])
    client=pc.Client(Aead(q.node(),q.clean_env()),run/'custody',cp['scope'],cp['archive_sha256'])
    out=unb64(client.open(raw)['archive'],LIMIT)
    need(digest(out)==cp['archive_sha256'],'checkpoint_digest')
    return {'status':'CIPHERTEXT_AUTHENTICATED','archive_sha256':digest(out),'target_activation':False}
def local_tests():
    import unittest,io
    import test_pilot,test_lot12
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(t) for t in (test_pilot,test_lot12)])
    result=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    need(result.wasSuccessful() and result.testsRun==20 and len(result.skipped)<=1,'pilot_unit_tests')
    return {'passed':result.testsRun-len(result.skipped),'skips':len(result.skipped),'tests':result.testsRun}
def vector(run,tools,env):
    run.mkdir();binding={'instance':'a'*32,'generation':1,'epoch':1,'revision':9,'witness_digest':'b'*64,'facts_digest':'c'*64,'checkpoint_id':'d'*32,'utc':'2026-12-17T00:00:00Z'}
    blobs={'database.dump':b'NON_POSTGRES_TEST_VECTOR\x00\xff','snapshot.json':b'{}'}
    versions={'prisma':'5.14.0','postgres':{'server':'16.test'}}
    aead=Aead(q.node(),env);old=secure.protect;old_aead=secure.AEAD
    secure.AEAD=aead;secure.protect=lambda _a,_root,raw,scope:publish_once(run,aead,raw,scope)
    try:
        with database_only_codec():recovered,_,_,ev=secure.build_roundtrip(run/'construction',tools,binding,blobs,versions,env)
        need(recovered==blobs and verify(run)['status']=='CIPHERTEXT_AUTHENTICATED','vector_recovery')
        return {'type':'NON_POSTGRES_BINARY','members':2,'diag':ev['diag']['counts'],'persistent_readback':True}
    finally:secure.protect=old;secure.AEAD=old_aead
def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));p.add_argument('--data-root',type=Path);p.add_argument('--hold-seconds',type=int,default=0);p.add_argument('--out',type=Path,default=Path.home()/'Downloads');p.add_argument('--preflight',action='store_true');p.add_argument('--accept-test-data-only',action='store_true');p.add_argument('--verify',type=Path);args=p.parse_args(argv)
    if args.verify:
        pack();print(json.dumps(verify(args.verify.absolute()),indent=2));return 0
    args.out.mkdir(parents=True,exist_ok=True);r={'format':'orgo-owner-local-pilot/2','status':'BLOCKED_OR_INCOMPLETE','checks':{},'production':False,'target_activation':False,'full_owner_gates':'NOT_RUN_FULL_OWNER_SCOPE','pack_manifest_sha256':digest((HERE/'pack_pins.json').read_bytes())};ck=lambda k,fn:q.check(r,k,fn)
    start=time.monotonic();run=None;owner_ok=False
    try:
        ck('pack_integrity',pack);ck('10h_native_evidence',prior);ck('lot11_evidence_and_reviewed_delta',current_provenance);ck('local_unit_tests',local_tests)
        ck('owner_pins_before',lambda:capture_snapshot(args.workspace.absolute()));owner_ok=True
        ck('node_runtime',q.node_runtime_facts)
        env=q.clean_env();f.ksm.fixture_environment(env)
        with q.stage_directory(r) as w:
            st=w/'staged';ck('stage_owner',lambda:stage_current(args.workspace.absolute(),st))
            tools=w/'tools';ck('kristal_tools',lambda:cons.stage_tools(args.workspace.absolute(),PINS,tools))
            env={**env,'PYTHONPATH':os.pathsep.join(str(tools/'Kristal'/repo) for repo in ('KristalDiag','Kristal-Manager'))}
            if args.preflight:
                ck('database_only_codec_vector',lambda:vector(w/'vector',tools,env));r['status']='ORGO_CURRENT_PILOT_PREFLIGHT_PASS_NATIVE_NOT_RUN'
            else:
                need(args.accept_test_data_only and args.data_root is not None and 0<=args.hold_seconds<=120,'explicit_test_scope_required')
                need(shutil.which('docker'),'docker_cli_missing')
                run=fresh_run(args.data_root);receipt(run/'status.json',{'phase':'INITIALIZING','production':False})
                run_runtime(r,args.workspace.absolute(),st,run,tools,env,args.hold_seconds)
                ck('fresh_process_archive_readback',lambda:verify(run))
                r['status']=NEEDS
    except (Exception,KeyboardInterrupt) as err:
        r['error']=q.error_facts(err);r['error']['location']=[{'file':Path(t.filename).name,'line':t.lineno,'function':t.name} for t in traceback.extract_tb(err.__traceback__)[-5:]]
        if run:receipt(run/'status.json',{'phase':'BLOCKED','production':False,'target_activation':False,'inspect_resources_before_manual_action':True})
    finally:
        if owner_ok:
            try:ck('owner_pins_after',lambda:current_owners(args.workspace.absolute()))
            except Exception:r['status']='BLOCKED_OR_INCOMPLETE'
        if any(v.get('verdict')=='FAIL' for v in r['checks'].values()):r['status']='BLOCKED_OR_INCOMPLETE'
        r['elapsed_seconds']=round(time.monotonic()-start,3)
        dest=args.out/('Kristal_Operations_Lot12_Native_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:z.writestr('report.json',dumpjson(r));z.writestr('RESUME.txt',r['status']+'\n'+'\n'.join(k+': '+v['verdict'] for k,v in r['checks'].items()))
        print(r['status'],dest,sep='\n',flush=True)
        if run:print('Dossier local prive conserve: '+str(run),flush=True)
    return int(r['status']=='BLOCKED_OR_INCOMPLETE')
if __name__=='__main__':raise SystemExit(main())
