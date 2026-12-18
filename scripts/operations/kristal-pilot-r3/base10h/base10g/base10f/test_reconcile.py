"""R2 preflight: synthetic SQL generation, diagnostic transport and count validation.
No PostgreSQL behavior is claimed by these tests.
"""
from pathlib import Path
import json,re,subprocess,unittest
from types import SimpleNamespace
import reconcile as rec
class Failure(RuntimeError):
    def __init__(self,label,**facts):self.facts={'reason':label,**facts}
Q=SimpleNamespace(ProbeFailure=Failure)
class FakePG:
    def __init__(self,fail=None,missing=None,overrides=None,raw_error=None):
        self.fail=fail;self.missing=missing;self.overrides=overrides or {};self.raw_error=raw_error;self.calls=[]
    def exec(self,*args,data,ok):
        self.calls.append((args,data,ok))
        text=data.decode(); labels=re.findall(r'^\\echo OPS10F_SQL_STEP_([a-z_]+)$',text,re.M)
        lines=[]
        for label in labels:
            if label!=self.missing:lines.append(rec.STEP_PREFIX+label)
            if label==self.fail:
                err=self.raw_error or b'ERROR:  42725: operator is not unique: secret-not-for-report\n'
                return subprocess.CompletedProcess(args,3,('\n'.join(lines)+'\n').encode(),err)
            if label in rec.SEED_STEPS or label in rec.UPDATES:
                lines.append(json.dumps([label,self.overrides.get(label,1)]))
        return subprocess.CompletedProcess(args,0,('\n'.join(lines)+'\n').encode(),b'')
class ReconcileTests(unittest.TestCase):
    def test_generated_literal(self):
        statements=dict(rec.seed_statements());sql=statements['api_tokens']
        self.assertRegex(sql,r"SELECT '[0-9a-f]{32}'::uuid,organization_id,'[0-9a-f]{64}'::text")
        self.assertNotRegex(sql,r"'[^']*'\s*\+\s*'")
        self.assertIn("ARRAY['fixture']::text[]",sql)
    def test_seed_exact_inventory_and_transaction(self):
        steps=rec.seed_statements();self.assertEqual([k for k,_ in steps],['begin',*rec.SEED_STEPS,'seed_assertions','commit'])
        self.assertEqual(steps[0][1],'BEGIN');self.assertEqual(steps[-1][1],'COMMIT')
        self.assertIn('RAISE EXCEPTION',steps[-2][1])
    def test_seed_positive(self):
        pg=FakePG();self.assertEqual(rec.seed(pg,Q)['insertions'],{k:1 for k in rec.SEED_STEPS});self.assertEqual(len(pg.calls),1)
    def test_seed_zero_refused(self):
        with self.assertRaisesRegex(ValueError,'seed_positive_coverage'):rec.seed(FakePG(overrides={'api_tokens':0}),Q)
    def test_unexpected_count_refused(self):
        with self.assertRaisesRegex(ValueError,'seed_positive_coverage'):rec.seed(FakePG(overrides={'api_tokens':2}),Q)
    def test_source_error_step_and_sqlstate(self):
        with self.assertRaises(Failure) as err:rec.seed(FakePG(fail='api_tokens'),Q)
        self.assertEqual(err.exception.facts,{'reason':'10f_fixture_sql_failed','database':'fixture_source','step':'api_tokens','sqlstates':['42725'],'exit_code':3})
        self.assertNotIn('secret-not-for-report',str(err.exception.facts))
    def test_prefixed_state(self):
        with self.assertRaises(Failure) as err:rec.seed(FakePG(fail='integration_succeeded',raw_error=b'psql:<stdin>:11: ERROR:  22P02: invalid input\n'),Q)
        self.assertEqual(err.exception.facts['sqlstates'],['22P02']);self.assertEqual(err.exception.facts['step'],'integration_succeeded')
    def test_missing_marker_refused(self):
        with self.assertRaisesRegex(ValueError,'sql_step_inventory'):rec.seed(FakePG(missing='api_tokens'),Q)
    def test_database_scope(self):
        pg=FakePG()
        with self.assertRaisesRegex(ValueError,'sql_database_scope'):rec.sql_steps(pg,Q,'real_database',[('test','SELECT 1')])
        self.assertFalse(pg.calls)
    def test_duplicate_label_refused(self):
        pg=FakePG()
        with self.assertRaisesRegex(ValueError,'sql_step_labels'):rec.sql_steps(pg,Q,'fixture_source',[('step','SELECT 1'),('step','SELECT 2')])
        self.assertFalse(pg.calls)
    def test_duplicate_count_refused(self):
        with self.assertRaisesRegex(ValueError,'sql_count_inventory'):rec.parse_counts(['["api_tokens",1]','["api_tokens",1]'],('api_tokens','oidc'))
    def test_bad_count_refused(self):
        for bad in ('["api_tokens",true]','["api_tokens",-1]','["api_tokens","1"]'):
            with self.assertRaisesRegex(ValueError,'sql_count_shape'):rec.parse_counts([bad],('api_tokens',))
    def test_apply_closed_target_transaction(self):
        pg=FakePG();self.assertEqual(rec.apply(pg,Q),{k:1 for k in rec.UPDATES})
        args,data,ok=pg.calls[0];text=data.decode()
        self.assertEqual(args[-2:],('-d','fixture_restore'));self.assertIn('ON_ERROR_STOP=1',args)
        self.assertLess(text.index('BEGIN;'),text.index(rec.GUARD));self.assertLess(text.index(rec.GUARD),text.index('UPDATE public.login_sessions'));self.assertTrue(text.endswith('COMMIT;\n'))
    def test_apply_failure_diagnostic(self):
        with self.assertRaises(Failure) as err:rec.apply(FakePG(fail='oidc',raw_error=b'ERROR:  42501: permission denied\n'),Q)
        self.assertEqual(err.exception.facts['step'],'oidc');self.assertEqual(err.exception.facts['database'],'fixture_restore')
    def test_guard_failure_diagnostic(self):
        with self.assertRaises(Failure) as err:rec.apply(FakePG(fail='target_guard',raw_error=b'ERROR:  P0001: fixture target closure required\n'),Q)
        self.assertEqual(err.exception.facts['step'],'target_guard');self.assertEqual(err.exception.facts['sqlstates'],['P0001'])
    def test_challenge_kind_real_contract(self):
        steps=dict(rec.seed_statements())
        self.assertRegex(steps['identity_challenges'],r"id,'reset','[0-9a-f]{64}'")
        self.assertIn("AND kind='reset'",steps['seed_assertions'])
        self.assertNotIn('fixture-recovery',steps['identity_challenges'])
    def test_challenge_catalog_positive(self):
        rows=[['challenge_kind_check',True,"CHECK ((kind = ANY (ARRAY['invite'::text, 'reset'::text])))"]]
        self.assertEqual(rec.validate_challenge_catalog(rows)['fixture_kind'],'reset')
    def test_challenge_catalog_invalid_refused(self):
        rows=[['challenge_kind_check',False,"CHECK ((kind = ANY (ARRAY['invite'::text, 'reset'::text])))"]]
        with self.assertRaisesRegex(ValueError,'challenge_check_shape'):rec.validate_challenge_catalog(rows)
    def test_challenge_catalog_wrong_values_refused(self):
        rows=[['challenge_kind_check',True,"CHECK (kind IN ('invite','fixture-recovery'))"]]
        with self.assertRaisesRegex(ValueError,'challenge_kind_contract'):rec.validate_challenge_catalog(rows)
    def test_challenge_catalog_missing_refused(self):
        with self.assertRaisesRegex(ValueError,'challenge_check_inventory'):rec.validate_challenge_catalog([])
def schema_inventory(root):
    migrations=sorted((root/'Orgo/Orgo/apps/api/prisma/migrations').glob('*/migration.sql'))
    sql='\n'.join(p.read_text(encoding='utf8') for p in migrations)
    tables={}
    for table,body in re.findall(r'CREATE TABLE "public"\."([a-z_]+)" \((.*?)\n\);',sql,re.S):
        tables[table]=set(re.findall(r'^\s+"([a-z_]+)"\s+',body,re.M))
    checks=0
    for k,stmt in rec.seed_statements():
        if k not in rec.SEED_STEPS:continue
        match=re.search(r'INSERT INTO public\.([a-z_]+)\(([^)]+)\)',stmt)
        rec.need(match and set(match[2].split(','))<=tables[match[1]],'seed_columns_differ')
        checks+=1
    for label,stmt in rec.UPDATES.items():
        table=re.search(r'UPDATE public\.([a-z_]+) SET ',stmt)[1]
        cols=set(re.findall(r'\b([a-z_]+)\s*=',stmt.split(' WHERE ')[0].split(' SET ')[1]))
        rec.need(cols and cols<=tables[table],'update_columns_differ')
        checks+=1
    rec.need(checks==9 and 'CREATE TYPE "public"."IntegrationStatus" AS ENUM (\'PENDING\', \'RUNNING\', \'SUCCEEDED\', \'FAILED\')' in sql,'schema_enum_inventory')
    # Prisma columns alone were insufficient (R2): check custom SQL constraints too.
    challenge=re.search(r"ALTER TABLE identity_challenges ADD CONSTRAINT challenge_kind_check CHECK \(kind IN \(([^)]+)\)\);",sql)
    rec.need(challenge and tuple(re.findall(r"'([^']+)'",challenge[1]))==rec.CHALLENGE_KINDS and rec.CHALLENGE_KIND in rec.CHALLENGE_KINDS,'challenge_migration_check')
    # All CHECKs affecting these four mutable tables and integration_operations reviewed.
    touched={'identity_challenges','oidc_attempts','api_tokens','login_sessions','integration_operations'}
    constraints=re.findall(r'ALTER TABLE (?:public\.)?"?([a-z_]+)"? ADD CONSTRAINT "?([a-z_]+)"? CHECK',sql)
    rec.need({(t,n) for t,n in constraints if t in touched}=={('identity_challenges','challenge_kind_check')},'reconcile_custom_checks_changed')
    rec.need('CREATE TYPE "public"."LoginTerminationReason" AS ENUM (\'logout\', \'timeout\', \'forced\', \'unknown\')' in sql,'termination_enum')
    return {'statements_reviewed':checks,'custom_checks_reviewed':1,'fixture_challenge_kind':rec.CHALLENGE_KIND,'kind':'STATIC_PINNED_MIGRATION_INVENTORY'}
