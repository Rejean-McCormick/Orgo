import importlib.util,sys,tempfile,unittest,subprocess,json,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('candidate_10c2',HERE/'qualify.py');m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def test_ident(self):self.assertEqual(m.ident('public.organizations'),'"public"."organizations"')
    def test_ident_injection(self):
        for v in ('public.a;DROP TABLE x','a"b','a.b.c','../a','',None):
            with self.assertRaises(ValueError):m.ident(v)
    def test_catalog(self):
        self.assertEqual({k:len(v) for k,v in m.CAT.items()},{'tables':78,'types':40,'sequences':3,'functions':5});self.assertNotIn(m.HISTORY,m.CAT['tables']);self.assertTrue(all(len(v)==len(set(v)) for v in m.CAT.values()))
    def test_catalog_parser(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'m.sql';f.write_text('CREATE TYPE "public"."kind" AS ENUM (\'a\');\nCREATE TABLE "insights"."a" (\n "id" BIGSERIAL NOT NULL\n);\nCREATE FUNCTION public.f() RETURNS trigger LANGUAGE plpgsql AS $$\nBEGIN END; $$;')
            self.assertEqual(m.catalog_from_sql([f]),{'tables':['insights.a'],'types':['public.kind'],'sequences':['insights.a_id_seq'],'functions':['public.f']})
    def test_default_acl(self):
        s=m.defaults('fixture_migrate');self.assertIn('REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC',s);self.assertIn('REVOKE USAGE ON TYPES FROM PUBLIC',s);self.assertNotIn('IN SCHEMA',s)
    def test_acl_history(self):
        s=m.grants(m.WRITERS,'fixture_backup');self.assertNotIn('ALL TABLES',s);self.assertNotIn('ALL SEQUENCES',s);dml=[x for x in s.splitlines() if x.startswith('GRANT SELECT,INSERT')];self.assertEqual(len(dml),1);self.assertNotIn(m.HISTORY,dml[0]);self.assertIn(m.HISTORY,[x for x in s.splitlines() if x.startswith('GRANT SELECT ON TABLE')][0])
    def test_acl_target(self):
        s=m.grants(('fixture_target_api','fixture_target_worker'));self.assertNotIn('fixture_api',s);self.assertNotIn('fixture_backup',s);self.assertIn('fixture_target_api',s);self.assertNotIn('GRANT ALL',s)
    def test_acl_unknown_role(self):
        with self.assertRaises(ValueError):m.grants(('postgres',))
    def test_role_lifecycle(self):
        p=m.ProvisionPG.__new__(m.ProvisionPG);p.provisioned=True;p.opened=set();p.closed=set();p.sql=lambda *a:'';p.open('fixture_api');self.assertIn('fixture_api',p.opened)
        with self.assertRaises(ValueError):p.open('fixture_api')
        with self.assertRaises(ValueError):p.open('postgres')
    def test_url(self):
        p=m.ProvisionPG.__new__(m.ProvisionPG);p.passwords={'fixture_api':'a'*64};p.port=52345;self.assertIn('127.0.0.1:52345/fixture_source',p.url_role('fixture_api'))
        with self.assertRaises(ValueError):p.url_role('fixture_api','real_database')
    def test_driver_refuses_arbitrary(self):
        x=subprocess.run([m.q.node(),str(HERE/'driver.cjs'),'-e','process.exit(0)'],env=m.q.clean_env(),capture_output=True,timeout=20);self.assertEqual(x.returncode,92)
    def test_driver_real_child(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d);p=a/'prisma/build/index.js';p.parent.mkdir(parents=True);p.write_text('console.log("fixture child");');schema=a/'schema.prisma';schema.write_text('')
            x=subprocess.run([m.q.node(),str(HERE/'driver.cjs'),str(p),'migrate','deploy','--schema',str(schema)],env=m.q.clean_env(),capture_output=True,text=True,timeout=20);self.assertEqual(x.returncode,0);self.assertIn('fixture child',x.stdout);self.assertIn('OPS10C2_DRIVER_EXIT 0',x.stdout)
class AuthTests(unittest.TestCase):
    def result(self,code=0,out=b't',err=b''):
        return subprocess.CompletedProcess([],code,out,err)
    def test_run_args(self):
        original=('run','-d','--env','POSTGRES_HOST_AUTH_METHOD=scram-sha-256','sha256:image','-c','timezone=UTC')
        hardened=m.hardened_run_args(original);self.assertIn(m.AUTH_INIT,hardened);self.assertLess(hardened.index(m.AUTH_INIT),hardened.index('sha256:image'));self.assertIn('password_encryption=scram-sha-256',hardened);self.assertIn('lc_messages=C',hardened)
    def test_run_args_refuse_drift(self):
        for args in [('run','-d'),('run','-d','POSTGRES_HOST_AUTH_METHOD=scram-sha-256',m.AUTH_INIT)]:
            with self.assertRaises(ValueError):m.hardened_run_args(args)
    def test_hba_valid(self):
        self.assertEqual(m.validate_hba([['local','scram-sha-256',None],['host','scram-sha-256',None]])['host_scram_rules'],1)
    def test_hba_trust_refused(self):
        for t in ('local','host'):
            with self.assertRaises(ValueError):m.validate_hba([['local','scram-sha-256',None],['host','scram-sha-256',None],[t,'trust',None]])
    def test_hba_invalid_refused(self):
        for rows in ([],[['host','scram-sha-256',None]],[['local','scram-sha-256',None],['host','scram-sha-256','parse error']]):
            with self.assertRaises(ValueError):m.validate_hba(rows)
    def test_auth_success(self):self.assertEqual(m.auth_category(self.result()),'accepted')
    def test_auth_specific_refusal(self):self.assertEqual(m.auth_category(self.result(2,err=b'FATAL: password authentication failed for user "fixture_api"')),'password_rejected')
    def test_auth_missing(self):self.assertEqual(m.auth_category(self.result(2,err=b'fe_sendauth: no password supplied')),'password_missing')
    def test_auth_unrelated_refusal(self):self.assertEqual(m.auth_category(self.result(2,err=b'permission denied for database')),'other_failure')
    def fixture(self):
        p=m.ProvisionPG.__new__(m.ProvisionPG);p.passwords={r:'synthetic-'+r for r in m.AUTH_ROLES};return p
    def test_probe_rejects_success_on_wrong_secret(self):
        p=self.fixture();p.exec=lambda *a,**kw:self.result()
        with self.assertRaises(m.q.ProbeFailure) as e:p.auth_probe('fixture_api','secret','tcp','password_rejected','wrong')
        self.assertEqual(e.exception.facts['observed'],'accepted');self.assertNotIn('secret',str(e.exception.facts))
    def test_probe_rejects_unrelated_failure(self):
        p=self.fixture();p.exec=lambda *a,**kw:self.result(2,err=b'connection refused')
        with self.assertRaises(m.q.ProbeFailure):p.auth_probe('fixture_api','secret','tcp','password_rejected','wrong')
    def test_matrix_complete(self):
        p=self.fixture();calls=[];p.auth_probe=lambda *a:calls.append(a) or a[3]
        d=p.credential_separation();self.assertEqual(len(calls),48)
        for transport in ('tcp','socket'):
            self.assertEqual(d[transport],{'verified_session_identities':4,'cross_secret_refusals':12,'wrong_secret_refusals':4,'missing_secret_refusals':4})
            self.assertEqual(len([x for x in calls if x[2]==transport and x[4].startswith('cross_')]),12)
if __name__=='__main__':unittest.main()
