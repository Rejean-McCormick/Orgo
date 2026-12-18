import tempfile,unittest,shutil,os,sys,time,uuid,subprocess
from unittest.mock import patch
from pathlib import Path
from harness import *
from urllib.error import HTTPError,URLError
from contextlib import closing
from durable import connect,read
CORE=Path(os.environ['OPS10E_CORE']).resolve()
class Qualification(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.n=make_owner();self.addCleanup(self.n.close)
        self.s=Services(self.n,Path(self.tmp.name)/'s',uid(),secret(),fake_identity()).start()
    def deny(self,fn):
        with self.assertRaises((HTTPError,URLError,Denied,TimeoutError,ConnectionError)):fn()
    def reg(self,p,**kw):
        b=self.s.binding(p,**kw);t=secret();self.s.register(b,t);return b,t
    def consume(self,p):
        b,t=self.reg(p);self.assertEqual(decoded(self.s.response(b,t,'consume'))['state'],'MAINTENANCE');return b,t
    def activate(self):
        self.consume('migrate');self.consume('seed')
        self.assertEqual(self.s.command('activate',dict(maintenanceFenced=True,predecessorFenced=True,approvalConsumed=True))['phase'],'ACTIVE')
        return self.reg('api')
    def gate(self,b,t,mode,live=False):
        path=Path(self.tmp.name)/(uid()+'.json');private(path,self.s.config(b,t))
        p,l=self.n.spawn([q.node(),'--experimental-strip-types','--experimental-require-module',str(HERE/'probe_gate.cjs'),str(CORE),str(path),mode],q.clean_env())
        if live:
            q.wait_for(lambda:'OPS10E_ACTIVE' in l.read_text() or p.poll() is not None,12);self.assertIsNone(p.poll());self.assertIn('OPS10E_ACTIVE',l.read_text());return p,l
        p.wait(20);self.n.stop(p);l.finish();self.assertEqual(p.returncode,0);self.assertIn('OPS10E_GATE_OK',l.read_text())
    def finish(self,p,l,event):
        p.wait(20);self.n.stop(p);l.finish();self.assertEqual(p.returncode,0);self.assertIn(event,l.read_text())
    def test_maintenance_consumption_restart_and_exact_nonce(self):
        b,t=self.reg('migrate');nonce=str(uuid.uuid4())
        self.assertFalse(decoded(self.s.response(b,t,nonce=nonce))['operationConsumed']);self.deny(lambda:self.s.response(b,t,nonce=nonce))
        self.gate(b,t,'maintenance');n=self.s.command('status')['number']
        self.s.stop_authority();self.s.start_authority()
        self.assertEqual(self.s.command('status')['number'],n)
        self.deny(lambda:self.s.register(self.s.binding('migrate',operation=b['operation']),secret()))
        self.deny(lambda:post(self.s.url(self.s.ainfo,'decision'),t,{**b,'nonce':str(uuid.uuid4()),'phase':'consume'},extra={'X-Fixture-Bridge':self.s.bridge}))
    def test_activation_and_binding_refusals(self):
        self.deny(lambda:self.s.command('activate',dict(maintenanceFenced=True,predecessorFenced=True,approvalConsumed=True)))
        b=self.s.binding('api');self.deny(lambda:self.s.register(b,secret()))
        b=self.s.binding('migrate');self.deny(lambda:self.s.register(b,secret(),False))
        b,t=self.activate();self.gate(b,t,'active')
        for changes in [{'generation':2},{'epoch':2},{'roleOid':'20001'},{'policy':'0'*64},{'cluster':'1234567890123456780'}]:
            self.deny(lambda:self.s.response({**b,**changes},t))
        self.deny(lambda:self.s.response(b,secret()))
        self.deny(lambda:self.s.response(b,t,'consume'))
        self.deny(lambda:post(self.s.url(self.s.ainfo,'decision'),t,{**b,'phase':'check','nonce':str(uuid.uuid4())}))
    def test_draining_and_exact_freeze(self):
        b,t=self.activate();p,l=self.gate(b,t,'drain-live',True)
        self.assertEqual(self.s.command('drain')['phase'],'DRAINING');self.finish(p,l,'OPS10E_DRAINING')
        self.gate(b,t,'denied');self.deny(lambda:self.s.register(self.s.binding('worker'),secret()))
        self.deny(lambda:self.s.command('activate',dict(maintenanceFenced=True,predecessorFenced=True,approvalConsumed=True)))
        facts={k:True for k in FIELDS};self.deny(lambda:self.s.command('freeze',{'facts':{**facts,'no_processing':False}}))
        self.deny(lambda:self.s.command('freeze',{'facts':{k:v for k,v in facts.items() if k!='no_sessions'}}))
        f=self.s.command('freeze',{'facts':facts});self.assertEqual(f['freeze']['facts_digest'],digest(facts));self.assertEqual(f['phase'],'FROZEN')
        self.gate(b,t,'denied')
    def test_closed_successor_and_one_use_approval(self):
        b,t=self.activate();self.s.command('drain');self.s.command('freeze',{'facts':{k:True for k in FIELDS}})
        a=uid();target={**fake_identity(),'cluster':'1234567890123456780'}
        self.deny(lambda:self.s.command('approve_next_closed',{'approval':a,'target':self.s.identity,'dumpDigest':secret()}))
        self.s.command('approve_next_closed',{'approval':a,'target':target,'dumpDigest':secret()})
        self.deny(lambda:self.s.command('advance_closed',{'approval':uid()}))
        st=self.s.command('advance_closed',{'approval':a});self.assertEqual((st['generation'],st['epoch'],st['phase']),(2,2,'RESTORE_CLOSED'));self.assertEqual(st['consumed_approvals'],[a])
        self.deny(lambda:self.s.command('advance_closed',{'approval':a}))
        self.deny(lambda:self.s.command('activate',dict(maintenanceFenced=True,predecessorFenced=True,approvalConsumed=True)));self.gate(b,t,'denied')
    def test_witness_loss_and_latched_runtime(self):
        b,t=self.activate();p,l=self.gate(b,t,'loss-live',True)
        self.s.stop_witness();self.finish(p,l,'OPS10E_LATCHED')
        self.deny(lambda:self.s.command('status'));self.gate(b,t,'denied')
        self.deny(lambda:self.s.command('freeze',{'facts':{k:True for k in FIELDS}}))
    def test_authority_rollback_detected(self):
        old=Path(self.tmp.name)/'old.sqlite';shutil.copyfile(self.s.a,old)
        b,t=self.activate();self.s.stop_authority();shutil.copyfile(old,self.s.a);self.s.start_authority()
        self.deny(lambda:self.s.command('status'));self.deny(lambda:self.s.command('register',{}))
    def test_witness_rollback_detected(self):
        old=Path(self.tmp.name)/'old.sqlite';shutil.copyfile(self.s.w,old)
        self.activate();self.s.stop_authority();self.s.stop_witness();shutil.copyfile(old,self.s.w)
        self.s.start_witness();self.s.start_authority();self.deny(lambda:self.s.command('status'))
    def test_joint_rollback_limitation(self):
        a=Path(self.tmp.name)/'a.old';w=Path(self.tmp.name)/'w.old';shutil.copyfile(self.s.a,a);shutil.copyfile(self.s.w,w)
        self.activate();self.s.stop_authority();self.s.stop_witness();shutil.copyfile(a,self.s.a);shutil.copyfile(w,self.s.w)
        self.s.start_witness();self.s.start_authority()
        # Expected limitation: a coordinated rollback of both trust domains is not detected.
        self.assertEqual(self.s.command('status')['phase'],'MAINTENANCE')
    def test_authority_tamper(self):
        self.activate();self.s.stop_authority()
        with closing(connect(self.s.a)) as c:
            s=read(c);s['phase']='FROZEN';c.execute('UPDATE state SET body=? WHERE id=1',(canonical(s),))
        self.s.start_authority();self.deny(lambda:self.s.command('status'))
    def test_witness_integrity_and_wrong_response_key(self):
        self.activate()
        # Authenticated response rejects a wrong key independently of HTTP success.
        self.deny(lambda:witness_call(self.s.url(self.s.winfo,'witness'),self.s.wtoken,secret(),'status',{}))
        self.s.stop_authority();self.s.stop_witness()
        with closing(connect(self.s.w)) as c:
            envelope=read(c);envelope['state']['current']['digest']='0'*64
            c.execute('UPDATE state SET body=? WHERE id=1',(canonical(envelope),))
        # Start the witness socket without treating an invalid state as ready.
        with self.assertRaises(HTTPError):self.s.start_witness()
        self.s.start_authority();self.deny(lambda:self.s.command('status'))
    def test_missing_authority_does_not_recreate(self):
        self.s.stop_authority();self.s.a.unlink();self.s.start_authority();self.deny(lambda:self.s.command('status'));self.assertFalse(self.s.a.exists())
    def crash(self,point,expected_pending,expected_local,success):
        b,t=self.reg('migrate');old=self.s.command('status')['revision']
        self.s.stop_authority();self.s.start_authority(point)
        req={**b,'nonce':str(uuid.uuid4()),'phase':'consume'}
        self.deny(lambda:post(self.s.url(self.s.ainfo,'decision'),t,req,extra={'X-Fixture-Bridge':self.s.bridge},timeout=4))
        self.s.ap.wait(10);self.assertEqual(self.s.ap.returncode,86)
        self.s.stop_authority();self.s.start_authority()
        w=self.s.witness('status',{});self.assertEqual(w['phase']=='INTENT',expected_pending)
        with closing(connect(self.s.a)) as c:self.assertEqual(read(c)['revision'],old+expected_local)
        if success:
            self.assertEqual(self.s.command('status')['revision'],old+expected_local)
            if expected_local:self.deny(lambda:post(self.s.url(self.s.ainfo,'decision'),t,req,extra={'X-Fixture-Bridge':self.s.bridge}))
            else:self.assertTrue(post(self.s.url(self.s.ainfo,'decision'),t,req,extra={'X-Fixture-Bridge':self.s.bridge})['operationConsumed'])
        else:self.deny(lambda:self.s.command('status'))
    def test_crash_before_intent(self):self.crash('before_intent',False,0,True)
    def test_crash_after_intent(self):self.crash('after_intent',True,0,False)
    def test_crash_after_sqlite(self):self.crash('after_sqlite',True,1,False)
    def test_crash_after_witness(self):self.crash('after_witness',False,1,True)
    def test_native_adapter_drain_and_capture(self):
        class FakePG:
            marker=uid();port=5432;passwords={f'fixture_{p}':secret() for p in ('api','worker','seed','migrate')}
            def sql(self,db,query):
                self.assert_db=db
                if 'system_identifier' in query:return '1234567890123456789'
                if 'SELECT oid FROM pg_database' in query:return '10000'
                if 'SELECT oid FROM pg_roles' in query:return '10001'
                if 'has_database_privilege' in query:return '1'
                if 'count(*)' in query:return '0'
                raise AssertionError('unexpected SQL')
        p=Path(self.tmp.name)/'adapter';p.mkdir();x=DurableBatch(FakePG(),p,p,[],{})
        self.addCleanup(x.close);x.start_authority()
        for purpose in ('migrate','seed'):
            env=x.make(purpose);cfg=load_json(Path(env['ORGO_PROTECTED_CONFIG']).read_bytes())
            self.assertTrue(decoded(x.durable.response(cfg['binding'],cfg['token'],'consume'))['operationConsumed'])
        x.phase='active';x.write_registry()
        env=x.make('api');cfg=load_json(Path(env['ORGO_PROTECTED_CONFIG']).read_bytes())
        self.assertEqual(decoded(x.durable.response(cfg['binding'],cfg['token']))['state'],'ACTIVE')
        x.mode('draining');self.assertEqual(decoded(x.durable.response(cfg['binding'],cfg['token']))['state'],'DRAINING')
        env=x.make('api',mode='draining');rejected=load_json(Path(env['ORGO_PROTECTED_CONFIG']).read_bytes())
        self.deny(lambda:x.durable.response(rejected['binding'],rejected['token']))
        self.assertTrue(x.capture({k:True for k in FIELDS}))
        self.assertEqual(x.durable.command('status')['phase'],'FROZEN')
    def startup_adapter(self):
        class FakePG:
            marker=uid();port=5432;passwords={f'fixture_{p}':secret() for p in ('api','worker','seed','migrate')}
            def sql(self,db,query):
                if 'system_identifier' in query:return '1234567890123456789'
                if 'SELECT oid FROM pg_database' in query:return '10000'
                if 'SELECT oid FROM pg_roles' in query:return '10001'
                if 'has_database_privilege' in query:return '1'
                if 'count(*)' in query:return '0'
                raise AssertionError('unexpected SQL')
        p=Path(self.tmp.name)/('startup-'+uid());p.mkdir()
        x=DurableBatch(FakePG(),p,p,[],{});self.addCleanup(x.close);x.start_authority()
        return x
    def activate_adapter(self,x):
        for purpose in ('migrate','seed'):
            env=x.make(purpose);cfg=load_json(Path(env['ORGO_PROTECTED_CONFIG']).read_bytes())
            self.assertTrue(decoded(x.durable.response(cfg['binding'],cfg['token'],'consume'))['operationConsumed'])
        x.phase='active';x.write_registry()
    def test_inherited_api_start_mode_valid(self):
        x=self.startup_adapter();self.activate_adapter(x)
        before=x.durable.command('status')
        x.mode('valid')
        self.assertEqual(x.durable.command('status'),before)
        class FakeChild:
            def poll(self):return None
        log=x.work/'fake-api.log';log.write_text('{"event":"orgo.api.ready","port":12345}\n',encoding='utf8')
        calls=[]
        def fake_spawn(args,env):
            # The actual inherited start_api() has called mode('valid') and
            # env('api'); real registration and a real signed decision follow.
            cfg=load_json(Path(env['ORGO_PROTECTED_CONFIG']).read_bytes())
            self.assertEqual(cfg['binding']['purpose'],'api')
            self.assertEqual(decoded(x.durable.response(cfg['binding'],cfg['token']))['state'],'ACTIVE')
            calls.append('registered_and_signed')
            return FakeChild(),log
        with patch.object(x,'spawn',side_effect=fake_spawn),patch.object(q,'http',return_value=(200,{})):
            result=x.start_api()
        self.assertEqual(calls,['registered_and_signed'])
        self.assertEqual(result,{'live':200,'ready':200,'loopback_ephemeral':True})
    def test_valid_mode_cannot_reopen_or_bypass_witness(self):
        x=self.startup_adapter()
        self.deny(lambda:x.mode('valid'))
        self.activate_adapter(x)
        prior=x.durable.command('status');x.mode('valid');self.assertEqual(prior,x.durable.command('status'))
        x.mode('draining');prior=x.durable.command('status')
        self.deny(lambda:x.mode('valid'));self.assertEqual(prior,x.durable.command('status'))
        self.assertTrue(x.capture({k:True for k in FIELDS}));prior=x.durable.command('status')
        self.deny(lambda:x.mode('valid'));self.assertEqual(prior,x.durable.command('status'))
        x.durable.stop_witness()
        self.deny(lambda:x.mode('valid'))
        y=self.startup_adapter();self.activate_adapter(y);y.durable.stop_witness()
        self.deny(lambda:y.mode('valid'))
    def test_quarantine_is_terminal(self):
        b,t=self.activate();self.assertEqual(self.s.command('quarantine')['phase'],'QUARANTINE')
        self.gate(b,t,'denied');self.deny(lambda:self.s.command('drain'));self.deny(lambda:self.s.command('freeze',{'facts':{k:True for k in FIELDS}}))
if __name__=='__main__':unittest.main(verbosity=2)
