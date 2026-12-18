import copy,io,unittest,tempfile,json,contextlib
from pathlib import Path
from result_collector import *
class CollectorTests(unittest.TestCase):
    def sample(self):
        return {'format':FORMAT,'tests_run':2,'successful':True,'records':[{'id':n,'status':'PASS','elapsed_ms':1.0} for n in ('a','b')]}
    def test_valid(self):self.assertEqual(validate(self.sample(),['a','b'],0),{'a':1.0,'b':1.0})
    def test_missing(self):
        r=self.sample();r['records'].pop()
        with self.assertRaises(ValueError):validate(r,['a','b'],0)
    def test_duplicate(self):
        r=self.sample();r['records'][1]['id']='a'
        with self.assertRaises(ValueError):validate(r,['a','b'],0)
    def test_unknown(self):
        r=self.sample();r['records'][1]['id']='z'
        with self.assertRaises(ValueError):validate(r,['a','b'],0)
    def test_skip_or_error(self):
        for status in ('SKIP','FAIL','ERROR','EXPECTED_FAILURE','UNEXPECTED_SUCCESS','SUBTEST_FAIL'):
            r=self.sample();r['records'][1]['status']=status
            with self.assertRaises(ValueError):validate(r,['a','b'],0)
    def test_exit_code(self):
        with self.assertRaises(ValueError):validate(self.sample(),['a','b'],1)
    def test_noisy_output_and_ansi(self):
        class Case(unittest.TestCase):
            def test_a(self):print('\x1b[32mfirst console line\x1b[0m')
            def test_b(self):print('Warning: unrelated stderr')
        c=unittest.defaultTestLoader.loadTestsFromTestCase(Case)
        names=[t.id() for t in c];buf=io.StringIO()
        with contextlib.redirect_stdout(buf):r=run_suite(c)
        self.assertIn('\x1b[32m',buf.getvalue());self.assertEqual(set(validate(r,names,0)),set(names))
    def test_failure_facts(self):
        class Case(unittest.TestCase):
            def test_a(self):raise RuntimeError('sensitive detail not exported')
        c=unittest.defaultTestLoader.loadTestsFromTestCase(Case);names=[t.id() for t in c];r=run_suite(c)
        self.assertFalse(r['successful']);facts=safe_facts(r,names)
        self.assertEqual(facts[0]['exception'],'RuntimeError');self.assertNotIn('sensitive detail',json.dumps(r))
        with self.assertRaises(ValueError):validate(r,names,0)
    def test_exclusive_report(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'r.json';write_report(p,self.sample())
            self.assertEqual(json.loads(p.read_text()),self.sample())
            with self.assertRaises(FileExistsError):write_report(p,{})
    def test_wrong_total_or_false_success(self):
        for patch in ({'tests_run':1},{'successful':False},{'format':'unknown'}):
            r={**self.sample(),**patch}
            with self.assertRaises(ValueError):validate(r,['a','b'],0)
