import copy,json,unittest,subprocess
from unittest.mock import Mock
import qualify as m
P='koa10c4a-'+'a'*32
IMAGE='postgres:16'
ID='sha256:'+'a'*64
PW='synthetic_fixture_secret'
def resolved():
    d=copy.deepcopy(m.TEMPLATE);d['name']=P;d['services']['postgres']['image']=IMAGE
    d['services']['postgres']['environment']['POSTGRES_PASSWORD']=PW;d['networks']['default']['name']=P+'_default'
    return d
def inspected():
    return {'HostConfig':{'NetworkMode':P+'_default','RestartPolicy':{'Name':'no'},'Tmpfs':{'/var/lib/postgresql/data':'rw','/tmp':'rw'}},'Config':{'Labels':{'com.docker.compose.project':P,'com.docker.compose.service':'postgres',m.LABEL:'lot10c4a'}},'Image':ID,'NetworkSettings':{'Ports':{'5432/tcp':[{'HostIp':'127.0.0.1','HostPort':'12345'}]},'Networks':{P+'_default':{}}},'Mounts':[{'Type':'tmpfs'},{'Type':'tmpfs'}]}
def toc():return '\n'.join([f'{i+1}; 0 1 TABLE DATA public '+('_prisma_migrations' if i==0 else f'fixture_{i}')+' fixture' for i in range(79)])
class DesignTests(unittest.TestCase):
    def test_template(self):self.assertFalse(m.template_check(m.TEMPLATE)['api_worker_defined'])
    def test_template_extra_api(self):
        d=copy.deepcopy(m.TEMPLATE);d['services']['api']={}
        with self.assertRaises(ValueError):m.template_check(d)
    def test_template_mount(self):
        d=copy.deepcopy(m.TEMPLATE);d['services']['postgres']['volumes']=['/host:/data']
        with self.assertRaises(ValueError):m.template_check(d)
    def test_template_secret(self):
        d=copy.deepcopy(m.TEMPLATE);d['services']['postgres']['environment']['POSTGRES_PASSWORD']='static'
        with self.assertRaises(ValueError):m.template_check(d)
    def test_resolved(self):self.assertTrue(m.resolved_check(resolved(),P,IMAGE,PW))
    def test_resolved_wrong_secret(self):
        with self.assertRaises(ValueError):m.resolved_check(resolved(),P,IMAGE,'wrong')
    def test_resolved_wrong_project(self):
        with self.assertRaises(ValueError):m.resolved_check(resolved(),'other',IMAGE,PW)
    def test_resolved_network_external(self):
        d=resolved();d['networks']['default']['external']=True
        with self.assertRaises(ValueError):m.resolved_check(d,P,IMAGE,PW)
    def test_resolved_wildcard_port(self):
        d=resolved();d['services']['postgres']['ports'][0]['host_ip']='0.0.0.0'
        with self.assertRaises(ValueError):m.resolved_check(d,P,IMAGE,PW)
    def test_inspect(self):self.assertEqual(m.inspect_check(inspected(),P,ID),12345)
    def test_inspect_image_moved(self):
        with self.assertRaises(ValueError):m.inspect_check(inspected(),P,'sha256:'+'b'*64)
    def test_inspect_foreign_project(self):
        with self.assertRaises(ValueError):m.inspect_check(inspected(),'foreign',ID)
    def test_inspect_mount(self):
        d=inspected();d['Mounts'].append({'Type':'bind'})
        with self.assertRaises(ValueError):m.inspect_check(d,P,ID)
    def test_inspect_privileged(self):
        d=inspected();d['HostConfig']['Privileged']=True
        with self.assertRaises(ValueError):m.inspect_check(d,P,ID)
    def test_archive(self):self.assertEqual(m.validate_toc(toc()),79)
    def test_archive_control_state(self):
        with self.assertRaises(ValueError):m.validate_toc(toc()+'\n987; 0 5 TABLE DATA fence_guard audit fixture')
    def test_archive_history_missing(self):
        with self.assertRaises(ValueError):m.validate_toc(toc().replace('_prisma_migrations','wrong'))
    def test_archive_table_missing(self):
        with self.assertRaises(ValueError):m.validate_toc('\n'.join(toc().splitlines()[:-1]))
class PluginEnvironmentTests(unittest.TestCase):
    def test_installation_variables(self):
        fake={'ProgramFiles':r'C:\Program Files','ProgramFiles(x86)':r'C:\Program Files (x86)','ProgramW6432':'C:/Program Files','ProgramData':'C:/ProgramData','ALLUSERSPROFILE':'C:/ProgramData','Path':'x'}
        self.assertEqual(m.docker_env(fake),fake)
    def test_no_external_overrides(self):
        fake={'Path':'x','DOCKER_HOST':'remote','DOCKER_CONTEXT':'foreign','DOCKER_CONFIG':'foreign','COMPOSE_FILE':'foreign','COMPOSE_PROJECT_NAME':'foreign','COMPOSE_PROFILES':'foreign','PGPASSWORD':'secret','FIXTURE_BOOTSTRAP_PASSWORD':'secret','ORGO_ADMISSION_PROFILE':'foreign'}
        self.assertEqual(m.docker_env(fake),{'Path':'x'})
    def test_version_v2(self):
        x=subprocess.CompletedProcess([],0,b'2.40.3\r\n',b'')
        self.assertEqual(m.compose_version_facts(x),{'version':'2.40.3'})
    def test_version_v5(self):
        x=subprocess.CompletedProcess([],0,b'v5.5.0-desktop.1\n',b'')
        self.assertEqual(m.compose_version_facts(x),{'version':'v5.5.0-desktop.1'})
    def test_invalid_version(self):
        with self.assertRaises(ValueError):m.compose_version_facts(subprocess.CompletedProcess([],0,b'arbitrary stdout',b''))
    def test_unknown_command_safe(self):
        with self.assertRaises(m.q.ProbeFailure) as ctx:m.compose_version_facts(subprocess.CompletedProcess([],125,b'',b"docker: 'compose' is not a docker command. secret-value"))
        facts=ctx.exception.facts;self.assertEqual(facts['category'],'command_not_recognized');self.assertNotIn('secret-value',json.dumps(facts))
    def test_plugin_failure_safe(self):
        with self.assertRaises(m.q.ProbeFailure) as ctx:m.compose_version_facts(subprocess.CompletedProcess([],125,b'',b'plugin launch failed at private-path'))
        facts=ctx.exception.facts;self.assertEqual(facts['category'],'plugin_discovery_or_launch');self.assertNotIn('private-path',json.dumps(facts))
class RestorePlanTests(unittest.TestCase):
    def test_explicit_public(self):
        self.assertEqual(m.archive_schema_plan('CREATE SCHEMA public;\nCREATE SCHEMA insights;\n'),{'create_public':True,'create_insights':True})
    def test_quoted_public_crlf(self):
        self.assertTrue(m.archive_schema_plan('CREATE SCHEMA "public";\r\nCREATE SCHEMA "insights";\r\n')['create_public'])
    def test_initdb_public(self):
        self.assertFalse(m.archive_schema_plan('-- Name: public; Type: SCHEMA; Schema: -; Owner: -\n-- *not* creating schema, since initdb creates it\nCREATE SCHEMA insights;\n')['create_public'])
    def test_unknown_public(self):
        with self.assertRaises(ValueError):m.archive_schema_plan('-- CREATE SCHEMA public;\nCREATE SCHEMA insights;\n')
    def test_unexpected_schema(self):
        with self.assertRaises(ValueError):m.archive_schema_plan('CREATE SCHEMA public;\nCREATE SCHEMA insights;\nCREATE SCHEMA fence_guard;\n')
    def test_duplicate_public(self):
        with self.assertRaises(ValueError):m.archive_schema_plan('CREATE SCHEMA public;\nCREATE SCHEMA public;\nCREATE SCHEMA insights;\n')
    def test_missing_insights(self):
        with self.assertRaises(ValueError):m.archive_schema_plan('CREATE SCHEMA public;\n')
    def test_archive_changed(self):
        pg=Mock();pg.exec.return_value.stdout=b'PGDMP'
        with self.assertRaises(ValueError):m.inspect_restore_archive(pg,{'bytes':5,'sha256':'0'*64})
        self.assertEqual(pg.exec.call_count,1)
    def test_public_empty_restrict(self):
        pg=Mock();pg.sql.side_effect=['t','t','0','0','0','','0']
        self.assertEqual(m.prepare_public_schema(pg,{'create_public':True,'create_insights':True})['action'],'removed_empty_public_restrict')
        calls=[c.args for c in pg.sql.call_args_list]
        self.assertIn(('fixture_restore','DROP SCHEMA public RESTRICT;'),calls)
        self.assertTrue(all(db=='fixture_restore' and 'CASCADE' not in sql for db,sql in calls))
    def test_public_retained(self):
        pg=Mock();pg.sql.side_effect=['t','t','0','0','0']
        self.assertEqual(m.prepare_public_schema(pg,{'create_public':False,'create_insights':True})['action'],'retained_empty_public')
        self.assertFalse(any('DROP' in c.args[1] for c in pg.sql.call_args_list))
    def test_nonempty_refused(self):
        pg=Mock();pg.sql.side_effect=['t','t','0','1']
        with self.assertRaises(ValueError):m.prepare_public_schema(pg,{'create_public':True,'create_insights':True})
        self.assertFalse(any('DROP' in c.args[1] for c in pg.sql.call_args_list))
    def test_wrong_target_refused(self):
        pg=Mock();pg.sql.return_value='f'
        with self.assertRaises(ValueError):m.prepare_public_schema(pg,{'create_public':True,'create_insights':True})
        self.assertEqual(pg.sql.call_count,1)
    def test_open_target_refused(self):
        pg=Mock();pg.sql.side_effect=['t','t','0','0','1']
        with self.assertRaises(ValueError):m.prepare_public_schema(pg,{'create_public':True,'create_insights':True})
        self.assertFalse(any('DROP' in c.args[1] for c in pg.sql.call_args_list))
    def test_restore_failure_filtered(self):
        pg=Mock();pg.role_cmd.return_value=subprocess.CompletedProcess([],1,b'',b'pg_restore: error: ERROR: schema "public" already exists\nprivate-value')
        with self.assertRaises(m.q.ProbeFailure) as ctx:m.run_scoped_restore(pg)
        self.assertEqual(ctx.exception.facts['category'],'duplicate_public_schema')
        self.assertNotIn('private-value',json.dumps(ctx.exception.facts))
        self.assertIn('--single-transaction',pg.role_cmd.call_args.args)
        self.assertIn('--exit-on-error',pg.role_cmd.call_args.args)
        self.assertIn('--no-owner',pg.role_cmd.call_args.args)
        self.assertIn('--no-acl',pg.role_cmd.call_args.args)
    def test_restore_permission_filtered(self):
        r=subprocess.CompletedProcess([],1,b'',b'ERROR: permission denied for schema xxx secret')
        self.assertEqual(m.restore_error_facts(r)['category'],'insufficient_privilege')
        self.assertNotIn('secret',json.dumps(m.restore_error_facts(r)))
    def test_restore_requires_fresh_fixture(self):
        pg=Mock();pg.started=False
        with self.assertRaises(ValueError):m.restore_scoped_target(pg,{'create_public':True,'create_insights':True},{})
        pg.exec.assert_not_called()
if __name__=='__main__':unittest.main()
