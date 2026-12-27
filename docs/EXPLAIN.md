# How to explain FraudTrace

## Which file to open

| Stop on the map | File and line |
|---|---|
| ER model | `db/01_tables.sql:75` |
| Normal forms | `db/01_tables.sql:278`, `db/03_detection.sql:129` |
| Constraints and triggers | `db/01_tables.sql:68`, `db/02_payments.sql:16` |
| ACID and the ledger | `db/02_payments.sql:38`, `db/02_payments.sql:94` |
| Concurrency | `scripts/race.py:33`, `db/02_payments.sql:62` |
| Safe retries | `db/02_payments.sql:51` |
| Detection rules | `db/03_detection.sql:100`, `db/03_detection.sql:151`, `app/main.py:493` |
| Dynamic SQL | `db/03_detection.sql:84` |
| Indexes | `db/09_indexes.sql:3` |
| Recursive trace | `db/04_trace.sql:4` |
| Row-level security | `db/08_security.sql:46` |
| Audit chain | `db/06_audit.sql:14`, `db/06_audit.sql:31` |
| MongoDB events | `scripts/events.py:16`, `scripts/events.py:114` |

## Prompt 1: design and transactions

### ER model and tables
- **What it is:** 15 entity sets and 4 many-to-many relationships become 19 tables.
- **Where:** `db/01_tables.sql`
- **Show:** `account` in the middle, and `account_device` with a key made of two foreign keys.
- **Viva:** Why is `ledger_entry` a weak entity? It has no key of its own, only an entry number inside a payment. Without the payment it cannot exist.

### Normal forms
- **What it is:** Every fact is stored once, in the table whose key decides it.
- **Where:** `severity()` at the end of `db/01_tables.sql`
- **Show:** `alert` has `risk_score` but no severity column.
- **Viva:** Which normal form would a stored severity break? 3NF, because severity depends on risk_score and risk_score is not a key. We compute it with a function instead.

### Constraints and triggers
- **What it is:** The database refuses bad data, even when the app has a bug.
- **Where:** the CHECKs in `db/01_tables.sql`, and `ledger_balanced`, `txn_append_only` and `ledger_append_only` in `db/02_payments.sql`
- **Show:** run `scripts/check_1.py` and read PostgreSQL's own error texts.
- **Viva:** Why is the balance check deferred? The debit and the credit are two rows, so after the first one the payment is always unbalanced. The trigger waits until COMMIT.

### ACID and the ledger
- **What it is:** One payment is one transaction: a txn, a debit, a credit and two balances.
- **Where:** `post_transfer` and `v_balance_check` in `db/02_payments.sql`
- **Show:** `SELECT * FROM v_balance_check;` returns no rows on a clean database.
- **Viva:** Why keep a balance if the ledger has everything? Reading one number is fast, while adding up the ledger is slow. The view proves that the two agree.

### Concurrency
- **What it is:** 100 withdrawals of ₹100 reach a ₹1,000 account at the same time.
- **Where:** `withdraw` in `scripts/race.py`
- **Show:** `python scripts/race.py`: no lock allows far more than 10, FOR UPDATE and SERIALIZABLE allow exactly 10.
- **Viva:** What is a lost update? Two transactions read the same balance and both write their own result. The second write hides the first one.

### Safe retries
- **What it is:** A key sent with the payment makes a repeated request harmless.
- **Where:** step a of `post_transfer` in `db/02_payments.sql`
- **Show:** the same key five times gives the same payment number.
- **Viva:** What if the same key comes with another amount? The stored md5 of the first request does not match. The function refuses it with SQLSTATE P0003.

## Prompt 2: detection, tracing and security

### Detection rules (window functions)
- **What it is:** Six rules. Five read each payment together with the ones around it, and the sixth looks at who paid. Their weights add up to a risk score.
- **Where:** `detection_rule` rows, `detect` and `v_account_risk` in `db/03_detection.sql`
- **Show:** M1 has 85 (three rules), M2 to M4 have 85 because M1 is HIGH and paid them, Asha has 35 (one rule), M5 has only 25.
- **Viva:** Why a window function and not GROUP BY? GROUP BY turns the rows into one. A window function keeps every payment and puts the count or total beside it.

### Live alerts (trigger)
- **What it is:** An AFTER INSERT trigger checks both accounts of every payment inside the same transaction.
- **Where:** `raise_alerts` in `db/03_detection.sql`
- **Show:** post a payment and read the new row in `alert`.
- **Viva:** What does `app.setup_mode` do? It skips the trigger while old history is loaded. Any session of the app login can set it, so a real bank would give loading its own login.

### Dynamic SQL
- **What it is:** The SQL of each rule is a value in a table and runs when it is needed.
- **Where:** `run_rule` in `db/03_detection.sql`
- **Show:** `run_rule('X''; DROP TABLE txn; --', NULL, now())` answers "unknown rule".
- **Viva:** How do you stop SQL injection? The typed text is only compared with rule codes. Account ids and dates go in through USING, never into the SQL text.

### Recursive trace
- **What it is:** A query that uses its own result to find the next hop.
- **Where:** `trace_funds` in `db/04_trace.sql`
- **Show:** Ravi, M1, then M2 M3 M4, then M5 with ₹1,92,000. M3's earlier ₹30,000 is left out.
- **Viva:** What stops it from running forever? It follows only later payments and stops after 6 hops. The CYCLE clause ends a path that returns to an account it already visited.

### Shared devices and phones
- **What it is:** Accounts that share a device, phone or address are linked.
- **Where:** `linked_accounts` in `db/04_trace.sql`
- **Show:** M2 and M4 share a device, and M6 has M3's phone.
- **Viva:** Why HAVING and not WHERE? WHERE filters rows before grouping. HAVING filters groups, so it can test how many accounts share one device.

### Cases and holds
- **What it is:** An investigator opens a case and holds only the traced money.
- **Where:** `open_case` and `record_decision` in `db/05_cases.sql`
- **Show:** the four ATM withdrawals are refused with "192000.00 is on hold".
- **Viva:** Why hold an amount and not freeze the account? The owner may be innocent. They can still use the rest of their money.

### Audit chain
- **What it is:** Each entry stores a SHA-256 of its contents plus the previous hash.
- **Where:** `audit_append` and `verify_audit_chain` in `db/06_audit.sql`
- **Show:** change one row as the owner, and the check returns that log_id.
- **Viva:** Can someone cheat it? The owner could recompute every later hash, or delete the newest entries. To stop that, the latest hash must also be kept somewhere outside this database.

### Roles and row-level security
- **What it is:** The app login may only call our functions, and each investigator sees only their own cases.
- **Where:** `db/08_security.sql`
- **Show:** the same `SELECT * FROM fraud_case` as Kavya, Rohan and the auditor.
- **Viva:** Why WITH INHERIT FALSE? Otherwise the app always has the auditor's right to see every case. With it, the app must switch to that role on purpose.

## Prompt 3: MongoDB and the API

### MongoDB events
- **What it is:** Login events are documents, because every event type has different fields.
- **Where:** `scripts/events.py`: the validator, `shared_devices` and `sync`
- **Show:** three events with three shapes, and one device used by M2 and M4.
- **Viva:** Why not keep the money in MongoDB too? The ledger needs foreign keys, constraints and joins between many tables. The events only have to be stored and searched by account, device and time.

### Two databases, one story
- **What it is:** An aggregation finds the first and last time per account and device, and PostgreSQL stores the result with an upsert.
- **Where:** `sync` in `scripts/events.py`
- **Show:** running it twice changes nothing.
- **Viva:** What does ON CONFLICT DO UPDATE do? If the row exists, it updates it instead of failing. LEAST and GREATEST keep the earliest and the latest time.

### The API
- **What it is:** Plain Python functions that call the database and return the SQL that ran.
- **Where:** `app/main.py`: `Recorder` keeps the text and time, `session` sets who is logged in
- **Show:** the SQL board on any page.
- **Viva:** Which login does the app use? fraud_app, which may only read and call our functions. Only the lab endpoints that break something on purpose use the owner.
- **Limit:** the header X-User is not a real login. A real bank would check a password before it sets `app.investigator_id`.

### Indexes
- **What it is:** A B-tree on account and time finds one account's payments without reading the whole table.
- **Where:** `txn_from_time` in `db/09_indexes.sql`, the `index` function in `app/main.py`
- **Show:** the plan and the number of blocks with and without the index.
- **Viva:** How can you drop an index safely in a demo? DROP INDEX is part of the transaction. ROLLBACK brings the index straight back.

## Prompt 4: the web page

### How the page gets its data
- **What it is:** Plain HTML, CSS and JavaScript that call our API with `fetch()`. Every answer carries the SQL that ran.
- **Where:** `app/static`: `content.js` has the words, `demos.js` the 13 demos, `app.js` the pages and Present
- **Show:** press any button and read the SQL board with its time in ms.
- **Viva:** Is anything on the page typed in? Names, amounts, scores, errors and hashes come from the database. The Normal forms sheet is a worked example, and the page says so.

### Alerts that arrive by themselves
- **What it is:** The trigger calls `pg_notify`, the API listens, and the page shows a small red notice.
- **Where:** `raise_alerts` in `db/03_detection.sql`, `stream` in `app/main.py`
- **Show:** post the theft and watch the notice for M1.
- **Viva:** Why NOTIFY and not asking every second? The database tells us at once. Nothing is asked when nothing happens.

## Prompt 5: measuring it

### The sixth rule
- **What it is:** An account with 35 points of its own gets 25 more when a HIGH account paid it at least ₹20,000.
- **Where:** `paid_by_high` for live payments and `store_paid_by_high` for the whole dataset, in `db/03_detection.sql`
- **Show:** choose PAID_BY_HIGH on the Dynamic SQL page. It finds M2, M3 and M4.
- **Viva:** Why UNION and not UNION ALL? UNION drops accounts that were already found. When a round finds nothing new, the recursion stops.

### A fair test
- **What it is:** We hide rings in the data, run the rules and compare. Precision asks how many flagged accounts are guilty. Recall asks how many guilty accounts were flagged.
- **Where:** `scripts/evaluate.py`, results in `docs/results/results.md`
- **Show:** the Results page, and the row where all the tricks together still beat the rules.
- **Viva:** Is 100 percent recall realistic? No, because the standard rings behave the way the rules expect. With old accounts, small withdrawals and slow moves together, no ring account reaches HIGH.

### Speed
- **What it is:** EXPLAIN (ANALYZE, BUFFERS) runs a query and shows its time and the blocks it read.
- **Where:** `scripts/explain_study.py`
- **Show:** the Speed table on the Results page.
- **Viva:** Why does the trace gain so much from an index? Every hop searches by account and time. Without the index, each search reads the whole table again.
