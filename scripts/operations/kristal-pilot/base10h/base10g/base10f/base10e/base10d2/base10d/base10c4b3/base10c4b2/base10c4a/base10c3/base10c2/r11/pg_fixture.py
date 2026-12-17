"""Only fresh local Docker PostgreSQL 16; no host connections, mounts or ports."""
import subprocess, json, time, re, uuid, hashlib, os, shutil
from pathlib import Path
from datetime import datetime, timezone
from codec import require,digest,canon

def utc():return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
ATTACHMENTS={'attachments/email-a.bin':b'fictional mail A\x00\xff','attachments/email-b.bin':b'fictional mail B\x00\xfe'}
class PG:
    def __init__(self, image, root): self.image=image;self.root=root;self.cid=None;self.name='ops08-'+uuid.uuid4().hex;self.docker=shutil.which('docker');require(self.docker,'Docker CLI absent')
    def cmd(self,*args,data=None,timeout=120,ok=True):
        # docker client uses local default context only; reject remote context below.
        env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','HOME','USERPROFILE','LOCALAPPDATA','APPDATA','SYSTEMDRIVE','HOMEDRIVE','HOMEPATH')}
        x=subprocess.run([self.docker,*map(str,args)],input=data,capture_output=True,timeout=timeout,env=env,cwd=self.root)
        if ok and x.returncode: raise RuntimeError('Docker/PG command failed: '+str(args[0])+' | '+x.stderr.decode('utf-8','replace')[-1800:])
        return x
    def __enter__(self):
        ctx=self.cmd('context','inspect').stdout; endpoint=json.loads(ctx)[0]['Endpoints']['docker']['Host']; require(endpoint.startswith(('npipe://','unix://')),'remote Docker refused')
        info=json.loads(self.cmd('image','inspect',self.image).stdout)[0]; iid=info['Id']; require(re.fullmatch(r'sha256:[a-f0-9]{64}',iid),'invalid image id');self.image_id=iid
        try:
            x=self.cmd('run','-d','--pull=never','--name',self.name,'--label','koa.operations.fixture=lot08','--network','none','--tmpfs','/var/lib/postgresql/data:rw,size=768m','--tmpfs','/tmp:rw,size=256m','--env','POSTGRES_USER=fixture','--env','POSTGRES_DB=fixture_source','--env','POSTGRES_HOST_AUTH_METHOD=trust',iid,'-c','listen_addresses=','-c','timezone=UTC',timeout=90)
            self.cid=x.stdout.decode().strip();require(re.fullmatch(r'[0-9a-f]{64}',self.cid),'invalid container id')
            obj=json.loads(self.cmd('inspect',self.cid).stdout)[0]; h=obj['HostConfig'];require(h['NetworkMode']=='none' and not h.get('PortBindings') and not h.get('Binds') and not h.get('Privileged') and not h.get('VolumesFrom') and set(h.get('Tmpfs') or {})=={'/var/lib/postgresql/data','/tmp'} and not any(m['Type']!='tmpfs' for m in obj['Mounts']),'isolation configuration mismatch')
            for _ in range(60):
                x=self.exec('pg_isready','-U','fixture','-d','fixture_source',ok=False)
                if x.returncode==0:
                    # final server has PID 1 (entrypoint's temporary init server is not final)
                    if self.exec('sh','-c','test "$(cat /proc/1/comm)" = postgres',ok=False).returncode==0:break
                time.sleep(1)
            else:raise RuntimeError('PostgreSQL readiness timeout')
            require(self.sql('fixture_source','SHOW server_version_num').strip().isdigit(),'server version absent'); require(int(self.sql('fixture_source','SHOW server_version_num'))//10000==16,'PostgreSQL major mismatch')
            self.versions={k:re.search(r'\b16\.\d+\b',self.exec(k,'--version').stdout.decode()).group() for k in ('pg_dump','pg_restore')};self.versions['server']=re.search(r'\b16\.\d+\b',self.sql('fixture_source','SHOW server_version')).group()
            return self
        except BaseException:self.close();raise
    def close(self):
        if self.cid:
            # only exact newly created container ID, never a name or unrelated process
            x=self.cmd('rm','-f','-v',self.cid,ok=False);require(x.returncode==0,'fixture cleanup failed; inspect container '+self.cid);self.cid=None
    def __exit__(self,*_):self.close()
    def exec(self,*args,**kw):return self.cmd('exec','-i',self.cid,*args,**kw)
    def sql(self,db,sql):
        require(db in ('fixture_source','fixture_restore'),'invalid db'); return self.exec('psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','fixture','-d',db,data=sql.encode('utf-8')).stdout.decode('utf-8')
    def setup(self,orgo):
        db='fixture_source'; paths=sorted((orgo/'apps/api/prisma/migrations').glob('*/migration.sql'))
        for p in paths:self.exec('psql','-X','-q','-1','-v','ON_ERROR_STOP=1','-U','fixture','-d',db,data=p.read_bytes())
        stmts=['BEGIN;']; fixed='2026-01-01T00:00:00Z'
        for i,letter in enumerate('ab',1):
            ids=[f'00000000-0000-4000-8000-{i:04d}{j:08d}' for j in range(1,10)];o,t,e,a,w,p,b,c,idem=ids
            content=ATTACHMENTS[f'attachments/email-{letter}.bin']; h=digest(content); raw=bytes(range(256));status='PENDING' if i==1 else 'SUCCEEDED'
            stmts += [f"INSERT INTO organizations(id,slug,display_name,status,timezone,default_locale,updated_at) VALUES ('{o}','fixture-{letter}','Fixture {letter}','active','UTC','fr','{fixed}');",f"INSERT INTO tasks(id,organization_id,type,category,label,title,description,status,priority,severity,visibility,source,escalation_level,metadata,updated_at) VALUES ('{t}','{o}','fixture','request','fixture','Tâche {letter}','Fiction','PENDING','MEDIUM','MINOR','INTERNAL','manual',0,'{{}}','{fixed}');",f"INSERT INTO email_messages(id,organization_id,from_address,subject,direction,received_at,sensitivity,linked_task_id,updated_at) VALUES ('{e}','{o}','fixture@example.test','Fiction','inbound','{fixed}','normal','{t}','{fixed}');",f"INSERT INTO email_attachments(id,email_message_id,filename,content_type,size_bytes,storage_location,checksum,updated_at) VALUES ('{a}','{e}','email-{letter}.bin','application/octet-stream',{len(content)},'attachments/email-{letter}.bin','{h}','{fixed}');",f"INSERT INTO work_attachments(id,organization_id,subject_type,subject_id,filename,media_type,byte_length,sha256,content) VALUES ('{w}','{o}','task','{t}','fixture.bin','application/octet-stream',256,'{digest(raw)}',decode('{raw.hex()}','hex'));",f"INSERT INTO durable_processes(id,organization_id,subject_type,subject_id,title,plan,plan_hash,status,wake_at,correlation_id,updated_at) VALUES ('{p}','{o}','task','{t}','Fiction','{{}}','{digest(b'{}')}','WAITING_TIMER','2026-01-02T00:00:00Z','fixture-{letter}','{fixed}');",f"INSERT INTO outbox_messages(id,organization_id,type,aggregate_id,payload,status,correlation_id) VALUES ('{b}','{o}','fixture.never-dispatch','{t}','{{}}','{status}','fixture-{letter}');",f"INSERT INTO work_events(id,organization_id,aggregate_type,aggregate_id,event_type,correlation_id,payload) VALUES ('{c}','{o}','task','{t}','fixture','fixture-{letter}','{{}}');",f"INSERT INTO idempotency_records(id,organization_id,operation,key,request_hash,response) VALUES ('{idem}','{o}','fixture','fixture','{digest(b'{}')}','{{}}');"]
        self.sql(db,'\n'.join(stmts+['COMMIT;'])); return paths
    def inventory(self,db):
        # All physical application tables, all rows, ordered JSONB text in C collation; not just Prisma model count.
        raw=self.sql(db,"SELECT json_build_array(n.nspname,c.relname)::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','insights') AND c.relkind IN ('r','p') ORDER BY n.nspname,c.relname;")
        tables={}; quote=lambda s:'"'+s.replace('"','""')+'"'
        for line in raw.splitlines():
            s,t=json.loads(line); full=quote(s)+'.'+quote(t); rows=self.sql(db,f"SELECT to_jsonb(t)::text FROM {full} t ORDER BY to_jsonb(t)::text COLLATE \"C\";").encode(); tables[s+'.'+t]={'rows':len(rows.splitlines()),'sha256':digest(rows)}
        seq={}
        for line in self.sql(db,"SELECT json_build_array(schemaname,sequencename)::text FROM pg_sequences WHERE schemaname IN ('public','insights') ORDER BY 1;").splitlines():
            s,t=json.loads(line);seq[s+'.'+t]=self.sql(db,'SELECT last_value,is_called FROM '+quote(s)+'.'+quote(t)).strip()
        schema=self.exec('pg_dump','-U','fixture','-d',db,'--schema-only','--no-owner').stdout.decode(); schema='\n'.join(l for l in schema.splitlines() if not l.startswith(('\\restrict ','\\unrestrict ')))
        require(tables and tables['public.organizations']['rows']==2 and tables['public.tasks']['rows']==2,'tenant fixture incomplete')
        require(int(self.sql(db,"SELECT count(*) FROM pg_largeobject_metadata"))==0,'unexpected large objects in fixture')
        emails=[json.loads(l) for l in self.sql(db,'SELECT json_build_array(storage_location,size_bytes,checksum)::text FROM email_attachments ORDER BY storage_location').splitlines()]
        require(emails==[[p,len(b),digest(b)] for p,b in sorted(ATTACHMENTS.items())],'external attachment inventory mismatch')
        return {'tables':tables,'sequences':seq,'schema_sha256':digest(schema.encode()),'email_dependencies':emails}
    def dump(self,orgo):
        # No clients other than this command, no API or workers exist. No claim of live freeze implementation.
        require(self.sql('fixture_source',"SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()") .strip()=='0','unexpected writer'); at=utc()
        script=(orgo/'scripts/operations/backup.sh').read_bytes().replace(b'\r\n',b'\n'); self.exec('env','DATABASE_URL=postgresql:///fixture_source?user=fixture','bash','-s','--','/tmp/orgo.dump',data=script)
        b=self.exec('cat','/tmp/orgo.dump').stdout;require(b.startswith(b'PGDMP'),'not PostgreSQL custom dump');return b,at
    def restore(self,orgo,b):
        self.exec('createdb','-U','fixture','fixture_restore');require(self.sql('fixture_restore',"SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%' AND c.relkind IN ('r','p','v','m','S','f')").strip()=='0','target not empty')
        self.exec('sh','-c','umask 077; cat > /tmp/rebuilt.dump',data=b); require(self.exec('cat','/tmp/rebuilt.dump').stdout==b,'transport corruption')
        self.exec('pg_restore','--list','/tmp/rebuilt.dump')
        script=(orgo/'scripts/operations/restore.sh').read_bytes().replace(b'\r\n',b'\n');self.exec('env','RESTORE_DATABASE_URL=postgresql:///fixture_restore?user=fixture','bash','-s','--','--restore-to-empty-database','/tmp/rebuilt.dump',data=script)
    def tenant_negative(self):
        sql="BEGIN; UPDATE work_attachments SET organization_id=(SELECT id FROM organizations WHERE slug='fixture-b') WHERE organization_id=(SELECT id FROM organizations WHERE slug='fixture-a'); ROLLBACK;"
        x=self.exec('psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','fixture','-d','fixture_restore',data=sql.encode(),ok=False);require(x.returncode!=0 and b'Work subject tenant mismatch' in x.stderr,'tenant constraint refusal not observed')
