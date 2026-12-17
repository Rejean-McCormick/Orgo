-- Fixture-only, installed by its bootstrap administrator, never on a production DB.
BEGIN;
CREATE ROLE fixture_fence_owner NOLOGIN NOSUPERUSER NOCREATEDB CREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
GRANT fixture_api, fixture_worker TO fixture_fence_owner WITH ADMIN TRUE, INHERIT FALSE, SET FALSE;
GRANT pg_signal_backend TO fixture_fence_owner WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
-- Required to distinguish client backends from other backend types in PostgreSQL 16.
-- Never grant this role to the requester or expose query text through the interface.
GRANT pg_read_all_stats TO fixture_fence_owner WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO fixture_fence_owner;
-- Original database owner supplies the CONNECT grant chain; only its descendant grants are revoked.
SET ROLE fixture_migrate;
REVOKE CONNECT ON DATABASE fixture_source FROM fixture_api, fixture_worker;
GRANT CONNECT ON DATABASE fixture_source TO fixture_fence_owner WITH GRANT OPTION;
RESET ROLE;
SET ROLE fixture_fence_owner;
GRANT CONNECT ON DATABASE fixture_source TO fixture_api, fixture_worker;
RESET ROLE;
CREATE SCHEMA fence_guard AUTHORIZATION fixture;
REVOKE ALL ON SCHEMA fence_guard FROM PUBLIC;
GRANT USAGE ON SCHEMA fence_guard TO fixture_control, fixture_fence_owner;
CREATE TABLE fence_guard.approvals (
  subject text PRIMARY KEY CHECK (subject IN ('fixture_api','fixture_worker')),
  instance_id uuid NOT NULL, generation integer NOT NULL CHECK (generation > 0),
  cluster_id bigint NOT NULL, database_oid oid NOT NULL, role_oid oid NOT NULL,
  request_id uuid NOT NULL UNIQUE, expires_at timestamptz NOT NULL,
  phase text NOT NULL DEFAULT 'OPEN' CHECK (phase IN ('OPEN','CLOSING','FENCED')),
  closing_xid xid8,
  CHECK ((phase='OPEN') = (closing_xid IS NULL))
);
CREATE TABLE fence_guard.audit (
  request_id uuid NOT NULL, subject text NOT NULL,
  phase text NOT NULL CHECK (phase IN ('CLOSING','FENCED')),
  at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
  actor name NOT NULL, PRIMARY KEY(request_id, phase)
);
REVOKE ALL ON ALL TABLES IN SCHEMA fence_guard FROM PUBLIC;
GRANT SELECT, UPDATE(phase,closing_xid) ON fence_guard.approvals TO fixture_fence_owner;
GRANT INSERT ON fence_guard.audit TO fixture_fence_owner;
CREATE FUNCTION fence_guard.step(p_instance uuid,p_generation integer,p_subject text,p_request uuid,p_action text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
SET createrole_self_grant = ''
AS $f$
DECLARE a fence_guard.approvals%ROWTYPE; backend record; current_oid oid; live_count integer;
BEGIN
  IF session_user <> 'fixture_control' OR p_subject IS NULL OR p_subject NOT IN ('fixture_api','fixture_worker')
    OR p_action IS NULL OR p_action NOT IN ('close','finish') THEN
    RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='fence scope denied';
  END IF;
  SELECT * INTO a FROM fence_guard.approvals WHERE subject=p_subject FOR UPDATE;
  IF NOT FOUND OR a.instance_id IS DISTINCT FROM p_instance OR a.generation IS DISTINCT FROM p_generation
    OR a.request_id IS DISTINCT FROM p_request OR current_database()<>'fixture_source'
    OR a.database_oid IS DISTINCT FROM (SELECT oid FROM pg_catalog.pg_database WHERE datname=current_database())
    OR a.cluster_id IS DISTINCT FROM (SELECT system_identifier FROM pg_catalog.pg_control_system()) THEN
    RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='fence authority denied';
  END IF;
  SELECT oid INTO current_oid FROM pg_catalog.pg_roles WHERE rolname=p_subject AND NOT rolsuper AND NOT rolreplication
    AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolbypassrls;
  IF current_oid IS DISTINCT FROM a.role_oid OR EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members WHERE member=a.role_oid)
    OR EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members WHERE roleid=a.role_oid AND member<>(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='fixture_fence_owner'))
    OR current_setting('max_prepared_transactions')::integer<>0 OR EXISTS (SELECT 1 FROM pg_catalog.pg_prepared_xacts) THEN
    RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence topology invalid';
  END IF;
  IF p_action='close' AND a.phase='OPEN' THEN
    IF a.expires_at <= pg_catalog.clock_timestamp() THEN
      RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='fence authority expired';
    END IF;
    -- No dynamic SQL or user-selected identifier: only these two literal branches.
    IF p_subject='fixture_api' THEN
      ALTER ROLE fixture_api NOLOGIN;
      REVOKE CONNECT ON DATABASE fixture_source FROM fixture_api;
    ELSE
      ALTER ROLE fixture_worker NOLOGIN;
      REVOKE CONNECT ON DATABASE fixture_source FROM fixture_worker;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE oid=a.role_oid AND rolcanlogin)
      OR pg_catalog.has_database_privilege(a.role_oid,a.database_oid,'CONNECT') THEN
      RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence closure not effective';
    END IF;
    UPDATE fence_guard.approvals SET phase='CLOSING',closing_xid=pg_catalog.pg_current_xact_id() WHERE subject=p_subject;
    INSERT INTO fence_guard.audit(request_id,subject,phase,actor) VALUES (a.request_id,p_subject,'CLOSING',session_user);
    RETURN 'CLOSING';
  END IF;
  IF a.phase='OPEN' OR a.closing_xid=pg_catalog.pg_current_xact_id() THEN
    RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence closure not committed';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE oid=a.role_oid AND rolcanlogin)
    OR pg_catalog.has_database_privilege(a.role_oid,a.database_oid,'CONNECT') THEN
    RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence closure lost';
  END IF;
  IF p_action='close' THEN RETURN a.phase; END IF;
  IF NOT pg_catalog.pg_has_role(current_user,'pg_read_all_stats','USAGE') THEN
    RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence stats visibility missing';
  END IF;
  PERFORM pg_catalog.pg_stat_clear_snapshot();
  IF EXISTS (SELECT 1 FROM pg_catalog.pg_stat_activity WHERE usesysid=a.role_oid AND datid IS DISTINCT FROM a.database_oid) THEN
    RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence foreign session';
  END IF;
  SELECT count(*) INTO live_count FROM pg_catalog.pg_stat_activity WHERE usesysid=a.role_oid AND datid=a.database_oid;
  IF live_count>8 THEN RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence session bound exceeded'; END IF;
  IF EXISTS (SELECT 1 FROM pg_catalog.pg_stat_activity WHERE usesysid=a.role_oid AND datid=a.database_oid AND backend_type IS DISTINCT FROM 'client backend') THEN
    RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence backend type unavailable or unexpected';
  END IF;
  FOR backend IN SELECT pid FROM pg_catalog.pg_stat_activity WHERE usesysid=a.role_oid AND datid=a.database_oid AND backend_type='client backend' LOOP
    IF NOT pg_catalog.pg_terminate_backend(backend.pid,5000) THEN
      RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence termination incomplete';
    END IF;
  END LOOP;
  PERFORM pg_catalog.pg_stat_clear_snapshot();
  IF EXISTS (SELECT 1 FROM pg_catalog.pg_stat_activity WHERE usesysid=a.role_oid) THEN
    RAISE EXCEPTION USING ERRCODE='55000', MESSAGE='fence sessions remain';
  END IF;
  IF a.phase='CLOSING' THEN
    UPDATE fence_guard.approvals SET phase='FENCED' WHERE subject=p_subject;
    INSERT INTO fence_guard.audit(request_id,subject,phase,actor) VALUES(a.request_id,p_subject,'FENCED',session_user);
  END IF;
  RETURN 'FENCED';
END
$f$;
ALTER FUNCTION fence_guard.step(uuid,integer,text,uuid,text) OWNER TO fixture_fence_owner;
REVOKE ALL ON FUNCTION fence_guard.step(uuid,integer,text,uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION fence_guard.step(uuid,integer,text,uuid,text) TO fixture_control;
COMMIT;
