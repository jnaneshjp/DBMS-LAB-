-- Two roles. Concept: least privilege.
-- Say: fraud_app is the login of the web app, and fraud_auditor can read but change nothing.
DO $$ BEGIN CREATE ROLE fraud_app LOGIN; EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL; END $$;
DO $$ BEGIN CREATE ROLE fraud_auditor NOLOGIN; EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL; END $$;
-- Without INHERIT FALSE the app would always have the auditor's right to see every case.
GRANT fraud_auditor TO fraud_app WITH INHERIT FALSE, SET TRUE;

GRANT USAGE ON SCHEMA public TO fraud_app, fraud_auditor;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO fraud_auditor;

-- What the web app may read. It may not write to any table, and it cannot see the schema eval.
GRANT SELECT ON txn, ledger_entry, idempotency_key, detection_rule, alert, investigator,
  fraud_case, case_account, case_note, decision, audit_log,
  phone, customer_phone, device, account_device, ip_address, account_ip,
  v_balance_check, v_account_risk, v_own_risk, v_alert, v_account_masked TO fraud_app;
-- Column rights: no account_number and no email.
GRANT SELECT (account_id, customer_id, account_type, status, opened_at, balance, held_amount) ON account TO fraud_app;
GRANT SELECT (customer_id, first_name, last_name, kyc_status, created_at) ON customer TO fraud_app;

-- Functions that change data run with the owner's rights. Concept: SECURITY DEFINER with a fixed search_path.
-- Say: the app can post a payment through our function, but it cannot write to txn by itself.
ALTER FUNCTION post_transfer SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION open_case SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION add_note SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION record_decision SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION close_case SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION new_demo_run SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION new_demo_account SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION demo_accounts SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION case_count SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION log_refusal SECURITY DEFINER SET search_path = public, pg_temp;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
GRANT EXECUTE ON FUNCTION severity, run_rule, detect, paid_by_high, trace_funds, excluded_payments, linked_accounts,
  audit_hash, verify_audit_chain, case_count TO fraud_app, fraud_auditor;
GRANT EXECUTE ON FUNCTION post_transfer, open_case, add_note, record_decision, close_case,
  new_demo_run, new_demo_account, demo_accounts, log_refusal TO fraud_app;

-- Each investigator sees only their own cases. Concept: row-level security.
-- Say: the database adds this filter to every query, so the web page cannot forget it.
ALTER TABLE fraud_case ENABLE ROW LEVEL SECURITY;
ALTER TABLE case_account ENABLE ROW LEVEL SECURITY;
ALTER TABLE case_note ENABLE ROW LEVEL SECURITY;
ALTER TABLE decision ENABLE ROW LEVEL SECURITY;

CREATE POLICY own_cases ON fraud_case FOR SELECT TO fraud_app
  USING (investigator_id = NULLIF(current_setting(
    'app.investigator_id', true), '')::bigint);
-- These three follow the case: the subquery already sees only your own cases.
CREATE POLICY own_cases ON case_account FOR SELECT TO fraud_app
  USING (case_id IN (SELECT case_id FROM fraud_case));
CREATE POLICY own_cases ON case_note FOR SELECT TO fraud_app
  USING (case_id IN (SELECT case_id FROM fraud_case));
CREATE POLICY own_cases ON decision FOR SELECT TO fraud_app
  USING (case_id IN (SELECT case_id FROM fraud_case));

-- The auditor reads every case.
CREATE POLICY auditor_reads_all ON fraud_case FOR SELECT TO fraud_auditor USING (true);
CREATE POLICY auditor_reads_all ON case_account FOR SELECT TO fraud_auditor USING (true);
CREATE POLICY auditor_reads_all ON case_note FOR SELECT TO fraud_auditor USING (true);
CREATE POLICY auditor_reads_all ON decision FOR SELECT TO fraud_auditor USING (true);
