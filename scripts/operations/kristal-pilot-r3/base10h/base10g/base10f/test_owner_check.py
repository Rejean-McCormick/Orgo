import json,tempfile,unittest,zipfile
from pathlib import Path
from owner_check import inspect,digest,write_report
class OwnerCheckTests(unittest.TestCase):
    def setup_root(self,root):
        a='Orgo/Orgo/apps/api/src/worker.ts';b='Orgo/Orgo/apps/api/src/other.ts'
        for p in (a,b):
            path=root/p;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'old')
        return a,b,{a:digest(b'old'),b:digest(b'old')}
    def test_match(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a,b,pins=self.setup_root(root)
            report,contents=inspect(root,pins,{a},('apps/api/src',));self.assertEqual(report['status'],'BASELINE_MATCH');self.assertFalse(contents)
    def test_only_reported_sources_exported(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a,b,pins=self.setup_root(root)
            (root/a).write_bytes(b'changed a');(root/b).write_bytes(b'changed b')
            report,contents=inspect(root,pins,{a},('apps/api/src',));self.assertEqual(report['status'],'DIVERGENT_NO_ADOPTION');self.assertEqual(contents,{a:b'changed a'})
            self.assertEqual(len(report['differences']),2);self.assertEqual((root/a).read_bytes(),b'changed a')
            p=write_report(root,report,contents)
            with zipfile.ZipFile(p) as z:self.assertEqual(set(z.namelist()),{'owner_drift.json','current/'+a});self.assertEqual(z.read('current/'+a),b'changed a')
    def test_extra_path_detected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a,b,pins=self.setup_root(root);extra='Orgo/Orgo/apps/api/src/extra.ts';(root/extra).write_bytes(b'new')
            report,contents=inspect(root,pins,{a},('apps/api/src',));self.assertEqual(report['extra_paths'],[extra]);self.assertFalse(contents)
    def test_missing_no_content(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a,b,pins=self.setup_root(root);(root/a).unlink()
            report,contents=inspect(root,pins,{a},('apps/api/src',));self.assertEqual(report['status'],'DIVERGENT_NO_ADOPTION');self.assertFalse(contents)
    def test_link_no_content(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a,b,pins=self.setup_root(root);(root/a).unlink()
            try:(root/a).symlink_to(root/b)
            except OSError:self.skipTest('symlink creation not allowed on this host')
            report,contents=inspect(root,pins,{a},('apps/api/src',));self.assertEqual(report['status'],'DIVERGENT_NO_ADOPTION');self.assertFalse(contents)
