-- The rules. Concept: rules stored as data, each with its own runnable SQL.
-- In every rule $1 = account ids (NULL means all) and $2 = since. The txn_id is the payment that started the pattern.
-- Say: to add a rule we insert a row, and no function changes.
INSERT INTO detection_rule (rule_code, rule_name, description, threshold, weight, sql_definition) VALUES
('PASS_THROUGH', 'Passed the money on',
 'Receives at least ₹20,000 and sends 80% or more of it on within 24 hours', 0.80, 35,
$rule$SELECT c.to_account, c.txn_id,
       jsonb_build_object('received', c.amount, 'sent', o.sent,
                          'percent', round(100 * o.sent / c.amount, 1))
FROM txn c
CROSS JOIN LATERAL (
  SELECT sum(o.amount) AS sent FROM txn o
  WHERE o.from_account = c.to_account
    AND o.created_at > c.created_at
    AND o.created_at <= c.created_at + interval '24 hours') o
WHERE c.amount >= 20000 AND o.sent >= 0.8 * c.amount
  AND ($1 IS NULL OR c.to_account = ANY ($1))
  AND c.created_at >= $2$rule$),
('FAN_OUT_NEW_PAYEES', 'Paid 3 new people',
 'Within 30 minutes of a credit of at least ₹20,000, pays 3 or more accounts it never paid before', 3, 25,
$rule$SELECT c.to_account, c.txn_id,
       jsonb_build_object('received', c.amount, 'new_payees', o.payees)
FROM txn c
CROSS JOIN LATERAL (
  SELECT count(DISTINCT o.to_account) AS payees FROM txn o
  WHERE o.from_account = c.to_account
    AND o.created_at > c.created_at
    AND o.created_at <= c.created_at + interval '30 minutes'
    AND NOT EXISTS (
      SELECT 1 FROM txn e
      WHERE e.from_account = o.from_account AND e.to_account = o.to_account
        AND e.created_at <= c.created_at)) o
WHERE c.amount >= 20000 AND o.payees >= 3
  AND ($1 IS NULL OR c.to_account = ANY ($1))
  AND c.created_at >= $2$rule$),
('NEW_ACCOUNT_LARGE_CREDIT', 'New account, large credit',
 'An account younger than 14 days receives at least ₹50,000', 50000, 25,
$rule$SELECT t.to_account, t.txn_id,
       jsonb_build_object('received', t.amount,
                          'age_days', extract(day FROM t.created_at - a.opened_at))
FROM txn t JOIN account a ON a.account_id = t.to_account
WHERE t.amount >= 50000
  AND t.created_at < a.opened_at + interval '14 days'
  AND ($1 IS NULL OR t.to_account = ANY ($1))
  AND t.created_at >= $2$rule$),
('STRUCTURING', 'Many ATM withdrawals below ₹50,000',
 'Three or more ATM withdrawals of ₹45,000 to ₹49,999 within 24 hours', 3, 35,
$rule$SELECT from_account, first_txn,
       jsonb_build_object('withdrawals', n, 'total', total)
FROM (
  SELECT from_account, created_at,
         (array_agg(txn_id) OVER w)[1] AS first_txn,
         count(*) OVER w AS n, sum(amount) OVER w AS total
  FROM txn
  WHERE channel = 'ATM' AND amount BETWEEN 45000 AND 49999
    AND ($1 IS NULL OR from_account = ANY ($1))
    AND created_at >= $2 - interval '24 hours'
  WINDOW w AS (PARTITION BY from_account ORDER BY created_at
               RANGE interval '24 hours' PRECEDING)) x
WHERE n >= 3 AND created_at >= $2$rule$),
('AMOUNT_ZSCORE', 'Unusually large payment',
 'An amount 4 or more standard deviations above the 30 days before it, with at least 5 payments', 4, 15,
$rule$SELECT from_account, txn_id,
       jsonb_build_object('amount', amount, 'usual', round(usual, 2),
                          'z_score', round((amount - usual) / spread, 1))
FROM (
  SELECT from_account, txn_id, amount, created_at,
         count(*) OVER w AS n, avg(amount) OVER w AS usual, stddev(amount) OVER w AS spread
  FROM txn
  WHERE ($1 IS NULL OR from_account = ANY ($1))
    AND created_at >= $2 - interval '30 days'
  WINDOW w AS (PARTITION BY from_account ORDER BY created_at
               RANGE BETWEEN interval '30 days' PRECEDING
                         AND interval '1 microsecond' PRECEDING)) x
WHERE n >= 5 AND spread > 0 AND (amount - usual) / spread >= 4
  AND created_at >= $2$rule$),
('PAID_BY_HIGH', 'Paid by a high-risk account',
 'Already has 35 points of its own, and a HIGH account paid it at least ₹20,000', 20000, 25,
$rule$SELECT account_id, txn_id, evidence
FROM paid_by_high($1, $2)$rule$);

-- Runs one stored rule. Concept: dynamic SQL with RETURN QUERY EXECUTE ... USING.
-- Say: the user picks a code, the values go in as parameters, and nothing typed becomes SQL.
CREATE FUNCTION run_rule(p_code text, p_accounts bigint[], p_since timestamptz)
RETURNS TABLE (account_id bigint, txn_id bigint, evidence jsonb)
LANGUAGE plpgsql STABLE AS $$
DECLARE v_sql text;
BEGIN
  SELECT sql_definition INTO v_sql
  FROM detection_rule WHERE rule_code = p_code;
  IF v_sql IS NULL THEN
    RAISE EXCEPTION 'unknown rule %', p_code;
  END IF;
  RETURN QUERY EXECUTE v_sql
    USING p_accounts, p_since;
END $$;

-- Runs the five rules that look only at payments. Concept: LATERAL join to a function.
-- Say: one row comes back for each rule that an account hit.
CREATE FUNCTION detect(p_accounts bigint[], p_since timestamptz)
RETURNS TABLE (account_id bigint, rule_id bigint, rule_code text, weight int,
               txn_id bigint, evidence jsonb, hit_at timestamptz)
LANGUAGE sql STABLE AS $$
  SELECT DISTINCT ON (h.account_id, r.rule_id, h.txn_id)
         h.account_id, r.rule_id, r.rule_code, r.weight, h.txn_id, h.evidence, t.created_at
  FROM detection_rule r
  CROSS JOIN LATERAL run_rule(r.rule_code, p_accounts, p_since) h
  JOIN txn t ON t.txn_id = h.txn_id
  JOIN account a ON a.account_id = h.account_id AND a.account_type <> 'SYSTEM'
  WHERE r.rule_code <> 'PAID_BY_HIGH'  -- it needs the other scores first
$$;

-- Score of each account now. Concept: view with a window function.
-- Say: we add the weights of the different rules it hit in the 24 hours up to its latest hit.
CREATE VIEW v_account_risk AS
SELECT account_id, least(100, sum(weight))::int AS risk_score,
       severity(least(100, sum(weight))::int) AS severity
FROM (
  SELECT DISTINCT account_id, rule_id
  FROM (SELECT account_id, rule_id, created_at,
               max(created_at) OVER (PARTITION BY account_id) AS latest
        FROM alert WHERE status <> 'CLEARED') a
  WHERE created_at > latest - interval '24 hours') hits
JOIN detection_rule USING (rule_id)
GROUP BY account_id;

-- Alerts with their severity. Concept: a derived column lives in a view.
-- Say: this is how we show severity without storing it.
CREATE VIEW v_alert AS
SELECT alert_id, account_id, rule_id, txn_id, risk_score,
       severity(risk_score) AS severity, status, evidence, created_at
FROM alert;

-- Score from an account's own rules, without PAID_BY_HIGH. Concept: view with a window function.
-- Say: PAID_BY_HIGH builds on this score, so it must not count itself.
CREATE VIEW v_own_risk AS
SELECT account_id, sum(weight) AS own_score, min(first_hit) AS first_hit, max(latest) AS latest_hit
FROM (
  SELECT account_id, rule_id, latest, min(created_at) AS first_hit
  FROM (SELECT account_id, rule_id, created_at,
               max(created_at) OVER (PARTITION BY account_id) AS latest
        FROM alert WHERE status <> 'CLEARED'
          AND rule_id <> (SELECT rule_id FROM detection_rule WHERE rule_code = 'PAID_BY_HIGH')) a
  WHERE created_at > latest - interval '24 hours'
  GROUP BY account_id, rule_id, latest) hits
JOIN detection_rule USING (rule_id)
GROUP BY account_id;

-- The sixth rule, for live payments. Concept: LATERAL join to the payer's latest alert.
-- Say: an account that is already suspicious becomes HIGH when a HIGH account paid it.
CREATE FUNCTION paid_by_high(p_accounts bigint[], p_since timestamptz)
RETURNS TABLE (account_id bigint, txn_id bigint, evidence jsonb, hit_at timestamptz)
LANGUAGE sql STABLE AS $$
  SELECT DISTINCT ON (o.account_id) o.account_id, t.txn_id,
         jsonb_build_object('received', t.amount, 'payer_score', p.risk_score), t.created_at
  FROM v_own_risk o
  JOIN txn t ON t.to_account = o.account_id AND t.amount >= 20000
    AND t.created_at > o.latest_hit - interval '24 hours' AND t.created_at <= o.latest_hit
  CROSS JOIN LATERAL (  -- OFFSET 0 makes PostgreSQL look up this one payer, not score every account
    SELECT r.first_hit FROM v_own_risk r WHERE r.account_id = t.from_account OFFSET 0) payer
  CROSS JOIN LATERAL (
    SELECT a.risk_score FROM alert a
    WHERE a.account_id = t.from_account AND a.status <> 'CLEARED'
    ORDER BY a.alert_id DESC LIMIT 1) p
  WHERE o.own_score >= 35 AND p.risk_score >= 60
    AND t.created_at >= payer.first_hit
    AND (p_accounts IS NULL OR o.account_id = ANY (p_accounts))
    AND t.created_at >= p_since
  ORDER BY o.account_id, t.created_at
$$;

-- Saves one new alert, unless this account hit the same rule in the last 24 hours. Concept: one transaction, three steps.
-- Say: the alert, its audit entry and the message to the web page belong together.
CREATE FUNCTION add_alert(p_account bigint, p_rule bigint, p_txn bigint, p_evidence jsonb,
                          p_hit_at timestamptz, p_now timestamptz) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE v_rule detection_rule; v_score int; v_alert bigint;
BEGIN
  IF EXISTS (SELECT 1 FROM alert a WHERE a.account_id = p_account AND a.rule_id = p_rule
               AND a.created_at > p_now - interval '24 hours') THEN RETURN; END IF;
  SELECT * INTO v_rule FROM detection_rule WHERE rule_id = p_rule;
  SELECT least(100, v_rule.weight + coalesce(sum(r.weight), 0)) INTO v_score
  FROM detection_rule r WHERE r.rule_id IN (
    SELECT a.rule_id FROM alert a WHERE a.account_id = p_account
      AND a.status <> 'CLEARED' AND a.created_at > p_hit_at - interval '24 hours');
  INSERT INTO alert (rule_id, txn_id, account_id, risk_score, evidence, created_at)
  VALUES (p_rule, p_txn, p_account, v_score, p_evidence, p_hit_at)
  RETURNING alert_id INTO v_alert;
  PERFORM audit_append('ALERT_RAISED', 'alert', v_alert, NULL, jsonb_build_object(
    'account_id', p_account, 'rule', v_rule.rule_code, 'score', v_score));
  PERFORM pg_notify('fraud_alerts', jsonb_build_object('alert_id', v_alert,
    'account_id', p_account, 'rule', v_rule.rule_code, 'score', v_score)::text);
END $$;

-- Checks each payment as it posts. Concept: AFTER INSERT trigger and NOTIFY.
-- Say: the alert is part of the same transaction, so a payment can never slip past the rules.
CREATE FUNCTION raise_alerts() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  v_accounts bigint[] := ARRAY[NEW.from_account, NEW.to_account];
  v_since timestamptz := NEW.created_at - interval '24 hours';
BEGIN
  IF current_setting('app.setup_mode', true) = 'on' THEN RETURN NULL; END IF;
  PERFORM add_alert(h.account_id, h.rule_id, h.txn_id, h.evidence, h.hit_at, NEW.created_at)
  FROM (SELECT * FROM detect(v_accounts, v_since) ORDER BY hit_at, weight) h;
  -- the sixth rule comes last, because it needs the scores that were just saved
  PERFORM add_alert(h.account_id, r.rule_id, h.txn_id, h.evidence, h.hit_at, NEW.created_at)
  FROM paid_by_high(v_accounts, v_since) h JOIN detection_rule r ON r.rule_code = 'PAID_BY_HIGH';
  RETURN NULL;
END $$;

CREATE TRIGGER txn_raise_alerts
  AFTER INSERT ON txn
  FOR EACH ROW EXECUTE FUNCTION raise_alerts();

-- The sixth rule for the whole dataset. Concept: WITH RECURSIVE and UNION.
-- Say: a new HIGH account can make the next one HIGH, and UNION stops when nothing new is found.
CREATE FUNCTION store_paid_by_high() RETURNS int LANGUAGE plpgsql AS $$
DECLARE v_count int;
BEGIN
  WITH RECURSIVE own AS MATERIALIZED (SELECT * FROM v_own_risk),
  high AS (
    SELECT account_id FROM own WHERE own_score >= 60
    UNION
    SELECT o.account_id
    FROM high h
    JOIN own payer ON payer.account_id = h.account_id
    JOIN txn t ON t.from_account = h.account_id AND t.amount >= 20000 AND t.created_at >= payer.first_hit
    JOIN own o ON o.account_id = t.to_account AND o.own_score >= 35
      AND t.created_at > o.latest_hit - interval '24 hours' AND t.created_at <= o.latest_hit),
  found AS (
    SELECT DISTINCT ON (o.account_id) o.account_id, o.own_score, t.txn_id, t.amount, t.created_at
    FROM high h
    JOIN own payer ON payer.account_id = h.account_id
    JOIN txn t ON t.from_account = h.account_id AND t.amount >= 20000 AND t.created_at >= payer.first_hit
    JOIN own o ON o.account_id = t.to_account AND o.own_score >= 35
      AND t.created_at > o.latest_hit - interval '24 hours' AND t.created_at <= o.latest_hit
    ORDER BY o.account_id, t.created_at)
  INSERT INTO alert (rule_id, txn_id, account_id, risk_score, evidence, created_at)
  SELECT r.rule_id, f.txn_id, f.account_id, least(100, f.own_score + r.weight),
         jsonb_build_object('received', f.amount), f.created_at
  FROM found f JOIN detection_rule r ON r.rule_code = 'PAID_BY_HIGH';
  GET DIAGNOSTICS v_count = ROW_COUNT;
  RETURN v_count;
END $$;

-- Stores alerts for the loaded history. Concept: INSERT ... SELECT with window functions.
-- Say: the same rule for the same account counts once in 24 hours, as in the trigger.
CREATE FUNCTION store_old_alerts() RETURNS int LANGUAGE plpgsql AS $$
DECLARE v_count int;
BEGIN
  WITH hits AS (
    SELECT *, lag(hit_at) OVER (PARTITION BY account_id, rule_id ORDER BY hit_at) AS before
    FROM detect(NULL, '-infinity')),
  kept AS (
    SELECT *, array_agg(rule_id) OVER (
             PARTITION BY account_id ORDER BY hit_at
             RANGE interval '24 hours' - interval '1 microsecond' PRECEDING) AS rules
    FROM hits WHERE before IS NULL OR hit_at > before + interval '24 hours')
  INSERT INTO alert (rule_id, txn_id, account_id, risk_score, evidence, created_at)
  SELECT k.rule_id, k.txn_id, k.account_id,
         (SELECT least(100, sum(r.weight)) FROM detection_rule r WHERE r.rule_id = ANY (k.rules)),
         k.evidence, k.hit_at
  FROM kept k ORDER BY k.hit_at;
  GET DIAGNOSTICS v_count = ROW_COUNT;
  PERFORM audit_append('OLD_ALERTS_STORED', 'alert', NULL, NULL, jsonb_build_object('alerts', v_count));
  RETURN v_count;
END $$;
