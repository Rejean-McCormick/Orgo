import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import pilot as p
class PilotTests(unittest.TestCase):
    def test_fresh_each_time(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();a=p.fresh_run(root);b=p.fresh_run(root)
            self.assertNotEqual(a,b);self.assertTrue(a.is_dir() and b.is_dir())
    def test_missing_root_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(Exception):p.fresh_run(Path(d)/'missing')
    def test_symlink_root_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target=root/'target';target.mkdir();link=root/'link'
            try:link.symlink_to(target,target_is_directory=True)
            except OSError:self.skipTest('link creation unavailable')
            with self.assertRaises(Exception):p.fresh_run(link)
    def test_codec_restores_original(self):
        old=p.cons.MEMBERS.copy()
        with self.assertRaises(RuntimeError):
            with p.database_only_codec():
                self.assertEqual(set(p.cons.MEMBERS),{'database.dump','snapshot.json'})
                raise RuntimeError()
        self.assertEqual(p.cons.MEMBERS,old)
    def test_manifest_refuses_attachment(self):
        with p.database_only_codec():
            with self.assertRaises(Exception):p.get_manifest({}, {'database.dump':b'd','snapshot.json':b's','attachments/x':b'x'}, {})
    def test_manifest_identifies_narrow_scope(self):
        with p.database_only_codec():
            doc=p.get_manifest({'checkpoint_id':'a','instance':'b'},{'database.dump':b'd','snapshot.json':b's'},{})
        self.assertEqual(doc['scope'],'database-only-pilot');self.assertTrue(doc['fixture_only']);self.assertIn('external-attachments-refused',doc['exclusions'])
    def test_first_publication_real(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();aead=p.Aead(p.q.node(),p.q.clean_env())
            instance='a'*32;scope={'binding':{'instance':instance,'checkpoint_id':'b'*32},'artifact':'sha256:'+'c'*64,'state':'sha256:'+'d'*64,'versions':{'prisma':'5.14.0'}}
            # Use same full binding contract as actual conservation.
            scope['binding'].update(generation=1,epoch=1,revision=5,witness_digest='e'*64,facts_digest='f'*64,utc='2026-12-17T00:00:00Z')
            raw=b'non-PostgreSQL test bytes'
            result,evidence=p.publish_once(root,aead,raw,scope)
            self.assertEqual(result,raw);self.assertTrue(evidence['persistent_readback'])
            self.assertEqual(p.verify(root)['status'],'CIPHERTEXT_AUTHENTICATED')
            with self.assertRaises(Exception):p.publish_once(root,aead,raw,scope)
    def test_invalid_external_dependency_refused(self):
        class Fake:
            def sql(self,db,sql):
                if 'json_build_array(n.nspname' in sql:return '\n'.join(json.dumps(x.split('.')) for x in [*p.b.CAT['tables'],p.b.HISTORY])
                if 'email_attachments' in sql and 'count(*)' in sql:return '1'
                if 'pg_largeobject_metadata' in sql:return '0'
                return ''
        with self.assertRaises(p.q.ProbeFailure) as cm:p.PersistentPG.inventory(Fake(),'fixture_source')
        self.assertEqual(cm.exception.facts['reason'],'external_attachments_require_owner_storage_adapter')
if __name__=='__main__':unittest.main()
