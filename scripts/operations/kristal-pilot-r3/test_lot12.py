import json,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
import pilot as p
import integrate as i

class CurrentTests(unittest.TestCase):
    def test_provenance(self):
        x=p.current_provenance()
        self.assertEqual((x['lot11_pass'],x['current_pins'],x['modified'],x['added']),(25,553,5,8))
        self.assertEqual((x['lot12_pins'],x['lot14_modified'],x['lot14_added']),(550,6,3))
    def test_catalogue(self):
        self.assertEqual(set(p.CAT['tables'])-set(p.HISTORICAL_CATALOG['tables']),{'public.tandem_education_sessions'})
        self.assertEqual(len(p.CAT['tables']),79)
        self.assertEqual(p.b.CAT,p.CAT)
    def test_toc_exact_members(self):
        names=[*p.CAT['tables'],p.HISTORY]
        toc=lambda ns:'\n'.join(f'{j+1}; 0 123 TABLE DATA {x.replace("."," ")} fixture_migrate' for j,x in enumerate(ns))
        self.assertEqual(p.validate_toc(toc(names)),80)
        for bad in [names[:-1],names[:-1]+[names[0]],names+['public.other']]:
            with self.assertRaises(Exception):p.validate_toc(toc(bad))
    def test_education_seed_is_scoped(self):
        class Fake:
            def val(self,role,sql):
                assert role=='fixture_seed'
                if 'user_accounts' in sql:return json.dumps(['00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000002'])
                return '1'
            def role_sql(self,role,sql):
                assert role=='fixture_seed' and 'INSERT INTO public.tandem_education_sessions' in sql and "'cancelled'" in sql
        facts=p.education_fixture(Fake());self.assertEqual(facts['rows'],1);self.assertFalse(facts['worlds_peer_contacted'])
    def test_parallel_drift_refuses(self):
        with patch.object(p.g.owner_check,'inspect',return_value=({'status':'DIVERGENT_NO_ADOPTION','differences':[{}],'extra_paths':[],'inventory_failures':[]},{})):
            with self.assertRaises(Exception):p.current_owners(Path('unused'))
    def test_incomplete_native_report_refused(self):
        with self.assertRaises(Exception):i.accept_native({'format':'orgo-owner-local-pilot/2','status':p.NEEDS,'checks':{}})
    def test_install_new_directory_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();target=root/'owners';(target/Path(i.DEST).parent).mkdir(parents=True)
            source=root/'pack';source.mkdir();(source/'README.md').write_bytes(b'fixture package')
            (source/'pack_pins.json').write_text(json.dumps({'README.md':p.digest(b'fixture package')}))
            sentinel=target/'keep';sentinel.write_text('unchanged')
            with patch.object(p,'HERE',source),patch.object(p,'current_owners',return_value=550),patch.object(i,'accept_native',return_value=None):
                result=i.install(target,{})
            self.assertEqual(result['existing_owner_files_modified'],0)
            self.assertEqual((target/i.DEST/'README.md').read_bytes(),b'fixture package')
            self.assertEqual(sentinel.read_text(),'unchanged')

    def test_only_exact_backup_names_ignored(self):
        report={'status':'DIVERGENT_NO_ADOPTION','differences':[],'extra_paths':list(p.BACKUP_EXCLUSIONS),'inventory_failures':[]}
        with patch.object(p.g.owner_check,'inspect',return_value=(report,{})):
            observed=p.current_owners(Path('unused'))
            self.assertEqual(observed['strict_pins'],551)
            self.assertEqual(set(observed['excluded_backup_paths']),p.BACKUP_EXCLUSIONS)
            report['extra_paths'].append('Orgo/Orgo/apps/api/src/unknown.ts')
            with self.assertRaises(Exception):p.current_owners(Path('unused'))

    def test_schema_drift_remains_blocking(self):
        report={'status':'DIVERGENT_NO_ADOPTION','differences':[{'path':'Orgo/Orgo/apps/api/prisma/schema.prisma','actual_sha256':'a'*64}],'extra_paths':[],'inventory_failures':[]}
        with patch.object(p.g.owner_check,'inspect',return_value=(report,{})):
            with self.assertRaises(Exception):p.current_owners(Path('unused'))

    def test_missing_editable_file_remains_blocking(self):
        report={'status':'DIVERGENT_NO_ADOPTION','differences':[{'path':next(iter(p.EDITABLE)),'error_kind':'FileNotFoundError'}],'extra_paths':[],'inventory_failures':[]}
        with patch.object(p.g.owner_check,'inspect',return_value=(report,{})):
            with self.assertRaises(Exception):p.current_owners(Path('unused'))

    def test_snapshot_keeps_exact_bytes_when_live_changes(self):
        old_pins=dict(p.PINS);old_snapshot=dict(p.SNAPSHOT)
        try:
            with tempfile.TemporaryDirectory() as d:
                root=Path(d).resolve()
                for rel in p.EDITABLE:
                    f=root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'// fixture revision 1')
                def inspect(root,pins):
                    return {'live_editable_hashes':{r:p.digest((root/r).read_bytes()) for r in sorted(p.EDITABLE)},'excluded_backup_paths':[],'strict_pins':551}
                with patch.object(p,'inspect_current',side_effect=inspect):
                    before=p.capture_snapshot(root);sid=before['source_snapshot_sha256']
                    changed=next(iter(p.EDITABLE));(root/changed).write_bytes(b'// fixture revision 2')
                    after=p.current_owners(root)
                    self.assertEqual(p.SNAPSHOT[changed],b'// fixture revision 1')
                    self.assertEqual(after['source_snapshot_sha256'],sid)
                    self.assertFalse(after['live_editable_matches_snapshot'])
        finally:
            p.PINS.clear();p.PINS.update(old_pins)
            p.SNAPSHOT.clear();p.SNAPSHOT.update(old_snapshot)

    def test_existing_adoption_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();dest=root/i.DEST;dest.mkdir(parents=True)
            (dest/'sentinel').write_text('preserve')
            with self.assertRaises(Exception):i.destination(root)
            self.assertEqual((dest/'sentinel').read_text(),'preserve')

if __name__=='__main__':unittest.main()
