-- The two investigators. Concept: sample rows for row-level security.
-- Say: each of them sees only their own cases.
INSERT INTO investigator (investigator_id, name, email, designation) VALUES
  (1, 'Inspector Kavya', 'kavya@bank.example', 'Inspector'),
  (2, 'Analyst Rohan', 'rohan@bank.example', 'Analyst');
SELECT setval(pg_get_serial_sequence('investigator', 'investigator_id'), 2);

-- Stops people working on a case that is not theirs. Concept: a check inside the database.
-- Say: functions with the owner's rights skip row-level security, so they must check by themselves.
CREATE FUNCTION check_my_case(p_case_id bigint, p_investigator_id bigint) RETURNS void
LANGUAGE plpgsql STABLE AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM fraud_case WHERE case_id = p_case_id
      AND investigator_id = p_investigator_id
      AND investigator_id = NULLIF(current_setting('app.investigator_id', true), '')::bigint) THEN
    RAISE EXCEPTION 'case % is not one of your cases', p_case_id USING ERRCODE = 'insufficient_privilege';
  END IF;
END $$;

-- Opens a case from an alert. Concept: a function that is one transaction over several tables.
-- Say: it runs the trace and writes each account with its role, hop and stolen amount.
CREATE FUNCTION open_case(p_alert_id bigint, p_investigator_id bigint) RETURNS bigint
LANGUAGE plpgsql AS $$
DECLARE v_alert alert; v_case bigint;
BEGIN
  SELECT * INTO v_alert FROM alert WHERE alert_id = p_alert_id FOR UPDATE;
  IF v_alert.alert_id IS NULL OR v_alert.status <> 'OPEN' THEN
    RAISE EXCEPTION 'alert % is not open', p_alert_id;
  END IF;

  INSERT INTO fraud_case (investigator_id, priority)
  SELECT p_investigator_id, severity FROM v_account_risk WHERE account_id = v_alert.account_id
  RETURNING case_id INTO v_case;

  INSERT INTO case_account (case_id, account_id, role_in_case, hop_depth, attributed_amount)
  SELECT v_case, from_account, 'VICTIM', 0, amount FROM txn WHERE txn_id = v_alert.txn_id;

  WITH trail AS (SELECT * FROM trace_funds(v_alert.txn_id))
  INSERT INTO case_account (case_id, account_id, role_in_case, hop_depth, attributed_amount)
  SELECT v_case, t.to_account,
         CASE WHEN EXISTS (SELECT 1 FROM trail n JOIN account x ON x.account_id = n.to_account
                           WHERE n.from_account = t.to_account AND x.account_type <> 'SYSTEM')
              THEN 'MULE' ELSE 'CASH_OUT' END,
         min(t.hop), sum(t.stolen)
  FROM trail t JOIN account a ON a.account_id = t.to_account AND a.account_type <> 'SYSTEM'
  GROUP BY t.to_account
  ON CONFLICT DO NOTHING;

  INSERT INTO case_account (case_id, account_id, role_in_case)
  SELECT DISTINCT v_case, linked_account_id, 'LINKED'
  FROM linked_accounts(ARRAY(SELECT account_id FROM case_account
                             WHERE case_id = v_case AND role_in_case <> 'VICTIM'))
  ON CONFLICT DO NOTHING;

  UPDATE alert SET status = 'IN_CASE', case_id = v_case
  WHERE status = 'OPEN' AND created_at >= v_alert.created_at - interval '24 hours'
    AND account_id IN (SELECT account_id FROM case_account
                       WHERE case_id = v_case AND role_in_case IN ('MULE', 'CASH_OUT'));

  PERFORM audit_append('CASE_OPENED', 'fraud_case', v_case, p_investigator_id,
    jsonb_build_object('alert_id', p_alert_id, 'accounts',
      (SELECT count(*) FROM case_account WHERE case_id = v_case)));
  RETURN v_case;
END $$;

-- Adds a numbered note. Concept: weak entity, numbered inside its case.
-- Say: locking the case row stops two notes from taking the same number.
CREATE FUNCTION add_note(p_case_id bigint, p_investigator_id bigint, p_text text) RETURNS int
LANGUAGE plpgsql AS $$
DECLARE v_no int;
BEGIN
  PERFORM check_my_case(p_case_id, p_investigator_id);
  PERFORM 1 FROM fraud_case WHERE case_id = p_case_id FOR UPDATE;
  INSERT INTO case_note (case_id, note_no, investigator_id, note_text)
  SELECT p_case_id, coalesce(max(note_no), 0) + 1, p_investigator_id, p_text
  FROM case_note WHERE case_id = p_case_id
  RETURNING note_no INTO v_no;
  PERFORM audit_append('NOTE_ADDED', 'fraud_case', p_case_id, p_investigator_id,
    jsonb_build_object('note_no', v_no));
  RETURN v_no;
END $$;

-- Records a decision and carries it out. Concept: authorisation, locking and audit in one transaction.
-- Say: HOLD_AMOUNT holds only the traced money, so an innocent person can still use the rest.
CREATE FUNCTION record_decision(p_case_id bigint, p_account_id bigint, p_investigator_id bigint,
                                p_type text, p_amount numeric, p_reason text) RETURNS bigint
LANGUAGE plpgsql AS $$
DECLARE v_acc account; v_traced numeric; v_amount numeric; v_id bigint;
BEGIN
  PERFORM check_my_case(p_case_id, p_investigator_id);
  SELECT attributed_amount INTO v_traced FROM case_account
  WHERE case_id = p_case_id AND account_id = p_account_id;
  IF NOT FOUND THEN RAISE EXCEPTION 'account % is not part of case %', p_account_id, p_case_id; END IF;
  SELECT * INTO v_acc FROM account WHERE account_id = p_account_id FOR UPDATE;

  IF p_type = 'HOLD_AMOUNT' THEN
    v_amount := LEAST(coalesce(p_amount, v_traced), v_acc.balance - v_acc.held_amount);
    IF v_amount <= 0 THEN RAISE EXCEPTION 'there is no money left to hold'; END IF;
    UPDATE account SET held_amount = held_amount + v_amount WHERE account_id = p_account_id;
  ELSIF p_type = 'FREEZE' THEN
    UPDATE account SET status = 'FROZEN' WHERE account_id = p_account_id;
  ELSIF p_type = 'CLEAR' THEN
    UPDATE account SET status = 'ACTIVE', held_amount = 0 WHERE account_id = p_account_id;
    UPDATE alert SET status = 'CLEARED' WHERE account_id = p_account_id AND case_id = p_case_id;
  ELSIF p_type = 'ESCALATE' THEN
    UPDATE fraud_case SET priority = 'HIGH', status = 'UNDER_REVIEW' WHERE case_id = p_case_id;
  END IF;

  INSERT INTO decision (case_id, account_id, investigator_id, decision_type, amount, reason)
  VALUES (p_case_id, p_account_id, p_investigator_id, p_type, v_amount, p_reason)
  RETURNING decision_id INTO v_id;
  PERFORM audit_append('DECISION_' || p_type, 'decision', v_id, p_investigator_id,
    jsonb_build_object('case_id', p_case_id, 'account_id', p_account_id, 'amount', v_amount, 'reason', p_reason));
  RETURN v_id;
END $$;

-- Closes a case. Concept: a CHECK makes sure that a closed case has a date.
-- Say: status and date change together, or not at all.
CREATE FUNCTION close_case(p_case_id bigint, p_investigator_id bigint) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
  PERFORM check_my_case(p_case_id, p_investigator_id);
  UPDATE fraud_case SET status = 'CLOSED', closed_at = now() WHERE case_id = p_case_id;
  PERFORM audit_append('CASE_CLOSED', 'fraud_case', p_case_id, p_investigator_id, '{}');
END $$;

-- How many cases exist, without showing them. Concept: SECURITY DEFINER gives one number and nothing more.
-- Say: the page needs this only to show that row-level security is hiding something.
CREATE FUNCTION case_count() RETURNS bigint LANGUAGE sql STABLE AS $$
  SELECT count(*) FROM fraud_case
$$;
