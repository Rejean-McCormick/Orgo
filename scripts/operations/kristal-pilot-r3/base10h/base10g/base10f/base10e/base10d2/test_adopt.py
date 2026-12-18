import tempfile, unittest, hashlib
from pathlib import Path
from unittest.mock import patch
import adopt as i
from regression import tap_summary
class Installer(unittest.TestCase):
    def test_plan(self):self.assertEqual(i.validate_plan()['changes'],14)
    def test_payload_original_count(self):self.assertEqual(len(i.backup_manifest()['originals']),13)
    def test_payload_new_count(self):self.assertEqual(len(i.backup_manifest()['new']),1)
    def test_relative_path(self):
        for name in ('../a','a/../b','C:/a','a\\b','/a'):
            with self.assertRaises(ValueError):i.parse_rel(name)
    def test_new_exclusive(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);data=b'new';h=i.digest(data)
            i.replace_one(p,'x',None,h,data)
            with self.assertRaises(ValueError):i.replace_one(p,'x',None,h,data)
            self.assertEqual((p/'x').read_bytes(),data)
    def test_replacement_and_rollback(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'x').write_bytes(b'old');a=i.digest(b'old');b=i.digest(b'new')
            i.replace_one(p,'x',a,b,b'new');i.replace_one(p,'x',b,a,b'old');self.assertEqual((p/'x').read_bytes(),b'old')
    def test_divergence_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'x').write_bytes(b'parallel')
            with self.assertRaises(ValueError):i.replace_one(p,'x',i.digest(b'old'),i.digest(b'new'),b'new')
            self.assertEqual((p/'x').read_bytes(),b'parallel')
    def test_bad_payload(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'x').write_bytes(b'old')
            with self.assertRaises(ValueError):i.replace_one(p,'x',i.digest(b'old'),i.digest(b'new'),b'bad')
            self.assertEqual((p/'x').read_bytes(),b'old')
    def test_remove_only_exact(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'x').write_bytes(b'new')
            with self.assertRaises(ValueError):i.replace_one(p,'x',i.digest(b'other'),None,None)
            i.replace_one(p,'x',i.digest(b'new'),None,None);self.assertFalse((p/'x').exists())
    def test_docs_first(self):
        self.assertEqual([i.CHANGES[x]['kind'] for x in i.ordered()],['document']*6+['source']*8)
    def test_tap_counts(self):
        line='ok 1 - sample\n# tests 1\n# pass 1\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n'
        self.assertEqual(tap_summary(line)['pass'],1)
        with self.assertRaises(ValueError):tap_summary(line.replace('# fail 0','# fail 1'))
    def test_tap_skip(self):
        line='ok 1 - native workers skip locked rows on independent connections # SKIP PGlite multiplexes connections; native PostgreSQL CI covers simultaneous locks\n# tests 1\n# pass 0\n# fail 0\n# cancelled 0\n# skipped 1\n# todo 0\n'
        self.assertEqual(tap_summary(line)['skipped'],1)
        with self.assertRaises(ValueError):tap_summary(line.replace('native workers skip locked rows on independent connections','unexpected'))
    def test_proof_scope(self):
        self.assertEqual(i.validate_plan()['native_10d_checks'],154)
    def test_payload_source_exact(self):
        self.assertEqual({k.removeprefix(i.PREFIX) for k,v in i.CHANGES.items() if v['kind']=='source'},set(i.d.OVERLAY))
    def test_append_only_documents(self):
        for k,v in i.CHANGES.items():
            if v['kind']=='document':self.assertTrue((i.HERE/'after'/k).read_bytes().startswith((i.HERE/'before'/k).read_bytes()))
    def test_pin_transition(self):
        self.assertEqual(len(i.BEFORE),539);self.assertEqual(len(i.AFTER),540)
        self.assertEqual(len(set(i.AFTER)-set(i.BEFORE)),1)
        self.assertEqual({k for k in i.AFTER if i.AFTER[k]!=i.BEFORE.get(k)},set(i.CHANGES))
if __name__=='__main__':unittest.main()

