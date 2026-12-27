-- Refuses a payment whose debits and credits differ. Concept: deferred constraint trigger.
-- Say: after the first insert a payment is always unbalanced, so the check waits for COMMIT.
CREATE FUNCTION check_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_debit numeric; v_credit numeric;
BEGIN
  SELECT coalesce(sum(amount) FILTER (WHERE entry_type = 'DEBIT'), 0),
         coalesce(sum(amount) FILTER (WHERE entry_type = 'CREDIT'), 0)
    INTO v_debit, v_credit FROM ledger_entry WHERE txn_id = NEW.txn_id;
  IF v_debit <> v_credit THEN
    RAISE EXCEPTION 'payment % is not balanced: debits %, credits %', NEW.txn_id, v_debit, v_credit
      USING ERRCODE = 'check_violation', CONSTRAINT = 'ledger_balanced';
  END IF;
  RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER ledger_balanced
  AFTER INSERT ON ledger_entry
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION check_balanced();

-- Refuses UPDATE and DELETE. Concept: BEFORE trigger.
-- Say: a bank corrects a mistake with a new payment, never by editing an old one.
CREATE FUNCTION no_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only: % is not allowed', TG_TABLE_NAME, TG_OP;
END $$;

CREATE TRIGGER txn_append_only
  BEFORE UPDATE OR DELETE ON txn
  FOR EACH ROW EXECUTE FUNCTION no_change();

CREATE TRIGGER ledger_append_only
  BEFORE UPDATE OR DELETE ON ledger_entry
  FOR EACH ROW EXECUTE FUNCTION no_change();

-- Posts one payment. Concept: ACID transaction with row locks and an idempotency key.
-- Say: one call does everything or nothing, and locking the lower id first prevents a deadlock.
CREATE FUNCTION post_transfer(
  p_from bigint, p_to bigint, p_amount numeric, p_type text, p_channel text,
  p_idem_key text DEFAULT NULL, p_created_at timestamptz DEFAULT now()
) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
  v_hash text := md5(concat_ws('|', p_from, p_to, p_amount::numeric(14,2), p_type, p_channel));
  v_old idempotency_key;
  v_from account;
  v_to account;
  v_txn bigint;
BEGIN
  -- a. the key can be inserted only once
  IF p_idem_key IS NOT NULL THEN
    INSERT INTO idempotency_key (idem_key, request_hash) VALUES (p_idem_key, v_hash)
    ON CONFLICT DO NOTHING;
    IF NOT FOUND THEN
      SELECT * INTO v_old FROM idempotency_key WHERE idem_key = p_idem_key;
      IF v_old.request_hash = v_hash THEN RETURN v_old.txn_id; END IF;
      RAISE EXCEPTION 'key % was already used for a different payment', p_idem_key
        USING ERRCODE = 'P0003';
    END IF;
  END IF;

  -- b. lock both accounts, lower id first
  PERFORM 1 FROM account WHERE account_id IN (p_from, p_to) ORDER BY account_id FOR UPDATE;
  SELECT * INTO v_from FROM account WHERE account_id = p_from;
  SELECT * INTO v_to FROM account WHERE account_id = p_to;

  -- c. may this payment happen?
  IF v_from.status <> 'ACTIVE' THEN
    RAISE EXCEPTION 'the sending account is %', lower(v_from.status) USING ERRCODE = 'P0002';
  ELSIF v_to.status = 'CLOSED' THEN
    RAISE EXCEPTION 'the receiving account is closed' USING ERRCODE = 'P0002';
  ELSIF v_from.account_type <> 'SYSTEM' AND v_from.balance - v_from.held_amount < p_amount THEN
    RAISE EXCEPTION 'only % is available: % is on hold',
      v_from.balance - v_from.held_amount, v_from.held_amount USING ERRCODE = 'P0001';
  END IF;

  -- d. the payment, its two ledger lines, and both balances
  INSERT INTO txn (from_account, to_account, amount, txn_type, channel, created_at)
  VALUES (p_from, p_to, p_amount, p_type, p_channel, p_created_at) RETURNING txn_id INTO v_txn;
  INSERT INTO ledger_entry VALUES (v_txn, 1, p_from, 'DEBIT', p_amount),
                                  (v_txn, 2, p_to, 'CREDIT', p_amount);
  UPDATE account SET balance = balance - p_amount WHERE account_id = p_from;
  UPDATE account SET balance = balance + p_amount WHERE account_id = p_to;

  IF p_idem_key IS NOT NULL THEN
    UPDATE idempotency_key
    SET txn_id = v_txn, response = jsonb_build_object('txn_id', v_txn, 'status', 'POSTED')
    WHERE idem_key = p_idem_key;
  END IF;
  RETURN v_txn;
END $$;

-- Accounts whose balance differs from the ledger. Concept: view with GROUP BY.
-- Say: the ledger is the source of truth, so this view must return no rows.
CREATE VIEW v_balance_check AS
SELECT a.account_id, a.account_number, a.balance AS stored_balance,
       coalesce(l.balance, 0) AS ledger_balance
FROM account a
LEFT JOIN (
  SELECT account_id,
         sum(CASE entry_type WHEN 'CREDIT' THEN amount ELSE -amount END) AS balance
  FROM ledger_entry GROUP BY account_id) l USING (account_id)
WHERE a.balance <> coalesce(l.balance, 0);
