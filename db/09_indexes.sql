-- Fast lookups. Concept: B-tree indexes on what we search by.
-- Say: account first and time second, so one account's payments sit together in time order.
CREATE INDEX IF NOT EXISTS txn_from_time ON txn (from_account, created_at);
CREATE INDEX IF NOT EXISTS txn_to_time ON txn (to_account, created_at);

-- Foreign keys. PostgreSQL indexes primary keys by itself, but not foreign keys.
CREATE INDEX IF NOT EXISTS ledger_account ON ledger_entry (account_id);
CREATE INDEX IF NOT EXISTS account_customer ON account (customer_id);
CREATE INDEX IF NOT EXISTS customer_phone_phone ON customer_phone (phone_number);
CREATE INDEX IF NOT EXISTS account_device_device ON account_device (device_id);
CREATE INDEX IF NOT EXISTS account_ip_ip ON account_ip (ip);
CREATE INDEX IF NOT EXISTS alert_account_time ON alert (account_id, created_at);
CREATE INDEX IF NOT EXISTS alert_txn ON alert (txn_id);
CREATE INDEX IF NOT EXISTS alert_rule ON alert (rule_id);
CREATE INDEX IF NOT EXISTS alert_case ON alert (case_id);
CREATE INDEX IF NOT EXISTS case_investigator ON fraud_case (investigator_id);
CREATE INDEX IF NOT EXISTS case_account_account ON case_account (account_id);
CREATE INDEX IF NOT EXISTS note_investigator ON case_note (investigator_id);
CREATE INDEX IF NOT EXISTS decision_case ON decision (case_id);
CREATE INDEX IF NOT EXISTS decision_account ON decision (account_id);
CREATE INDEX IF NOT EXISTS decision_investigator ON decision (investigator_id);
CREATE INDEX IF NOT EXISTS audit_actor ON audit_log (actor_investigator_id);
