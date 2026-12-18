import unittest,uuid,re
from pathlib import Path
import qualify as x
S=(Path(__file__).parent/'fence.sql').read_text()
class Tests(unittest.TestCase):
    def test_call(self):
        a,b=uuid.uuid4(),uuid.uuid4();self.assertEqual(x.call(a,1,'fixture_api',b,'close'),f"SELECT fence_guard.step('{a}'::uuid,1,'fixture_api','{b}'::uuid,'close');")
    def test_quote_refused(self):
        with self.assertRaises(ValueError):x.literal("x'; SELECT 1;--")
    def test_newline_refused(self):
        with self.assertRaises(ValueError):x.literal('x\n')
    def test_empty_refused(self):
        with self.assertRaises(ValueError):x.literal('')
    def test_generation_type(self):
        with self.assertRaises(ValueError):x.call(uuid.uuid4(),True,'fixture_api',uuid.uuid4(),'close')
    def test_generation_range(self):
        with self.assertRaises(ValueError):x.call(uuid.uuid4(),2**31,'fixture_api',uuid.uuid4(),'close')
    def test_bad_uuid(self):
        with self.assertRaises(ValueError):x.call('bad',1,'fixture_api',uuid.uuid4(),'close')
    def test_static_role_branches(self):
        self.assertEqual(re.findall(r'ALTER ROLE (\w+) NOLOGIN;',S),list(x.ROLES));self.assertNotRegex(S,r'\bALTER ROLE \w+ LOGIN\b')
    def test_security_definer_boundary(self):
        self.assertIn('SECURITY DEFINER',S);self.assertIn('SET search_path = pg_catalog, pg_temp',S);self.assertIn('FROM PUBLIC;',S);self.assertIn('TO fixture_control;',S)
    def test_no_dynamic_sql(self):
        self.assertNotRegex(S,r'\bEXECUTE\s+(?:format|\(|\w+\s*\|\|)');self.assertIn('p_subject NOT IN',S)
    def test_commit_boundary(self):
        self.assertIn('a.closing_xid=pg_catalog.pg_current_xact_id()',S);self.assertLess(S.index('fence closure not committed'),S.index('pg_catalog.pg_terminate_backend('))
    def test_foreign_and_topology_checks(self):
        for s in ('a.cluster_id IS DISTINCT FROM','a.database_oid IS DISTINCT FROM','current_oid IS DISTINCT FROM','pg_prepared_xacts','datid IS DISTINCT FROM a.database_oid','fence authority expired'):
            self.assertIn(s,S)
    def test_stats_grant_scoped(self):
        self.assertIn('GRANT pg_read_all_stats TO fixture_fence_owner WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;',S)
        self.assertNotRegex(S,r'GRANT pg_read_all_stats TO fixture_control')
    def test_stats_required_before_signal(self):
        self.assertLess(S.index('fence stats visibility missing'),S.index('pg_catalog.pg_terminate_backend('))
    def test_unknown_backend_refused_before_signal(self):
        self.assertIn("backend_type IS DISTINCT FROM 'client backend'",S)
        self.assertLess(S.index('fence backend type unavailable or unexpected'),S.index('pg_catalog.pg_terminate_backend('))
    def test_reason_filtered(self):
        self.assertEqual(x.fence_error_facts(b'ERROR:  55000: fence sessions remain\nDETAIL: secret\n'),{'sqlstates':['55000'],'fence_reason':'fence sessions remain'})
    def test_unknown_reason_not_exported(self):
        self.assertEqual(x.fence_error_facts(b'ERROR:  55000: secret arbitrary text\n'),{'sqlstates':['55000'],'fence_reason':'unclassified'})
    def test_context_not_causal(self):
        self.assertEqual(x.fence_error_facts(b'ERROR:  55000: unknown\nCONTEXT: fence sessions remain\n')['fence_reason'],'unclassified')
if __name__=='__main__':unittest.main()
