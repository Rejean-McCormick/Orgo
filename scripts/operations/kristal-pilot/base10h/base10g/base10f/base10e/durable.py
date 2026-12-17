"""10E local fixture. Two separate SQLite databases, explicit no-recovery on divergence."""
from __future__ import annotations
import hashlib,hmac,json,os,re,sqlite3,time,urllib.request,secrets
from contextlib import closing
from pathlib import Path
class Denied(Exception):pass
def need(x):
    if not x:raise Denied('authority_denied')
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def mac(key,x):return hmac.new(bytes.fromhex(key),canonical(x),hashlib.sha256).hexdigest()
def sealed(key,state):return {'state':state,'mac':mac(key,state)}
def token_hash(x):return hashlib.sha256(x.encode()).hexdigest()
def same(a,b):return isinstance(a,str) and isinstance(b,str) and hmac.compare_digest(a,b)
def exact(x,names):need(type(x) is dict and set(x)==set(names.split()))
def hexid(x,n=32):return type(x) is str and re.fullmatch('[a-f0-9]{'+str(n)+'}',x) is not None
def integer(x):return type(x) is int and 0<x<2**53
def now():return time.time_ns()//1_000_000
def load_json(b):
    def pairs(p):
        d={}
        for k,v in p:
            need(k not in d);d[k]=v
        return d
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda _:need(False))
def connect(p):
    p=Path(p);need(p.is_file() and not p.is_symlink() and not getattr(p.lstat(),'st_file_attributes',0)&1024)
    c=sqlite3.connect(p.resolve().as_uri()+'?mode=rw',uri=True,timeout=1.0,isolation_level=None)
    c.execute('PRAGMA journal_mode=DELETE');c.execute('PRAGMA synchronous=EXTRA')
    need(c.execute('PRAGMA synchronous').fetchone()[0]==3)
    return c
def create(p,x):
    p=Path(p)
    fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    with closing(connect(p)) as c:
        c.execute('CREATE TABLE state (id INTEGER PRIMARY KEY CHECK(id=1), body BLOB NOT NULL)')
        c.execute('INSERT INTO state VALUES(1,?)',(canonical(x),))
def read(c):
    rows=c.execute('SELECT id,body FROM state').fetchall()
    need(len(rows)==1 and rows[0][0]==1 and len(rows[0][1])<=4_000_000)
    return load_json(rows[0][1])
def write(c,x):
    data=canonical(x);need(len(data)<=4_000_000)
    need(c.execute('UPDATE state SET body=? WHERE id=1',(data,)).rowcount==1)
def anchor(s):return {'revision':s['revision'],'digest':digest(s)}
def base(instance,policy,identity,witness):
    need(hexid(instance) and hexid(policy,64) and hexid(witness))
    return {'version':1,'instance':instance,'policy':policy,'witness':witness,'identity':identity,'generation':1,'epoch':1,'revision':0,'wall':now(),'phase':'MAINTENANCE','entries':{},'operations':{},'number':0,'nonces':{},'freeze':None,'approval':None,'consumed_approvals':[]}
def init(a,w,instance,policy,identity,witness,key):
    need(not Path(a).exists() and not Path(w).exists() and Path(a).resolve()!=Path(w).resolve())
    identity_ok(identity);s=base(instance,policy,identity,witness)
    create(w,sealed(key,{'version':1,'witness':witness,'phase':'COMMITTED','current':anchor(s),'pending':None}))
    create(a,s)
def validate_anchor(a):
    exact(a,'revision digest');need(type(a['revision']) is int and 0<=a['revision']<2**53 and hexid(a['digest'],64))
def witness_action(path,wid,cmd,args,key):
    with closing(connect(path)) as c:
        c.execute('BEGIN IMMEDIATE')
        envelope=read(c);exact(envelope,'state mac');s=envelope['state'];need(same(envelope['mac'],mac(key,s)))
        exact(s,'version witness phase current pending');need(s['version']==1 and s['witness']==wid and s['phase'] in ('COMMITTED','INTENT'))
        validate_anchor(s['current'])
        if s['phase']=='INTENT':
            validate_anchor(s['pending']);need(s['pending']['revision']==s['current']['revision']+1)
        else:need(s['pending'] is None)
        if cmd=='status':exact(args,'')
        elif cmd=='prepare':
            exact(args,'old new');validate_anchor(args['old']);validate_anchor(args['new'])
            need(s['phase']=='COMMITTED' and s['current']==args['old'] and args['new']['revision']==s['current']['revision']+1)
            s.update(phase='INTENT',pending=args['new']);write(c,sealed(key,s))
        elif cmd=='commit':
            exact(args,'new');need(s['phase']=='INTENT' and s['pending']==args['new'])
            s.update(phase='COMMITTED',current=s['pending'],pending=None);write(c,sealed(key,s))
        else:need(False)
        c.execute('COMMIT');return s
def post(url,token,obj,timeout=1.0,extra=None):
    req=urllib.request.Request(url,data=canonical(obj),headers={'Content-Type':'application/json','Authorization':'Bearer '+token,**(extra or {})},method='POST')
    # No redirects, proxies, or ambient credentials.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):raise Denied('redirect')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(req,timeout=timeout) as r:
        data=r.read(4_100_001);need(len(data)<=4_100_000);return load_json(data)
def witness_call(url,token,key,cmd,args):
    nonce=secrets.token_hex(32);request={'cmd':cmd,'args':args,'nonce':nonce}
    got=post(url,token,request,timeout=1.0)
    exact(got,'result nonce mac');need(got['nonce']==nonce and same(got['mac'],mac(key,{'request':request,'result':got['result']})))
    return got['result']
def identity_ok(x):
    exact(x,'database databaseOid cluster marker')
    need(x['database']=='fixture_source' and type(x['databaseOid']) is str and re.fullmatch('[1-9][0-9]{0,9}',x['databaseOid']) and type(x['cluster']) is str and re.fullmatch('[0-9]{10,24}',x['cluster']) and type(x['marker']) is str and re.fullmatch('ops09-[a-f0-9]{32}',x['marker']))
def binding_ok(b,s):
    exact(b,'audience purpose instance generation epoch role roleOid database databaseOid cluster marker policy launch operation')
    purpose=b['purpose'];need(purpose in ('api','worker','migrate','seed'))
    need(b['audience']=='orgo.protected-admission/v1' and b['instance']==s['instance'] and type(b['generation']) is int and b['generation']==s['generation'] and type(b['epoch']) is int and b['epoch']==s['epoch'] and b['policy']==s['policy'])
    need(b['role']=='fixture_'+purpose and type(b['roleOid']) is str and re.fullmatch('[1-9][0-9]{0,9}',b['roleOid']) and hexid(b['launch']))
    need({k:b[k] for k in s['identity']}==s['identity'])
    need(hexid(b['operation']) if purpose in ('migrate','seed') else b['operation']=='')
def public(s):
    return {k:s[k] for k in ('instance','generation','epoch','revision','phase','number','freeze','consumed_approvals')}
FIELDS=set('api_receipt worker_receipt processes_exited no_uncertainty fence_audit no_sessions no_prepared no_processing no_running_integration history_unchanged'.split())
class Core:
    def __init__(self,path,witness,wid,fault=None):
        self.path=Path(path);self.witness=witness;self.wid=wid;self.fault=fault
        self.wall=now();self.mono=time.monotonic_ns()//1_000_000
    def fault_at(self,point):
        if self.fault==point:os._exit(86)
    def match(self,s):
        need(s['version']==1 and s['witness']==self.wid and integer(s['generation']) and integer(s['epoch']) and type(s['revision']) is int and 0<=s['revision']<2**53)
        w=self.witness('status',{})
        need(w['witness']==self.wid and w['phase']=='COMMITTED' and w['pending'] is None and w['current']==anchor(s))
        t=now();need(t>=s['wall'] and abs((t-self.wall)-(time.monotonic_ns()//1_000_000-self.mono))<1000)
        return t
    def action(self,cmd,args,caller=None):
        with closing(connect(self.path)) as c:
            c.execute('BEGIN IMMEDIATE');s=read(c);t=self.match(s)
            if cmd=='status':exact(args,'');c.execute('ROLLBACK');return public(s)
            before=anchor(s);result=self.change(s,cmd,args,caller,t)
            s['revision']+=1;s['wall']=t;after=anchor(s)
            need(len(canonical(s))<=4_000_000 and s['revision']<2**53)
            self.fault_at('before_intent')
            w=self.witness('prepare',{'old':before,'new':after})
            need(w['phase']=='INTENT' and w['current']==before and w['pending']==after)
            self.fault_at('after_intent')
            write(c,s);c.execute('COMMIT');self.fault_at('after_sqlite')
            w=self.witness('commit',{'new':after});need(w['phase']=='COMMITTED' and w['current']==after and w['pending'] is None)
            self.fault_at('after_witness')
            # A readback independently checks the anchor after the commits.
            c.execute('BEGIN IMMEDIATE');persisted=read(c);need(persisted==s);self.match(persisted);c.execute('ROLLBACK')
            return result if cmd=='decision' else public(s)
    def change(self,s,cmd,args,caller,t):
        phase=s['phase']
        if cmd=='register':
            exact(args,'binding tokenHash sqlObserved');b=args['binding'];binding_ok(b,s)
            maintenance=b['purpose'] in ('migrate','seed')
            need(phase==('MAINTENANCE' if maintenance else 'ACTIVE') and args['sqlObserved'] is True and hexid(args['tokenHash'],64) and b['launch'] not in s['entries'] and len(s['entries'])<64)
            # Never register another launch for an already consumed maintenance operation.
            need(not maintenance or b['operation'] not in s['operations'])
            s['entries'][b['launch']]={'binding':b,'tokenHash':args['tokenHash']}
        elif cmd=='activate':
            exact(args,'maintenanceFenced predecessorFenced approvalConsumed')
            need(phase=='MAINTENANCE' and all(v is True for v in args.values()) and {v for v in s['operations'].values()}=={'migrate','seed'})
            s['phase']='ACTIVE'
        elif cmd=='drain':
            exact(args,'');need(phase=='ACTIVE');s['phase']='DRAINING'
        elif cmd=='quarantine':
            exact(args,'');need(phase in ('MAINTENANCE','ACTIVE','DRAINING'));s['phase']='QUARANTINE'
        elif cmd=='freeze':
            exact(args,'facts');f=args['facts']
            need(phase=='DRAINING' and type(f) is dict and set(f)==FIELDS and all(v is True for v in f.values()))
            s['phase']='FROZEN';s['freeze']={'facts_digest':digest(f),'generation':s['generation'],'revision':s['revision']+1}
        elif cmd=='approve_next_closed':
            exact(args,'approval target dumpDigest');identity_ok(args['target'])
            need(phase=='FROZEN' and s['approval'] is None and hexid(args['approval']) and args['approval'] not in s['consumed_approvals'] and hexid(args['dumpDigest'],64) and args['target']['marker']!=s['identity']['marker'] and (args['target']['cluster'],args['target']['databaseOid'])!=(s['identity']['cluster'],s['identity']['databaseOid']))
            s['approval']=args
        elif cmd=='advance_closed':
            exact(args,'approval');need(phase=='FROZEN' and s['approval'] is not None and args['approval']==s['approval']['approval'] and args['approval'] not in s['consumed_approvals'])
            s['consumed_approvals'].append(args['approval']);s['identity']=s['approval']['target'];s['approval']=None
            s['generation']+=1;s['epoch']+=1;s['phase']='RESTORE_CLOSED';s['entries']={};s['nonces']={}
        elif cmd=='decision':
            need(type(args) is dict and 'nonce' in args and 'phase' in args);b={k:v for k,v in args.items() if k not in ('nonce','phase')};binding_ok(b,s)
            nonce=args['nonce'];purpose=b['purpose'];maintenance=purpose in ('migrate','seed')
            need(type(nonce) is str and re.fullmatch('[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}',nonce) and nonce not in s['nonces'] and len(s['nonces'])<10000)
            item=s['entries'].get(b['launch']);need(item is not None and item['binding']==b and type(caller) is str and same(token_hash(caller),item['tokenHash']))
            need(args['phase'] in ('check','consume') and (maintenance or args['phase']=='check'))
            need(phase=='MAINTENANCE' if maintenance else phase in ('ACTIVE','DRAINING'))
            if maintenance:
                need(b['operation'] not in s['operations'])
                if args['phase']=='consume':s['operations'][b['operation']]=purpose
            s['number']+=1;need(integer(s['number']));s['nonces'][nonce]=s['number']
            return {**args,'issued':t,'expires':t+3000,'number':s['number'],'state':phase,'anchored':True,'pending':False,'predecessorFenced':True,'approvalConsumed':True,'sqlGranted':True,'quarantine':False,'operationConsumed':args['phase']=='consume'}
        else:need(False)
