"""Fixed, closed fixture-only identity reconciliation; never dispatch external work."""
import hashlib,json,re,uuid
from conservation import need
DB='fixture_restore'
MUTABLE={'public.login_sessions','public.identity_challenges','public.oidc_attempts','public.api_tokens'}
# SQL is fixed (except locally generated UUID hex/hash in source test data).
GUARD="""DO $guard$ BEGIN
IF current_database()<>'fixture_restore' OR current_user<>'fixture' OR
 NOT EXISTS(SELECT 1 FROM pg_database WHERE datname=current_database() AND pg_get_userbyid(datdba)='fixture_target_owner') OR
 EXISTS(SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()) OR
 EXISTS(SELECT 1 FROM pg_prepared_xacts) OR
 EXISTS(SELECT 1 FROM pg_roles WHERE rolname IN ('fixture_api','fixture_worker','fixture_migrate','fixture_seed','fixture_restore_owner','fixture_target_api','fixture_target_worker','fixture_target_owner','fixture_control') AND rolcanlogin) THEN
 RAISE EXCEPTION 'fixture target closure required';
END IF; END $guard$;"""
UPDATES={
 'sessions':"UPDATE public.login_sessions SET terminated_at=transaction_timestamp(),terminated_reason='forced' WHERE terminated_at IS NULL",
 'challenges':"UPDATE public.identity_challenges SET consumed_at=transaction_timestamp() WHERE consumed_at IS NULL",
 'oidc':"UPDATE public.oidc_attempts SET consumed_at=coalesce(consumed_at,transaction_timestamp()),verifier='' WHERE consumed_at IS NULL OR verifier<>''",
 'api_tokens':"UPDATE public.api_tokens SET expires_at=transaction_timestamp(),updated_at=transaction_timestamp() WHERE expires_at IS NULL OR expires_at>transaction_timestamp()",
}
# The transport is fixed to the disposable admin socket used by the inherited harness.
# No caller-provided SQL, database, role, identifier, or stdout/stderr is exported.
SEED_STEPS=('identity_challenges','oidc_attempts','api_tokens','integration_pending','integration_succeeded')
STEP_PREFIX='OPS10F_SQL_STEP_'
CHALLENGE_KIND='reset'
CHALLENGE_KINDS=('invite','reset')
def sql_steps(pg,q,db,statements):
    need(db in ('fixture_source','fixture_restore'),'sql_database_scope')
    labels=tuple(label for label,_ in statements)
    need(len(labels)==len(set(labels)) and all(re.fullmatch(r'[a-z_]+',label) for label in labels),'sql_step_labels')
    script=''.join(f'\\echo {STEP_PREFIX}{label}\n{sql.rstrip(";")};\n' for label,sql in statements)
    result=pg.exec('psql','-X','-qAt','-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose','-U','fixture','-d',db,data=script.encode('utf8'),ok=False)
    output=result.stdout.decode('utf8','replace').splitlines()
    observed=[line[len(STEP_PREFIX):] for line in output if line.startswith(STEP_PREFIX)]
    if result.returncode:
        states=sorted(set(re.findall(r'(?m)(?:^|: )(?:ERROR|FATAL|PANIC):\s+([0-9A-Z]{5}):',result.stderr.decode('utf8','replace'))))
        step=observed[-1] if observed and observed[-1] in labels else 'before_first_step'
        raise q.ProbeFailure('10f_fixture_sql_failed',database=db,step=step,sqlstates=states,exit_code=result.returncode)
    need(tuple(observed)==labels,'sql_step_inventory')
    return [line for line in output if not line.startswith(STEP_PREFIX) and line.strip()]
def seed_statements():
    a,b,c,d,e,f=[uuid.uuid4().hex for _ in range(6)]
    # Produce the string in Python rather than applying SQL arithmetic to text.
    token_hash=hashlib.sha256(('fixture-'+d).encode('ascii')).hexdigest()
    challenge_hash=hashlib.sha256(('fixture-'+b).encode('ascii')).hexdigest()
    inserts=[
        ('identity_challenges',f"""INSERT INTO public.identity_challenges(id,organization_id,user_id,kind,token_hash,expires_at)
SELECT '{a}'::uuid,organization_id,id,'{CHALLENGE_KIND}','{challenge_hash}',now()+interval '1 day' FROM public.user_accounts ORDER BY id LIMIT 1"""),
        ('oidc_attempts',f"""INSERT INTO public.oidc_attempts(state_hash,organization_id,browser_hash,verifier,nonce_hash,expires_at)
SELECT '{c}',organization_id,'fixture-browser','fixture-verifier','fixture-nonce',now()+interval '1 day' FROM public.user_accounts ORDER BY id LIMIT 1"""),
        ('api_tokens',f"""INSERT INTO public.api_tokens(id,organization_id,token_hash,name,scopes,created_by_user_id,updated_at)
SELECT '{d}'::uuid,organization_id,'{token_hash}'::text,'fixture-recovery',ARRAY['fixture']::text[],id,now() FROM public.user_accounts ORDER BY id LIMIT 1"""),
        ('integration_pending',f"""INSERT INTO public.integration_operations(id,organization_id,provider,operation,subject_type,subject_id,status,idempotency_key,correlation_id,request_metadata)
SELECT '{e}'::uuid,organization_id,'fixture-no-provider','fixture-hold','task',id,'PENDING'::public."IntegrationStatus",'fixture-{e}','fixture-{e}','{{}}'::jsonb FROM public.tasks ORDER BY id LIMIT 1"""),
        ('integration_succeeded',f"""INSERT INTO public.integration_operations(id,organization_id,provider,operation,subject_type,subject_id,status,idempotency_key,correlation_id,request_metadata,receipt,completed_at)
SELECT '{f}'::uuid,organization_id,'fixture-no-provider','fixture-preserve','task',id,'SUCCEEDED'::public."IntegrationStatus",'fixture-{f}','fixture-{f}','{{}}'::jsonb,'{{"fixture":true}}'::jsonb,now() FROM public.tasks ORDER BY id LIMIT 1"""),
    ]
    need(tuple(k for k,_ in inserts)==SEED_STEPS,'seed_step_inventory')
    # Assert each inserted row exists before COMMIT, avoiding false positive no-op inserts.
    guard=f"""DO $seed$ BEGIN
IF NOT EXISTS(SELECT 1 FROM public.identity_challenges WHERE id='{a}'::uuid AND kind='{CHALLENGE_KIND}') OR
 NOT EXISTS(SELECT 1 FROM public.oidc_attempts WHERE state_hash='{c}') OR
 NOT EXISTS(SELECT 1 FROM public.api_tokens WHERE id='{d}'::uuid) OR
 NOT EXISTS(SELECT 1 FROM public.integration_operations WHERE id='{e}'::uuid AND status='PENDING') OR
 NOT EXISTS(SELECT 1 FROM public.integration_operations WHERE id='{f}'::uuid AND status='SUCCEEDED') THEN
 RAISE EXCEPTION 'fixture seed insertion incomplete';
END IF; END $seed$"""
    return [('begin','BEGIN')]+[(label,f"WITH inserted AS ({sql} RETURNING 1) SELECT json_build_array('{label}',count(*))::text FROM inserted") for label,sql in inserts]+[('seed_assertions',guard),('commit','COMMIT')]
def parse_counts(rows,expected):
    pairs=[json.loads(line) for line in rows]
    need(all(type(pair) is list and len(pair)==2 and type(pair[0]) is str and type(pair[1]) is int and pair[1]>=0 for pair in pairs),'sql_count_shape')
    need(len(pairs)==len(expected) and {pair[0] for pair in pairs}==set(expected),'sql_count_inventory')
    return dict(pairs)
def validate_challenge_catalog(rows):
    need(type(rows) is list and len(rows)==1,'challenge_check_inventory')
    name,validated,definition=rows[0]
    need(name=='challenge_kind_check' and validated is True and definition.startswith('CHECK') and re.search(r'\bkind\b',definition) is not None,'challenge_check_shape')
    need(tuple(re.findall(r"'([^']+)'",definition))==CHALLENGE_KINDS and CHALLENGE_KIND in CHALLENGE_KINDS,'challenge_kind_contract')
    return {'constraint':name,'validated':True,'fixture_kind':CHALLENGE_KIND,'allowed_kinds':list(CHALLENGE_KINDS)}
def challenge_catalog(pg):
    rows=pg.sql('fixture_source',"""SELECT json_build_array(conname,convalidated,pg_get_constraintdef(oid))::text
FROM pg_constraint WHERE conrelid='public.identity_challenges'::regclass AND contype='c' ORDER BY conname""")
    return validate_challenge_catalog([json.loads(line) for line in rows.splitlines()])
def seed(pg,q):
    result=parse_counts(sql_steps(pg,q,'fixture_source',seed_statements()),SEED_STEPS)
    need(result=={k:1 for k in SEED_STEPS},'seed_positive_coverage')
    return {'synthetic_challenge':1,'synthetic_oidc':1,'synthetic_api_token':1,'synthetic_integration_operations':2,'insertions':result}
def readiness(pg,q):
    need(not sql_steps(pg,q,DB,[('target_guard',GUARD)]),'target_guard_output')
    for role in ('fixture_target_api','fixture_target_worker','fixture_api','fixture_worker'):
        pg.deny_connect(role,DB)
    return True
def classifications(pg):
    d={}
    for table in ('outbox_messages','integration_operations'):
        rows=pg.sql(DB,f"SELECT json_build_array(status::text,count(*))::text FROM public.{table} GROUP BY status ORDER BY status")
        d[table]=dict(json.loads(row) for row in rows.splitlines())
    return d
def effect_plan(c):
    need(set(c)=={'outbox_messages','integration_operations'},'effect_inventory')
    rules={'outbox_messages':{'PENDING':'HOLD_REVIEW','PROCESSING':'UNCERTAIN_NO_RETRY','SUCCEEDED':'PRESERVE_TERMINAL','DEAD':'PRESERVE_TERMINAL'},'integration_operations':{'PENDING':'HOLD_REVIEW','RUNNING':'UNCERTAIN_NO_RETRY','SUCCEEDED':'PRESERVE_TERMINAL','FAILED':'HOLD_REVIEW'}}
    out={}
    for table,states in c.items():
        need(set(states)<=set(rules[table]) and all(type(n) is int and n>0 for n in states.values()),'unknown_effect_state')
        out[table]={s:{'count':n,'action':rules[table][s]} for s,n in states.items()}
    return {'states':out,'activation':'BLOCKED','external_provider_contacted':False,'auto_retry':False}
def apply(pg,q):
    statements=[('begin','BEGIN'),('target_guard',GUARD)]
    for k,step in UPDATES.items():
        statements.append((k,f"WITH changed AS ({step} RETURNING 1) SELECT json_build_array('{k}',count(*))::text FROM changed"))
    statements.append(('commit','COMMIT'))
    return parse_counts(sql_steps(pg,q,DB,statements),UPDATES)
def reconcile(pg,a,before,q):
    readiness(pg,q)
    effects=effect_plan(classifications(pg))
    need(all(s in effects['states'][t] for t in ('outbox_messages','integration_operations') for s in ('PENDING','SUCCEEDED')),'effect_positive_coverage')
    counts=apply(pg,q)
    need(all(v>=1 for v in counts.values()),'identity_positive_coverage')
    after=a.business_snapshot(pg,DB)
    need(after.keys()==before.keys() and all(after[k]==before[k] for k in before if k!='tables'),'reconcile_non_table_change')
    need(set(after['tables'])==set(before['tables']) and all(after['tables'][t]['rows']==before['tables'][t]['rows'] for t in before['tables']),'reconcile_row_counts')
    need(all(after['tables'][t]==before['tables'][t] for t in set(before['tables'])-MUTABLE),'unrelated_table_changed')
    need(all(after['tables'][t]!=before['tables'][t] for t in MUTABLE),'positive_mutation_missing')
    remaining=pg.sql(DB,"SELECT (SELECT count(*) FROM login_sessions WHERE terminated_at IS NULL)+(SELECT count(*) FROM identity_challenges WHERE consumed_at IS NULL)+(SELECT count(*) FROM oidc_attempts WHERE consumed_at IS NULL OR verifier<>'')+(SELECT count(*) FROM api_tokens WHERE expires_at IS NULL OR expires_at>now())").strip()
    need(remaining=='0','identity_still_usable')
    need(apply(pg,q)=={k:0 for k in UPDATES},'reconcile_not_idempotent')
    need(a.business_snapshot(pg,DB)==after,'reconcile_second_change')
    need(effect_plan(classifications(pg))==effects,'effect_plan_changed')
    readiness(pg,q)
    need(a.business_snapshot(pg,'fixture_source')==before,'source_changed_by_reconciliation')
    return {'identity_changes':counts,'preserved_other_tables':len(before['tables'])-len(MUTABLE),'row_counts_preserved':True,'idempotent':True,'source_unchanged':True,'target_closed':True,'effects':effects}
