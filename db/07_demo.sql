-- Starts a new demo run. Concept: append-only data, so a new demo is a new set of accounts.
-- Say: we never delete an old theft, because the ledger does not allow it.
CREATE FUNCTION new_demo_run(p_theft_at timestamptz, p_kind text) RETURNS int
LANGUAGE plpgsql AS $$
DECLARE v_run int;
BEGIN
  PERFORM pg_advisory_xact_lock(4029);
  SELECT coalesce(max(entity_id), 0) + 1 INTO v_run FROM audit_log WHERE action = 'DEMO_RUN_STARTED';
  PERFORM audit_append('DEMO_RUN_STARTED', 'run', v_run, NULL,
    jsonb_build_object('theft_at', p_theft_at, 'kind', p_kind));
  RETURN v_run;
END $$;

-- Creates one person of the story with account, phone, device and address. Concept: one transaction, six tables.
-- Say: the account number is 4028, then the run, then the role.
CREATE FUNCTION new_demo_account(p_run int, p_role int, p_first text, p_last text, p_type text,
                                 p_opened timestamptz, p_phone text, p_device text, p_ip inet) RETURNS bigint
LANGUAGE plpgsql AS $$
DECLARE v_customer bigint; v_account bigint; v_device bigint;
BEGIN
  INSERT INTO customer (first_name, last_name, email, kyc_status, created_at)
  VALUES (p_first, p_last, format('run%s.role%s@example.in', p_run, p_role), 'VERIFIED', p_opened)
  RETURNING customer_id INTO v_customer;
  INSERT INTO account (account_number, customer_id, account_type, opened_at)
  VALUES ('4028' || lpad(p_run::text, 4, '0') || lpad(p_role::text, 2, '0'), v_customer, p_type, p_opened)
  RETURNING account_id INTO v_account;
  INSERT INTO phone VALUES (p_phone, true) ON CONFLICT DO NOTHING;
  INSERT INTO customer_phone VALUES (v_customer, p_phone, p_opened::date, true);
  INSERT INTO device (fingerprint, device_type, os) VALUES (p_device, 'PHONE', 'Android') ON CONFLICT DO NOTHING;
  SELECT device_id INTO v_device FROM device WHERE fingerprint = p_device;
  INSERT INTO account_device VALUES (v_account, v_device, p_opened, now());
  INSERT INTO ip_address VALUES (p_ip, 'Bengaluru', 'India', false) ON CONFLICT DO NOTHING;
  INSERT INTO account_ip VALUES (v_account, p_ip, p_opened, now());
  RETURN v_account;
END $$;

-- The accounts of one demo run, by role number. Concept: SECURITY DEFINER hides the full account number.
-- Say: the app asks for roles and never reads the number itself.
CREATE FUNCTION demo_accounts(p_run int) RETURNS TABLE (role int, account_id bigint)
LANGUAGE sql STABLE AS $$
  SELECT right(account_number, 2)::int, account_id FROM account
  WHERE account_number LIKE '4028' || lpad(p_run::text, 4, '0') || '__' ORDER BY 1
$$;

-- Writes a refused payment to the audit log. Concept: the refused transaction rolled back, so we log it in a new one.
-- Say: a refusal leaves no payment behind, but it does leave an audit entry.
CREATE FUNCTION log_refusal(p_account bigint, p_amount numeric, p_message text) RETURNS bigint
LANGUAGE sql AS $$
  SELECT audit_append('PAYMENT_REFUSED', 'account', p_account, NULL,
                      jsonb_build_object('amount', p_amount, 'message', p_message))
$$;

-- Accounts without their full number. Concept: a view as a security layer.
-- Say: the web page sees only the last four digits, or the name of a person in our story.
CREATE VIEW v_account_masked AS
SELECT account_id, 'XXXXXX' || right(account_number, 4) AS masked_number,
       CASE WHEN account_type = 'SYSTEM' THEN CASE account_number WHEN 'CASH_OUT' THEN 'ATM' ELSE 'Outside bank' END
            WHEN account_number = 'LAB-PAYER' THEN 'Demo account'
            WHEN account_number = 'LAB-SHOP' THEN 'Demo shop'
            WHEN account_number LIKE '4028______' THEN
              (ARRAY['Ravi', 'M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'Asha', 'Meera Stores', 'Earlier payee',
                     'Rent', 'SIP', 'Family'])[right(account_number, 2)::int]
       END AS label,
       account_type, status, opened_at, balance, held_amount
FROM account;
