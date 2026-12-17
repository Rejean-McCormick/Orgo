"""Process-owned fixture adapter; inherits the qualified Windows process handling."""
from __future__ import annotations
import importlib.util,json,os,sys,time,uuid,secrets
from pathlib import Path
from durable import *
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'base10d2'))
spec=importlib.util.spec_from_file_location('adopted_10d2',HERE/'base10d2/adopt.py')
adopt=importlib.util.module_from_spec(spec);sys.modules[spec.name]=adopt;spec.loader.exec_module(adopt)
d,q,r2=adopt.d,adopt.q,adopt.d.r2
q.SAFE_MESSAGES.update({'fixture valid requires already ACTIVE authority','fixture valid witness status unavailable','fixture mode unsupported','fixture maintenance fence incomplete','fixture role login or connect absent','fixture launch purpose invalid'})
def uid():return uuid.uuid4().hex
def secret():return secrets.token_hex(32)
def private(path,obj):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'wb') as f:f.write(canonical(obj))
def ready(path,p):
    end=time.monotonic()+15
    while time.monotonic()<end:
        need(p.poll() is None)
        try:
            v=load_json(path.read_bytes())
            if integer(v['port']) and v['port']<65536:return v
        except (OSError,ValueError,KeyError,Denied):pass
        time.sleep(.03)
    raise Denied('service_not_ready')
class Services:
    def __init__(self,owner,work,instance,policy,identity):
        self.owner=owner;self.work=work.resolve();self.work.mkdir()
        self.a=self.work/'authority.sqlite';self.w=self.work/'witness.sqlite';self.wid=uid()
        self.admin=secret();self.wtoken=secret();self.wkey=secret();self.bridge=secret();self.index=0
        self.instance=instance;self.policy=policy;self.identity=identity
        init(self.a,self.w,instance,policy,identity,self.wid,self.wkey)
    def spawn(self,kind,cfg,script,exe):
        self.index+=1;r=self.work/f'{kind}-{self.index}.ready';f=self.work/f'{kind}-{self.index}.json'
        private(f,{**cfg,'ready':str(r)});p,log=self.owner.spawn([str(exe),str(script),str(f)],q.clean_env());info=ready(r,p)
        return p,log,info
    @staticmethod
    def url(info,path):return f"http://127.0.0.1:{info['port']}/{path}"
    def start_witness(self):
        self.wp,self.wlog,self.winfo=self.spawn('witness',{'kind':'witness','db':str(self.w),'witness':self.wid,'admin':self.wtoken,'witnessKey':self.wkey},HERE/'service.py',sys.executable)
        need(self.witness('status',{})['witness']==self.wid)
    def start_authority(self,fault=None):
        self.ap,self.alog,self.ainfo=self.spawn('authority',{'kind':'authority','db':str(self.a),'witness':self.wid,'admin':self.admin,'bridge':self.bridge,'witnessToken':self.wtoken,'witnessKey':self.wkey,'witnessUrl':self.url(self.winfo,'witness'),'fault':fault},HERE/'service.py',sys.executable)
    def start_signer(self):
        self.sp,self.slog,self.info=self.spawn('signer',{'authorityUrl':self.url(self.ainfo,'decision'),'bridge':self.bridge},HERE/'signer.cjs',q.node())
    def start(self):
        self.start_witness();self.start_authority();self.start_signer()
        need(self.command('status',{})['phase']=='MAINTENANCE');return self
    def stop_child(self,p,log):
        self.owner.stop(p);log.finish();need(p.poll() is not None)
    def stop_witness(self):self.stop_child(self.wp,self.wlog)
    def stop_authority(self):self.stop_child(self.ap,self.alog)
    def stop_signer(self):self.stop_child(self.sp,self.slog)
    def witness(self,cmd,args):return witness_call(self.url(self.winfo,'witness'),self.wtoken,self.wkey,cmd,args)
    def command(self,cmd,args=None):return post(self.url(self.ainfo,'admin'),self.admin,{'cmd':cmd,'args':args or {}},timeout=4)
    def register(self,b,token,sql=True):return self.command('register',{'binding':b,'tokenHash':token_hash(token),'sqlObserved':sql})
    def response(self,b,token,phase='check',nonce=None):
        return post(self.url(self.info,'decision'),token,{**b,'nonce':nonce or str(uuid.uuid4()),'phase':phase},timeout=4)
    def config(self,b,token):
        return {'binding':b,'endpoint':self.url(self.info,'decision'),'publicKey':self.info['publicKey'],'keyId':self.info['keyId'],'token':token,'password':secret(),'port':5432}
    def binding(self,purpose,operation=None,**kw):
        return {'audience':'orgo.protected-admission/v1','purpose':purpose,'instance':self.instance,'generation':1,'epoch':1,'role':'fixture_'+purpose,'roleOid':'10001','policy':self.policy,'launch':uid(),'operation':operation or (uid() if purpose in ('migrate','seed') else ''),**self.identity,**kw}
def make_owner():
    n=q.Native.__new__(q.Native);n.children=[];n.child_logs=[];n.counter=0;return n
def fake_identity():return {'database':'fixture_source','databaseOid':'10000','cluster':'1234567890123456789','marker':'ops09-'+uid()}
def decoded(envelope):
    import base64
    need(set(envelope)=={'body','signature'});b=envelope['body'];return load_json(base64.urlsafe_b64decode(b+'='*(-len(b)%4)))
class DurableBatch(r2.Batch):
    """Adapter for exact native 10D scenarios. Control facts originate in fixture harness."""
    current_batch=None
    records=[]
    def __init__(self,*args):
        super().__init__(*args);self.registered=set();self.durable=None;self.forced_loss=False
        DurableBatch.current_batch=self
    def start_authority(self):
        identity={'database':'fixture_source','databaseOid':self.pg.sql('fixture_source','SELECT oid FROM pg_database WHERE datname=current_database()').strip(),'cluster':self.cluster,'marker':self.marker}
        self.durable=Services(self,self.work/'durable-10e',self.instance,self.policy,identity).start()
        self.info=self.durable.info
        return {'loopback':True,'per_launch_token':True,'separate_witness_process':True,'separate_sqlite':True,'physical_independence':False}
    def write_registry(self):
        if self.durable is None:return
        if self.forced_loss:return
        s=self.durable.command('status')
        if self.phase=='active' and s['phase']=='MAINTENANCE':
            sql=self.pg.sql('fixture_source',"SELECT count(*) FROM pg_roles WHERE rolname IN ('fixture_migrate','fixture_seed') AND rolcanlogin").strip()
            sessions=self.pg.sql('fixture_source',"SELECT count(*) FROM pg_stat_activity WHERE usename IN ('fixture_migrate','fixture_seed')").strip()
            if sql!='0' or sessions!='0':raise Denied('fixture maintenance fence incomplete')
            s=self.durable.command('activate',{'maintenanceFenced':True,'predecessorFenced':True,'approvalConsumed':True})
        for launch,item in self.entries.items():
            if launch in self.registered or item['mode']!='valid':continue
            b=item['binding']
            if s['phase']!=('MAINTENANCE' if b['purpose'] in ('migrate','seed') else 'ACTIVE'):continue
            if b['purpose'] not in ('api','worker','migrate','seed'):raise Denied('fixture launch purpose invalid')
            role='fixture_'+b['purpose']
            observed=self.pg.sql('fixture_source',f"SELECT count(*) FROM pg_roles WHERE rolname='{role}' AND rolcanlogin AND has_database_privilege(rolname,current_database(),'CONNECT')").strip()
            if observed!='1':raise Denied('fixture role login or connect absent')
            try:self.durable.register(b,item['token'])
            except Exception as e:raise q.ProbeFailure('durable_launch_registration_failed',purpose=b['purpose'],cause_kind=type(e).__name__) from None
            self.registered.add(launch)
    def mode(self,mode):
        if mode=='valid':
            # The inherited start_api() invokes mode('valid') BEFORE env().
            # This is a read-only guard, never an activation, lease renewal,
            # state transition, registration, or recovery from witness loss.
            if self.durable is None or self.forced_loss:
                raise Denied('fixture valid requires already ACTIVE authority')
            try:s=self.durable.command('status')
            except Exception:raise Denied('fixture valid witness status unavailable') from None
            if s['phase']!='ACTIVE':raise Denied('fixture valid requires already ACTIVE authority')
            return
        elif mode=='draining':need(self.durable.command('drain')['phase']=='DRAINING')
        elif mode=='closed':
            self.durable.stop_witness();self.forced_loss=True
            try:self.durable.command('status')
            except Exception:pass
            else:raise Denied('witness_loss_not_detected')
        else:raise Denied('fixture mode unsupported')
    def capture(self,facts):
        eligible=set(facts)==FIELDS and all(v is True for v in facts.values())
        if not eligible:
            DurableBatch.records.append({'capture':False,'witness_loss':self.forced_loss});return False
        stage='freeze'
        try:
            s=self.durable.command('freeze',{'facts':facts});need(s['phase']=='FROZEN' and s['freeze']['facts_digest']==digest(facts))
            stage='witness_confirmation'
            w=self.durable.witness('status',{});need(w['phase']=='COMMITTED' and w['current']['revision']==s['revision'])
            DurableBatch.records.append({'capture':True,'witness_committed':True,'revision':s['revision'],'facts_digest':s['freeze']['facts_digest']});return True
        except Exception as e:
            DurableBatch.records.append({'capture':False,'failure_stage':stage,'cause_kind':type(e).__name__});return False
