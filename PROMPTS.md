# FraudTrace: build it from scratch

A simulated bank that catches a theft. ₹2,00,000 is stolen from Ravi and moves through five mule accounts. The database spots it, follows the money with one recursive query, holds it and proves nobody changed the records.

The web page is drawn like a metro map. The red line is the theft. The other four lines are the DBMS syllabus, with 13 stops. Every stop has a live demo, the exact SQL that ran, the words to say, and a likely viva question.

This file replaces `build-prompts.md` and `phase-4-improvements.md`. The 19 tables and the main function names are the same as in your lab record, so your ER diagram and normalisation table stay correct.

## How to use this file

1. Put both files in your `DBMS-LAB-` folder: `PROMPTS.md` (this file) and `design/reference.html` (the finished design of the web page).
2. Install PostgreSQL 16, Python 3.11 or newer, and MongoDB Community Server. Prompt 1 checks all three and tells you what is missing.
3. Open Claude Code in that folder and type: `Read PROMPTS.md and do Prompt 1.`
4. Start a new session for each prompt. Go on only when the check script shows PASS on every line.

| Prompt | What you get | Done when |
|---|---|---|
| 1 | Tables, payments, sample data | `check_1.py` passes |
| 2 | Detection, tracing, holding money, audit, security | `check_2.py` passes |
| 3 | MongoDB events and the API | `check_3.py` passes |
| 4 | The web page | you have clicked through all 13 stops |
| 5 | Measured results, report numbers, demo script | the Results page is filled |
| Viva coach | Practice with an examiner | any time, after each prompt |

Prompts 1 to 4 give you the complete demo. Prompt 5 gives you the numbers for the report.

---

## Prompt 1: the database

```text
I am a 5th-semester CSE student building my DBMS lab project, FraudTrace, from scratch on Windows. This is Prompt 1 of 5 in PROMPTS.md. I must explain every part in a viva, so simple, short and readable beats clever.

THE PROJECT
A simulated bank with synthetic data and no real money. ₹2,00,000 is stolen from Ravi and moves through mule accounts M1 to M5. PostgreSQL keeps a double-entry ledger, detects suspicious payments, follows the stolen money with a recursive query, holds it and logs every decision. MongoDB keeps login events. A web page shows each DBMS concept as a live demo.

RULES FOR ALL FIVE PROMPTS (copy them into CLAUDE.md)
- The database does the work: constraints, triggers, functions, views and policies in SQL. Python only calls them. No ORM.
- PostgreSQL 16, Python 3.11+ with psycopg 3.2 or newer and its ConnectionPool, FastAPI, and plain HTML, CSS and JavaScript. No async code: plain functions and threads are easier to explain, and they avoid psycopg's event-loop problem on Windows.
- Scripts are Python files, so they run on Windows.
- Every SQL object starts with a comment of at most 3 lines: what it does, which DBMS concept it shows, and one sentence I can say about it.
- docs/EXPLAIN.md grows with every prompt. For each concept: what it is, where it is in our code, what to show, and one viva question with a two-sentence answer.
- Never invent a number. Results come only from running the code.
- Start each prompt by showing me a short plan. Work in small steps, run each step and commit after it. Ask me before you push.
- End each prompt by telling me, in at most 10 simple sentences, what you built and how I should explain it.

1. CHECK MY LAPTOP
- Look for Python, PostgreSQL (the service, its version, and psql, which may not be on the PATH), MongoDB and Docker. Use the local PostgreSQL 16 if it is there. If something is missing, stop and give me the exact install steps for Windows.
- Create .gitignore (.env, venv, __pycache__, data files) and .env.example. Tell me which line of .env needs my PostgreSQL password. I will type it in the file myself, never in the chat.
- Folders: db/ (numbered .sql files), scripts/, app/, docs/. design/reference.html is already there for Prompt 4.

2. TABLES (db/01_tables.sql): exactly these 19, in 3NF. Money is NUMERIC(14,2), times are timestamptz, ids are BIGINT identity.
- customer(customer_id, first_name, last_name, email UNIQUE, kyc_status VERIFIED|PENDING, created_at)
- phone(phone_number text PK, is_verified)
- customer_phone(customer_id, phone_number, registered_on, is_primary), PK(customer_id, phone_number)
- device(device_id, fingerprint UNIQUE, device_type, os)
- account_device(account_id, device_id, first_seen, last_seen), PK(account_id, device_id)
- ip_address(ip inet PK, city, country, is_vpn)
- account_ip(account_id, ip, first_seen, last_seen), PK(account_id, ip)
- account(account_id, account_number UNIQUE, customer_id NULL, account_type SAVINGS|CURRENT|WALLET|SYSTEM, status ACTIVE|FROZEN|CLOSED, opened_at, balance, held_amount DEFAULT 0)
- txn(txn_id, from_account, to_account, amount, txn_type TRANSFER|DEPOSIT|WITHDRAWAL, channel UPI|IMPS|NEFT|ATM, status POSTED|REVERSED, created_at)
- ledger_entry(txn_id, entry_no, account_id, entry_type DEBIT|CREDIT, amount), PK(txn_id, entry_no): weak entity
- idempotency_key(idem_key text PK, request_hash, txn_id UNIQUE NULL, response jsonb, created_at)
- detection_rule(rule_id, rule_code UNIQUE, rule_name, description, threshold, weight, sql_definition)
- alert(alert_id, rule_id, txn_id, account_id, risk_score, status OPEN|IN_CASE|CLEARED, evidence jsonb, case_id NULL, created_at)
- investigator(investigator_id, name, email UNIQUE, designation)
- fraud_case(case_id, investigator_id, priority, status OPEN|UNDER_REVIEW|CLOSED, opened_at, closed_at)
- case_account(case_id, account_id, role_in_case VICTIM|MULE|CASH_OUT|LINKED, hop_depth, attributed_amount), PK(case_id, account_id)
- case_note(case_id, note_no, investigator_id, note_text, created_at), PK(case_id, note_no): weak entity
- decision(decision_id, case_id, account_id, investigator_id, decision_type HOLD_AMOUNT|FREEZE|CLEAR|ESCALATE, amount NULL, reason NOT NULL, decided_at)
- audit_log(log_id, prev_log_id UNIQUE NULL -> audit_log, action, entity_type, entity_id, actor_investigator_id NULL, payload jsonb, entry_hash, logged_at)
Also:
- Real foreign keys everywhere. CHECKs: amount > 0, from_account <> to_account, balance >= 0 unless SYSTEM, held_amount >= 0, customer_id required unless SYSTEM.
- Name every constraint in plain words (amount_must_be_positive, accounts_must_differ), because the web page shows PostgreSQL's real error text.
- Severity is not stored: it depends on risk_score, so storing it would break 3NF. A function severity(score) returns HIGH from 60, MEDIUM from 35, otherwise LOW.
- Two SYSTEM accounts, EXTERNAL_IN and CASH_OUT, so that every payment has a sender and a receiver.
- A separate schema "eval" holds the planted truth (gt_account, gt_ring, gt_benign). Only the evaluation script may read it.
- Indexes in their own file: txn_from_time on txn(from_account, created_at), txn_to_time on txn(to_account, created_at), and the foreign keys.

3. PAYMENTS (db/02_payments.sql)
- post_transfer(p_from, p_to, p_amount, p_type, p_channel, p_idem_key DEFAULT NULL, p_created_at DEFAULT now()) returns txn_id. One call is one transaction:
  a. If a key is given, insert it with ON CONFLICT DO NOTHING, together with an md5 of the request. Key already there with the same md5: return the stored txn_id. Different md5: raise an error.
  b. Lock both accounts with SELECT ... FOR UPDATE, lower account_id first, so two payments cannot deadlock.
  c. Refuse if the sender is not ACTIVE, the receiver is CLOSED, or balance - held_amount is too small (SYSTEM accounts excepted). Use SQLSTATE P0001 for not enough money, P0002 for an inactive account and P0003 for a reused key, with messages a person can read.
  d. Insert the txn, one DEBIT and one CREDIT, then update both balances.
- A DEFERRABLE INITIALLY DEFERRED constraint trigger checks at COMMIT that debits equal credits.
- Triggers refuse UPDATE and DELETE on txn and ledger_entry.
- View v_balance_check lists accounts whose balance differs from the ledger. It must be empty.

4. SAMPLE DATA (scripts/generate_data.py --size small|medium|full --seed 42)
- small: about 2,000 customers, 60,000 payments and 4 rings, for the demo. medium: about 5,000 customers, 100,000 payments and 40 rings. full: 1,000,000+ payments and 40 rings.
- 90 days of normal life in India: NEFT salaries, UPI shop payments, transfers between friends, ATM withdrawals, more in the day than at night. Realistic first names and cities. Each customer has 1-2 devices, 1-2 phones and a few IPs, and some families share a device.
- Mule rings, recorded in eval: a victim sends ₹1.5-3 lakh to a mule account opened 1-10 days earlier; within 5-15 minutes it is split between 2-4 new mules; within 15-60 minutes they send it to one collector, who withdraws it at ATMs in amounts of ₹45,000-49,999. Ring members share devices, phones or IPs.
- Innocent look-alikes, also recorded: people who pass most of their salary on within an hour every month, families who pool money, and shops that empty their account daily.
- Load with COPY and never let a customer balance go below zero. For the bulk load only, disable the user triggers on txn and ledger_entry, then enable them again and prove with one query that every payment balances.

5. THE RACE (scripts/race.py)
- run(mode) opens a new account (number starting RACE-) with ₹1,000 and sends 100 withdrawals of ₹100 with a ThreadPoolExecutor of 40 threads. none: read the balance, wait 50 ms, write the balance worked out in Python. lock: the same with FOR UPDATE. ser: SERIALIZABLE, and try again on SQLSTATE 40001.
- Return: allowed, refused, retries, stored balance, ledger balance, money created. Expect none to allow far more than 10, and lock and ser to allow exactly 10.

6. CHECK (scripts/check_1.py prints PASS or FAIL per line)
- An unbalanced payment fails at COMMIT. UPDATE and DELETE on txn fail. An overdraft fails. Paying from a FROZEN account fails.
- The same key five times gives one payment. The same key with another amount is refused.
- v_balance_check is empty, except for RACE- accounts left behind by "none": that is the view catching the lost update. The race gives exactly 10 with lock and with ser.

Finish with README.md (setup and run steps), docs/EXPLAIN.md and CLAUDE.md. Show me the check output and stop.
```

---

## Prompt 2: catch the thief

```text
Read CLAUDE.md, then PROMPTS.md. This is Prompt 2 of 5. Run scripts/check_1.py first and fix anything that fails.

1. RULES AS DATA (db/03_detection.sql)
- Fill detection_rule with five rules. sql_definition holds the exact runnable query, with $1 = account ids (NULL means all) and $2 = since, and returns account_id, txn_id, evidence jsonb. The txn_id is the payment that started the pattern.
  PASS_THROUGH [35]: receives >= ₹20,000 and sends >= 80% of it on within 60 minutes.
  FAN_OUT_NEW_PAYEES [25]: after a credit >= ₹20,000, pays >= 3 accounts it never paid before, within 30 minutes (use NOT EXISTS).
  NEW_ACCOUNT_LARGE_CREDIT [25]: an account younger than 14 days receives >= ₹50,000.
  STRUCTURING [35]: >= 3 ATM withdrawals of ₹45,000-49,999 within 24 hours (window function).
  AMOUNT_ZSCORE [15]: an outgoing amount with z-score >= 4 against the account's previous 30 days, with >= 5 earlier payments (window functions, skip when the deviation is 0).
- run_rule(p_code, p_accounts, p_since): dynamic SQL. It looks up the rule and runs it with RETURN QUERY EXECUTE ... USING. An unknown code raises "unknown rule". Nothing a user types may become part of the SQL. Declare it STABLE, so it cannot change data. Only the owner may edit detection_rule.
- detect(p_accounts, p_since) runs every rule through run_rule. SYSTEM accounts are skipped.
- Risk score = the sum of the weights of the different rules an account hit in the 24 hours up to its latest hit, at most 100. View v_account_risk shows score and severity.

2. LIVE ALERTS
- An AFTER INSERT trigger on txn runs detect() for the two accounts, from NEW.created_at - 24 hours (not now(), because the theft has its own clock). It inserts new alerts with the current score, without repeating the same rule for the same account within 24 hours, writes an audit entry and calls pg_notify('fraud_alerts', a small JSON).
- Skip it when the setting app.setup_mode is on. That is only for loading old history.

3. FOLLOW THE MONEY (db/04_trace.sql)
- trace_funds(p_txn, p_max_hops DEFAULT 6, p_window DEFAULT '48 hours') with WITH RECURSIVE. Start with the theft. From each account it reaches, follow only payments made after the money arrived and inside the window. Stop at CASH_OUT and use the CYCLE clause. Cast the first amount to plain numeric, or PostgreSQL complains that the column types differ.
- Stolen share of a payment = LEAST(amount, amount * stolen money received / total sent in the window), rounded to paise. PostgreSQL does not allow SUM directly in the recursive part, so get the total from a LATERAL subquery. Return one row per payment: when several paths reach it, add the shares, but never more than the amount.
- excluded_payments(p_txn): payments that traced accounts made in the 24 hours before the money arrived. The page draws them grey.
- linked_accounts(p_accounts): accounts that share a device, phone or IP, with what they share. Ignore anything shared by more than 20 accounts (GROUP BY ... HAVING).

4. CASES (db/05_cases.sql). Each function writes an audit entry.
- Two investigators: Inspector Kavya and Analyst Rohan.
- open_case(p_alert_id, p_investigator_id): runs the trace and fills case_account.
- add_note(...) and record_decision(p_case_id, p_account_id, p_investigator_id, p_type, p_amount, p_reason). HOLD_AMOUNT adds to held_amount: by default the traced amount, never more than the balance, so an innocent person can still use the rest of their money. The reason is required.
- These functions run with the owner's rights, so row-level security does not protect them. add_note and record_decision must check that the case belongs to the investigator in app.investigator_id, and refuse if not.
- After the sample data is loaded, run detect() once over everything to store the older alerts, and open two cases for Rohan from planted rings (close one). Row-level security then has something to hide from Kavya.

5. AUDIT CHAIN (db/06_audit.sql)
- audit_hash(...) = SHA-256 of the previous hash plus this entry's contents, with the time written in UTC in a fixed format. Use PostgreSQL's own sha256().
- audit_append(...) takes an advisory lock, so entries go in one at a time.
- verify_audit_chain() recomputes every hash with LAG and returns the first broken log_id, or NULL.

6. SECURITY (db/07_security.sql)
- fraud_app is the login the web app uses. It may EXECUTE our functions and SELECT what the page shows, but cannot write to any table or read eval. fraud_auditor can read everything and change nothing.
- Functions that change data are SECURITY DEFINER with a fixed search_path.
- Row-level security on fraud_case, case_account, case_note and decision. The policy own_cases compares investigator_id with NULLIF(current_setting('app.investigator_id', true), '')::bigint.
- GRANT fraud_auditor TO fraud_app WITH INHERIT FALSE, SET TRUE. Without this, the app inherits the auditor's right to see every case, and Rohan can read Kavya's.
- View v_account_masked shows XXXXXX and the last 4 digits.

7. THE THEFT (scripts/theft.py)
- new_run() creates a fresh set of people and 60 days of their history, with app.setup_mode on: Ravi (old account, ₹2,50,000, last salary at least a week ago), M1 to M6 (opened 2-6 days ago), Asha (4-year-old account, 11 months of the same salary split to the same people), a shop, and an earlier payee. M2 and M4 share a device. M3's customer and M6's customer share a phone. Account numbers are 4028 + run number (4 digits) + role number (2 digits). Nothing is ever deleted, because the ledger is append-only: a new demo is a new run.
- The clock: the theft starts 55 minutes before new_run() is called. About 3 hours before the theft, M3 receives ₹40,000 and 8 minutes later sends ₹30,000 to the earlier payee (still setup, no alerts). Then, with detection on, Asha's salary of the day: ₹1,20,000 in, and ₹30,000, ₹20,000 and ₹50,000 out within half an hour.
- step(n), each payment in its own transaction:
  1 Theft: Ravi to M1 ₹2,00,000 at minute 0.
  2 Split: M1 to M2 ₹70,000, M3 ₹65,000, M4 ₹60,000 at minutes 6, 8, 10.
  3 Collect: M2 ₹69,000, M3 ₹64,000, M4 ₹59,000 to M5 at minutes 29, 32, 38.
  4 Trace: open a case from M1's alert whose txn is the theft, for Inspector Kavya.
  5 Hold: HOLD_AMOUNT of ₹1,92,000 at M5.
  6 ATM: four withdrawals of ₹48,000 from M5. Each must be refused. Report the refusal, don't crash.
- finished_run() plays the same theft to the end with no hold, so the four withdrawals go through. The Recursive trace page uses it to show the money reaching the ATM.

8. CHECK (scripts/check_2.py)
- After step 3: M1 has 85, M2 to M4 have 60, M5 has 25, Asha has 35 (MEDIUM) and Ravi has at most 15 (LOW).
- The trace goes Ravi, M1, then M2, M3 and M4, then M5, with ₹1,92,000 reaching M5. The earlier ₹30,000 is excluded. In finished_run(), exactly ₹1,92,000 reaches CASH_OUT at hop 4.
- linked_accounts finds the M2-M4 device and M6's phone.
- After the hold, all four withdrawals are refused.
- run_rule('X''; DROP TABLE txn; --', NULL, now()) fails with "unknown rule" and txn is untouched.
- Changing one audit row as the owner makes verify_audit_chain() return that row. Put it back afterwards.
- Rohan sees none of Kavya's cases and cannot add a note or a decision to them. The auditor sees all. fraud_app cannot UPDATE audit_log.
- Median time per payment with detection, measured over 200 payments.

Update docs/EXPLAIN.md and CLAUDE.md. Show me the check output and stop.
```

---

## Prompt 3: MongoDB and the API

```text
Read CLAUDE.md, then PROMPTS.md. This is Prompt 3 of 5. Run check_1.py and check_2.py first and fix anything that fails.

1. MONGODB (scripts/events.py)
- PostgreSQL is the only place for money, alerts and cases. MongoDB holds login events, because every event type has different fields.
- Collection login_events: account_id, ts and type are always there (LOGIN, PIN_RESET, PAYEE_ADDED or SIM_CHANGED). device (the fingerprint) and ip are usually there. Each type adds its own fields, e.g. PAYEE_ADDED has payee {name, bank} and SIM_CHANGED has old_sim and new_sim. Add a $jsonSchema validator for the three required fields, and indexes on {account_id: 1, ts: -1} and {device: 1}.
- Create events from the rows already in account_device and account_ip, so both databases tell the same story. Each account-device pair gets an event at its first_seen, one at its last_seen and a few between. A new run adds events for its own accounts, including the device that M2 and M4 share.
- sync(): an aggregation groups events by account and device with $min and $max of ts, and the result goes into account_device with INSERT ... ON CONFLICT DO UPDATE using LEAST and GREATEST. Running it twice changes nothing. MongoDB dates have no microseconds, so compare times to the millisecond.
- shared_devices(accounts): $match these accounts and device exists, $group by device with $addToSet of account_id, keep groups with two or more accounts.
- If MongoDB is not running, everything else must still work.

2. THE API (app/main.py, FastAPI, plain def functions, psycopg ConnectionPool)
- Log in as fraud_app. Only the endpoints under /api/lab that break things on purpose use the owner login, and a comment says so.
- Every request reads the header X-User (kavya, rohan or auditor), then runs set_config('app.investigator_id', ..., true) in the same transaction, and SET LOCAL ROLE fraud_auditor for the auditor.
- One small helper runs every statement and remembers its exact text with the values filled in (psycopg.ClientCursor(conn).mogrify) and its time. EVERY answer includes sql and ms, so the page can show what really ran. When the statement calls one of our functions, add the function's own source from pg_proc.prosrc under it.
- Show accounts as Ravi, M1 to M6, Asha and masked numbers, never full account numbers.

Endpoints:
  GET  /api/status                 number of accounts and payments, rows in v_balance_check (leaving out RACE- accounts), audit chain ok or not, MongoDB on or off
  GET  /api/schema                 the 19 tables from the catalog: columns, types, keys, foreign keys, comment, and the CREATE TABLE text from db/01_tables.sql
  POST /api/theft/new              new_run()
  POST /api/theft/{step}           steps 1 to 6: payments, alerts with score and severity, trail by hop, excluded payments, links, held amount, refusals
  GET  /api/theft                  the same for the current run, so a page reload loses nothing
  GET  /api/stream                 Server-Sent Events: a plain generator with its own connection that LISTENs on fraud_alerts
  POST /api/lab/break/{kind}       negative, self, ghost, unbalanced, delete: really try it, then return PostgreSQL's own error text and what stopped it
  POST /api/lab/transfer {crash}   ₹5,000 from a demo account to a demo shop, both made for this page so the theft is not affected. crash: do the first steps on a separate connection, insert the debit, end that connection with pg_terminate_backend, then show that nothing was saved
  POST /api/lab/race/{mode}        none, lock, ser: scripts/race.py
  POST /api/lab/pay {key, amount}  the same key again returns the same payment
  GET  /api/lab/detect/{name}      M1, M5 or Asha: each payment with the running total from the window function, the rules that fired, the score, in the current run. Say so if the theft has not reached step 3 yet
  GET  /api/lab/trace/{round}?time_rule=true    the trail of finished_run() up to that round. time_rule=false leaves out the "after it arrived" condition, to show the wrong answer
  GET  /api/lab/rules   POST /api/lab/rule {code}
  POST /api/lab/index/{on|off}     EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) of one account's payments. off: BEGIN, DROP INDEX txn_from_time, EXPLAIN, ROLLBACK, so the index comes straight back. Return the plan type PostgreSQL chose, blocks read, blocks in the table and the time
  GET  /api/cases                  SELECT * FROM fraud_case as that user, with no WHERE clause, and beside it how many cases exist in total
  GET  /api/audit   GET /api/audit/verify   POST /api/lab/tamper   POST /api/lab/untamper
  GET  /api/lab/events   GET /api/lab/shared-devices
  GET  /api/results                the files in docs/results, or empty

3. CHECK (scripts/check_3.py)
- Calls every endpoint. Each answer has sql and ms. The five break attempts are refused. After a crash, balances and row counts are unchanged. After index off, the index still exists. Tamper is detected and untamper repairs it. Kavya, Rohan and the auditor get different cases from the same request.
- Rebuild test: save account_device, empty it, run sync(), and get the same rows back. With MongoDB stopped, a payment still posts and still raises alerts.

Update docs/EXPLAIN.md and CLAUDE.md. Show me the check output and stop.
```

---

## Prompt 4: the web page

```text
Read CLAUDE.md, then PROMPTS.md. This is Prompt 4 of 5. Run the three check scripts first and fix anything that fails.

design/reference.html is the finished design, with sample data. Read all of it and open it in a browser before you write anything. Your job is to make the same page real. Do not redesign it. If a design skill or plugin is installed, use it only to check contrast, spacing and keyboard use. The reference decides the look.

1. BUILD IT (plain files in app/static, no framework, no build step)
- index.html; style.css; content.js (the words: stops, notes, viva questions, presentation steps); demos.js (the 13 demos and the money map); app.js (helpers, api, pages, present mode).
- Keep the metro map, colours, type, wording, layout, the highlighted SQL lines and the keyboard keys exactly. Red is always the stolen money. Each syllabus line keeps its own colour on its pages, buttons and SQL board. Light theme only, because it reads best on a projector.
- Replace the api object with fetch() calls to our API and send X-User from the "Logged in as" menu. Then delete every sample array (keep only the positions of boxes and stops). Nothing on the page may be made up: the ER page draws the tables from /api/schema, errors are PostgreSQL's own text, and the race, trace, scores, hashes and block counts come from the database.
- The SQL board shows the exact statement that just ran and its time in ms, where the reference says "sample".
- Theft page: going forward runs the missing steps in order. Going back only shows that earlier moment again, because posted payments are never undone. An alert that arrives through /api/stream pops up as a small red notice and the stop on the map shows its new score. "Start again" makes a new run.
- Detection rules stop: if the theft has not reached step 3, say so and offer a button that runs it that far.
- Indexes stop: the lit squares show the real share of blocks that were read, and the text shows the plan PostgreSQL really chose.
- Results page: only numbers from /api/results. Until then, keep the "Nothing measured yet" message.

2. PRESENTING
- "Present" runs the 12 steps without my notes. "Practise with notes" shows the words to say. Remember the choice. Right arrow or Page Down goes on, left arrow or Page Up goes back, Escape ends, so a clicker works.
- Going back or reloading in the middle must not break the demo.

3. IT MUST NOT FAIL ON DEMO DAY
- No internet needed: save the fonts in app/static/fonts. Download the latin and latin-ext .woff2 files of Overpass (400, 600, 700, 800) and Overpass Mono (400, 600) from https://cdn.jsdelivr.net/npm/@fontsource/overpass@6.0.0/files/ and https://cdn.jsdelivr.net/npm/@fontsource/overpass-mono@6.0.0/files/ (for example overpass-latin-400-normal.woff2). The ₹ sign is only in the latin-ext files, so use both with unicode-range.
- scripts/start.py: checks PostgreSQL and MongoDB, creates and loads the database if it is empty, makes a new run, starts the server on 127.0.0.1 and opens the page. One command.
- If PostgreSQL or MongoDB is off, say so on the page in plain words with the command that starts it. Never show a blank page or a raw stack trace.

4. CHECK
- If you can control a browser (Playwright, or a browser tool), open every page at 1366x768 and 1920x1080, press every button, walk through all 12 steps with the arrow keys, look at the screenshots next to the reference, and fix what differs. No script errors, no sideways scrolling, no overlapping text.
- Search the code for "sample" and for typed-in results. There must be none left.
- Then give me a list of 15 things to click myself, with what I should see.

Update docs/EXPLAIN.md, README.md and CLAUDE.md, and stop.
```

---

## Prompt 5: measure it and get ready

```text
Read CLAUDE.md, then PROMPTS.md. This is Prompt 5 of 5. Run all check scripts first and fix anything that fails.

1. A FAIR TEST (scripts/evaluate.py)
- The planted rings behave exactly as my rules expect, so a good score on them proves little. Add --ring-type to generate_data.py: standard (today's behaviour), slow (each mule waits 2-6 hours), old_accounts (opened 60-300 days ago, no activity before), small_cashout (ATM withdrawals of ₹15,000-40,000), no_shared_ids, and all (everything together).
- First use standard rings with seed 42 to find which ring accounts stay below HIGH, and why.
- Then improve the rules, once: widen PASS_THROUGH from 60 minutes to 24 hours, and add PAID_BY_HIGH [25]. An account gets PAID_BY_HIGH only if its own rules already give it 35 points and an account that is HIGH paid it >= ₹20,000 in the 24 hours before its latest hit, after that payer's own first hit. For the whole dataset, work it out with WITH RECURSIVE and UNION, so it stops when nothing new is found. For live payments, the trigger checks the payer's latest alert. It needs the other scores first, so it is its own function, not part of run_rule.
- Compare the first rules with the improved rules on seeds 101 to 105 at medium size, for every ring type: precision, recall at HIGH, recall at MEDIUM or above, innocent accounts flagged. After you have seen these results, don't change the rules again. Report the ring types that still beat them.
- Run the full dataset once with both rule sets, and measure how much of each ring trace_funds reaches.

2. SPEED (scripts/explain_study.py)
- On the full dataset: the trace of one theft and the check of one payment, with and without the indexes. EXPLAIN (ANALYZE, BUFFERS) the query inside the function, three times each, and keep the middle time. Also the median time to post a payment with detection.

3. RESULTS
- Write docs/results/*.json and a readable results.md with the dataset size, the date and my laptop's processor. The Results page fills from these files.
- docs/REPORT_NUMBERS.md: a table of old and new. My report and lab record were written from an earlier version, so list every old number below beside the new one, and mark what I must change: 2,086 accounts and 58,574 transactions in the demo set; 1.46 million transactions, 40 rings and 193 ring accounts in the benchmark; precision 1.000, recall 0.824, F1 0.903; trace 1,454 ms to 0.18 ms (8,078 times faster); 2.46 ms per payment; ₹9,600-9,700 created without a lock; 14 checks; five rules; the results of my nine lab queries.

4. READY FOR THE DEMO
- docs/DEMO.md: the 12 steps with what to click, what to say and which concept it shows. Then a 3-minute version. Then what to do if something fails (page does not load, MongoDB is off, wrong step).
- docs/EXPLAIN.md: check that every concept on the map is there, with the file and line to open if they ask to see the code.
- After changing the rules, correct every word on the page and in the docs that is no longer true (60 minutes becomes 24 hours, five rules become six), run all check scripts again and fix what the change broke: M1 to M4 stay HIGH, Asha stays MEDIUM, Ravi stays at most LOW.
- A final list for demo morning: start the services, run scripts/start.py, click through once, turn Wi-Fi off and click through again.
```

---

## Viva coach (use it after every prompt)

```text
Act as my DBMS lab examiner for FraudTrace. Topic: [the stop you want, for example Recursive trace]. Don't change any files.
1. Explain it to me first in simple words, using Ravi, M1 and our own tables: which problem it solves, how it works, and what the important lines of our SQL do.
2. Ask me 5 questions, one at a time, from easy to hard. Wait for my answer. Tell me what was right, what was missing, and a better answer in two sentences.
3. Then ask me to change something small in the SQL, as an examiner might, and check my answer.
4. End with the 3 things I should revise.
```

---

## What changes in your report and lab record

- **Same as before:** the 19 tables, ER diagram, normalisation table, and the names `post_transfer`, `trace_funds`, `v_balance_check`, `v_account_masked` and `verify_audit_chain`.
- **New numbers:** a new build gives new measurements. `docs/REPORT_NUMBERS.md` from Prompt 5 lists every number to update.
- **MongoDB is new:** add it to the tools, add a login events data store to the DFD, and use the MongoDB queries for the NoSQL part of Component 4.
- **Six rules in place of five** after Prompt 5, and a second results table for the harder rings.
- **Component 6 viva answer:** it says no query filters on the JSON evidence, but Component 4 does exactly that. Say this instead: "It is a deliberate exception. Each rule has different evidence, so each alert keeps it as one document. Keys, joins and rules use only ordinary columns."
