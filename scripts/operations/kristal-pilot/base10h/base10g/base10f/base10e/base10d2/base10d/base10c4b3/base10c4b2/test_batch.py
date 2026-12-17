import json,tempfile,unittest,pathlib
import qualify as q
class BatchTests(unittest.TestCase):
 def test_valid_events(self):
  self.assertEqual(q.observed_events('garbage\n{"event":"orgo.protected.denied","stage":"logical"}'),[('orgo.protected.denied','logical')])
 def test_no_forged_proof(self):
  self.assertEqual(q.observed_events('orgo.protected.denied\n{"event":"bad"}'),[])
 def test_stage_filter(self):
  self.assertEqual(q.observed_events('{"event":"orgo.protected.denied","stage":"password"}'),[('orgo.protected.denied',None)])
 def test_event_type(self):
  self.assertEqual(q.observed_events('null\n[]\n1\n{"event":"orgo.api.ready","port":5}'),[('orgo.api.ready',None)])
 def test_owner_inventory(self):self.assertEqual(len(q.PINS),532)
 def test_expected_overlay_inventory(self):
  self.assertEqual(len(q.OVERLAY),10)
 def test_overlay_hash(self):
  for f,v in q.OVERLAY.items():self.assertEqual(q.b.sha(q.HERE/'overlay'/f),v['new'])
 def test_no_migration_or_compose_overlay(self):
  self.assertFalse(any('migrations' in x or 'compose' in x for x in q.OVERLAY))
 def test_maintenance_guard(self):
  f=q.HERE/'overlay/apps/api/prisma/seed.ts';self.assertIn('OPS10C4B_SEED_DIRECT_DENIED',f.read_text())
 def test_legacy_source_preserved(self):
  f=q.HERE/'overlay/apps/api/src/orgo/platform/runtime-admission.ts'
  self.assertIn('gate ??= fixtureGate(purpose)',f.read_text())
 def test_web_client_is_pinned_and_staged(self):
  rel='apps/web/src/orgo/api.ts'
  self.assertIn(rel,q.STAGE_EXTRA)
  self.assertIn(q.PREFIX+rel,q.PINS)
 def test_cross_app_import(self):
  with tempfile.TemporaryDirectory(dir=q.HERE.parent) as temp:
   root=pathlib.Path(temp);f=root/'apps/api/test/unit/client.test.ts';f.parent.mkdir(parents=True)
   f.write_text("import { OrgoClient } from '../../../web/src/orgo/api';")
   with self.assertRaises(q.q.ProbeFailure):q.relative_graph(root)
   web=root/'apps/web/src/orgo/api.ts';web.parent.mkdir(parents=True);web.write_text('export class OrgoClient {}')
   self.assertEqual(q.relative_graph(root),1)
 def test_dynamic_imports_checked(self):
  with tempfile.TemporaryDirectory(dir=q.HERE.parent) as temp:
   root=pathlib.Path(temp);(root/'main.ts').write_text("await import('./missing')")
   with self.assertRaises(q.q.ProbeFailure):q.relative_graph(root)
 def test_outside_staging_denied(self):
  with tempfile.TemporaryDirectory(dir=q.HERE.parent) as temp:
   root=pathlib.Path(temp);(root/'main.ts').write_text("import '../outside';")
   with self.assertRaises(q.q.ProbeFailure):q.relative_graph(root)
 def test_compiler_diagnostic_redaction(self):
  root=q.HERE.parent/'test-stage'
  data=q.compiler_facts(f"{root/'apps/api/test/unit/client.test.ts'}(3,34): error TS2307: Cannot find module '../../../web/src/orgo/api' or its corresponding type declarations.\nsecret raw output",root,'full_typecheck')
  self.assertEqual(data['diagnostics'],[{'source':'apps/api/test/unit/client.test.ts','line':3,'column':34,'code':'TS2307','module':'../../../web/src/orgo/api'}])
  self.assertNotIn('secret raw output',json.dumps(data))
