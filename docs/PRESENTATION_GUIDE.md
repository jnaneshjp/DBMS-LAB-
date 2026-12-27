# FraudTrace: how to present it

Three parts: **1. the demo flow**, **2. the DBMS concepts**, **3. the questions they may ask**.
What to do if something breaks is in `DEMO.md`.

**The idea in one breath:** "A thief steals ₹2,00,000 and moves it through five accounts. Our database notices it, follows the money, holds it and proves that nobody changed the records."

**The one sentence to repeat:** "The database does the work. Python only calls it."

---

## Part 1: the demo flow (about 8 minutes)

**Before they come in**
1. Open Docker Desktop, then run `venv\Scripts\python scripts\start.py`.
2. Click through all the steps once.
3. Press **Hide my notes** if they can see your screen. Then press **Present**. The right arrow key goes on, the left goes back.

| Time | Stop | What they see | Say this |
|---|---|---|---|
| 0:00 | 1. Map | The theft as a red line | "₹2,00,000 is stolen from Ravi. The red line is the theft. The other lines are the DBMS concepts that catch it." |
| 0:30 | 2. ER model | 19 tables, `account` marked | "We have 19 tables. Account is in the middle, because payments, devices, alerts and cases all point to it." |
| 1:15 | 3. Normal forms | One messy sheet becomes clean tables | "Every fact is stored once. We don't store severity, because it depends on the risk score and not on the key." |
| 2:00 | 4. Theft, Collect | Payments and alerts | "Each payment is one transaction. A trigger checks it as it posts. M1 already has 85 points, so it is high." |
| 2:45 | 5. Detection rules | Bars passing the 80% limit | "M1 sent 97.5 percent of the money on. A window function adds that up and still keeps every row." |
| 3:30 | 6. Theft, Trace | The red line reaches M5 | "This is my favourite query. It uses its own result to find the next hop. M5 has only 25 points, so the rules alone would miss it. The trace finds it." |
| 4:30 | 7. Theft, ATM | Four refusals | "We hold only the ₹1,92,000 that we traced. The thief tries the ATM four times, and the database refuses all four." |
| 5:15 | 8. Concurrency | Money from nowhere, then exactly 10 | "100 people withdraw ₹100 from ₹1,000 at once. With no lock the bank loses money. With a row lock exactly 10 succeed." |
| 6:00 | 9. Row-level security | Rohan's own cases | "Kavya and Rohan run the same query and get different rows. The database decides, not the web page." |
| 6:30 | 10. Audit chain | The changed entry turns red | "I secretly change one old entry. The check names that exact entry." |
| 7:00 | 11. MongoDB | One device, two accounts | "Login events have different shapes, so they are documents. This query finds one device used by M2 and M4." |
| 7:30 | 12. Map | The whole map again | "One real problem covers design, transactions, queries, security and NoSQL. Which stop would you like to see again?" |

**The three moments to slow down for:** the trace reaching M5 (stop 6), the ATM refusals (stop 7), and the race (stop 8). Stop talking for two seconds and let them look.

**If you get only 3 minutes:** stops 1, 4, 6, 7, 8 and 10.

**How to present**
- For every stop say three things: the problem, the concept, the proof on the screen.
- Point at the marked lines in "What the database runs". That is the real SQL, with its real time.
- If you don't know an answer, say: "I would check it in the code", and open the file from Part 2.
- If you work in a team, one person clicks and the other talks. Swap after stop 6.

---

## Part 2: the DBMS concepts and where they are

| Concept | Where to show it | In our project | File |
|---|---|---|---|
| Entities, relationships, weak entities | ER model | 15 entity sets and 4 many-to-many relationships become 19 tables. `ledger_entry` and `case_note` are weak | `db/01_tables.sql` |
| Primary, foreign and composite keys | ER model | `account_device` has a key made of two foreign keys | `db/01_tables.sql:75` |
| 1NF, 2NF, 3NF, BCNF | Normal forms | Severity comes from a function, not a column | `db/01_tables.sql:278` |
| CHECK, UNIQUE, NOT NULL, foreign keys | Constraints | "balance_cannot_go_below_zero" and others with readable names | `db/01_tables.sql:68` |
| Triggers | Constraints | BEFORE: payments can't be edited. AFTER: check the rules. Deferred: debit equals credit at COMMIT | `db/02_payments.sql:16` |
| ACID, COMMIT, ROLLBACK | ACID and the ledger | A payment, two ledger lines and two balances happen together or not at all | `db/02_payments.sql:38` |
| Row locks, lost update, isolation levels | Concurrency | FOR UPDATE and SERIALIZABLE | `scripts/race.py:33` |
| Deadlock prevention | Say it at Concurrency | Every payment locks the lower account id first | `db/02_payments.sql:62` |
| Idempotency | Safe retries | The key is a primary key, so it goes in only once | `db/02_payments.sql:51` |
| Stored functions (PL/pgSQL) | Any SQL board | `post_transfer`, `open_case`, `record_decision` | `db/05_cases.sql:23` |
| Views | Detection rules | The risk score is worked out from the alerts when we ask | `db/03_detection.sql:115` |
| Window functions | Detection rules | Running total, average and count beside each payment | `app/main.py:493` |
| Dynamic SQL and SQL injection | Dynamic SQL | Six rules stored as rows. Values go in through USING | `db/03_detection.sql:84` |
| Recursive query, LATERAL join | Recursive trace | `trace_funds` follows the money hop by hop | `db/04_trace.sql:4` |
| B-tree index, EXPLAIN | Indexes | Index on account and time | `db/09_indexes.sql:3` |
| GRANT, roles, least privilege | Row-level security | The app can read and call our functions, but it can't write to a table | `db/08_security.sql:12` |
| Row-level security | Row-level security | A policy filters the cases for each investigator | `db/08_security.sql:46` |
| Hash chain (recent technology) | Audit chain | SHA-256 of the entry and the hash before it | `db/06_audit.sql:31` |
| NoSQL: documents, validator, aggregation | MongoDB events | $match, $group, $match finds a shared device | `scripts/events.py:114` |

### Queries you can type live

If they say "show me in SQL", open a terminal in the project folder:

```powershell
docker exec -it fraudtrace-postgres psql -U postgres -d fraudtrace
```

```sql
-- 1. Every balance agrees with the ledger. RACE rows may appear: the no-lock demo broke those on purpose.
SELECT * FROM v_balance_check;

-- 2. The rules are rows in a table.
SELECT rule_code, weight FROM detection_rule ORDER BY rule_id;

-- 3. The database refuses an edit. This error is what you want to see.
UPDATE txn SET amount = 1 WHERE txn_id = 1;

-- 4. The audit chain is intact. An empty answer means nothing was changed.
SELECT verify_audit_chain();

-- 5. The accounts with the highest risk.
SELECT * FROM v_account_risk ORDER BY risk_score DESC LIMIT 5;
```

Type `\q` to leave.

---

## Part 3: questions they may ask

### The project
1. **Is this real bank data?** No, all of it is generated by our script. That is also why we can measure the rules: we know which accounts are the thieves.
2. **What is new here?** Rules find suspicious accounts, but they miss M5. The recursive query follows the money itself, so it finds M5.
3. **Why not do this in Python?** Rules inside the database hold for every program that uses it. A bug in the app cannot skip them.
4. **Why PostgreSQL?** We need transactions, recursive queries, row-level security and triggers in one place.

### Design
5. **What is a weak entity?** It has no full key of its own. A ledger entry is number 1 or 2 inside a payment, so it needs the payment's id.
6. **Is it in BCNF?** Yes. In every table, whatever decides another column is a candidate key.
7. **You store the balance and the ledger. Isn't that repetition?** Yes, on purpose. Reading one number is fast, and `v_balance_check` proves that it agrees with the ledger.
8. **Why is the evidence JSON? Doesn't that break 1NF?** It is a deliberate exception, because each rule has different evidence. Keys, joins and rules use only ordinary columns.

### Transactions
9. **Explain ACID with your project.** Atomic: debit and credit happen together. Consistent: constraints refuse bad data. Isolated: row locks. Durable: committed payments survive a crash.
10. **What is a lost update?** Two withdrawals read the same balance, and the second write hides the first one.
11. **How do you avoid a deadlock?** Every payment locks the lower account id first, so two payments never wait for each other in a circle.
12. **Row lock or SERIALIZABLE?** Both give exactly 10. A lock makes others wait. SERIALIZABLE cancels the ones that conflict, so the app must try again.
13. **Which isolation level do you use?** PostgreSQL's default, READ COMMITTED, with row locks in `post_transfer`.
14. **Why a deferred trigger?** After the debit is inserted, the payment is always unbalanced. The check waits until COMMIT, when both lines are there.

### Queries
15. **Why a window function and not GROUP BY?** GROUP BY turns many rows into one. A window function keeps every row and puts the total beside it.
16. **How does the recursive query stop?** It follows only later payments, stops after 6 hops, and CYCLE ends a path that returns to an account.
17. **What if stolen money mixes with other money?** We share it out. If half of the money that leaves is stolen, half of each payment is marked as stolen. It is an estimate, not a proof.
18. **How do you stop SQL injection?** The user picks only a rule code, and we look it up. Values go in through USING and never become SQL text.
19. **Why not index every column?** Every index makes each insert slower and takes space. We index foreign keys and what we search by.
20. **How much does the index help?** On about 10.9 lakh payments, the trace took 1,102.8 ms without the indexes and 1.79 ms with them.

### Security
21. **Can the web app change a balance directly?** No. Its login has no right to write to any table. It can only call our functions. Only the lab demos that break something on purpose use the owner login.
22. **What does SECURITY DEFINER mean?** The function runs with its owner's rights. So the app can post a payment without having the right to write to the tables.
23. **Is the audit log a blockchain?** No. It uses linked hashes, but in one database with no network.
24. **Can the owner of the database cheat the chain?** Yes, by working out all later hashes again. A real bank would also keep the latest hash somewhere else.

### MongoDB
25. **Why MongoDB at all?** A login, a new payee and a SIM change have different fields. In one table, many cells would be empty.
26. **What if MongoDB is off?** Payments, alerts and the trace still work. Only the events page shows a message.

### Results
27. **How good are the rules?** On standard rings, the improved rules mark every mule account as high, and no innocent account. But those rings behave the way our rules expect.
28. **What beats your rules?** Slow moves, old accounts, small withdrawals and no shared device, all together. Then no thief reaches high, but all of them reach medium, so an investigator can still find them.
29. **Do innocent people get flagged?** Yes, at medium. Asha is our example: she passes her salary on. So medium means "look", and nothing is blocked by itself.
30. **What would you improve?** A real login, because now the page only says who the user is. Then the last hash stored outside the database, and better rules for old accounts.

### Small changes they may ask for
- **"Make the limit 90 percent."** Change `0.8` in the text of the PASS_THROUGH rule. It is a row in `detection_rule`, so no function changes.
- **"Follow only 3 hops."** `SELECT * FROM trace_funds(<payment id>, 3);` The number of hops is a parameter.
- **"Add a rule."** Insert one row with its SQL and its points. `detect` picks it up by itself.
- **"Show all cases to Rohan."** Change the policy in `db/08_security.sql`, not the web page.

**The five to learn by heart:** 2, 9, 10, 16 and 28.
