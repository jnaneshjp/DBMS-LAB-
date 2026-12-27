/* The words of the page: stops, notes, viva questions, theft steps and presentation steps. No results are typed here. */
const LINES = {purple: 'Design', green: 'Transactions', yellow: 'Queries', pink: 'Security and NoSQL'};
const STOPS = [
  {id: 'er-model', line: 'purple', name: 'ER model', cap: '19 tables', what: '15 entity sets and 4 many-to-many relationships become 19 tables.',
   say: 'Every entity in our ER diagram became a table. The four many-to-many relationships, like which account used which device, became tables of their own with both foreign keys as the primary key. Account sits in the middle, because payments, devices, alerts and cases all point to it.',
   q: 'Why is ledger_entry a weak entity?', a: 'It has no key of its own. It is identified by its payment’s txn_id plus an entry number, and it cannot exist without that payment.'},
  {id: 'normal-forms', line: 'purple', name: 'Normal forms', cap: 'every fact once', what: 'One messy sheet, cleaned in three steps, so every fact is stored once.',
   say: 'The sheet repeats the holder’s name for every case. In 2NF, each fact moves to the table whose key decides it. In 3NF we also removed severity, because it depends on the risk score and not on the key. The database works it out in a view.',
   q: 'Is your schema in BCNF?', a: 'Yes. In all 19 tables, every determinant is a candidate key. In alert, for example, alert_id decides every column, and severity is not stored.'},
  {id: 'constraints', line: 'purple', name: 'Constraints and triggers', short: 'Constraints', cap: 'keys, checks, triggers', what: 'The database refuses bad data, even if the app has a bug.',
   say: 'Here we try to break the data on purpose. CHECK and foreign keys stop wrong values at once. The balance rule needs both ledger rows, so it is a deferred trigger that runs at COMMIT.',
   q: 'Why is the balance check deferred?', a: 'The debit and the credit are two inserts. After the first one, the payment is always unbalanced, so the check has to wait until COMMIT.'},
  {id: 'acid-ledger', line: 'green', name: 'ACID and the ledger', cap: 'all or nothing', what: 'A payment happens completely or not at all.',
   say: 'One payment is one transaction: a debit, a credit and two balance updates. When we cut the power after the debit, PostgreSQL rolls everything back, so no money disappears.',
   q: 'How do you know the balances are right?', a: 'The ledger is the source of truth. The view v_balance_check compares each stored balance with credits minus debits, and it must return no rows.'},
  {id: 'concurrency', line: 'green', name: 'Concurrency', cap: '100 at the same time', what: '100 people withdraw ₹100 from a ₹1,000 account at the same moment.',
   say: 'With no lock, many requests read the same ₹1,000 before anyone updates it. That is a lost update, and the bank loses money. FOR UPDATE makes them queue for the row, so exactly 10 succeed.',
   q: 'Row lock or SERIALIZABLE?', a: 'Both are correct here. A row lock makes the others wait. SERIALIZABLE lets them run and cancels the ones that conflict, so the app has to retry when it gets error 40001.'},
  {id: 'safe-retries', line: 'green', name: 'Safe retries', cap: 'pay only once', what: 'Tap Pay five times on a bad network, and pay once.',
   say: 'The app sends a key with every payment. The key is a primary key, so only the first request can insert it. Every repeat gets the same payment number back.',
   q: 'What if two retries arrive at the same moment?', a: 'The second insert waits for the first transaction, because the key is unique. Then it finds the key and returns the payment that is already stored.'},
  {id: 'detection-rules', line: 'yellow', name: 'Detection rules', cap: 'window functions', what: 'A window function reads each payment together with the ones around it.',
   say: 'M1 received ₹2,00,000. The window function adds up what M1 sent over 24 hours, and it reaches 97.5 percent, so the pass-through rule fires. Asha also passes most of her salary on, but only one rule fires for her, so she stays at medium.',
   q: 'Why a window function and not GROUP BY?', a: 'GROUP BY turns the rows into one. A window function keeps every payment and puts the running total beside it, so we can see when the limit was crossed.'},
  {id: 'dynamic-sql', line: 'yellow', name: 'Dynamic SQL', cap: 'rules as data', what: 'Each rule is stored as text in a table and run when it is needed.',
   say: 'The SQL of every rule is a row in detection_rule. The function run_rule looks it up and executes it. The account ids and the date go in through USING, so nothing a user types becomes part of the SQL.',
   q: 'How do you prevent SQL injection here?', a: 'The user only picks a rule code, which is used to look up a row. Values are passed as parameters, never joined into the text, and only the owner can edit the rules.'},
  {id: 'indexes', line: 'yellow', name: 'Indexes', cap: 'fast lookups', what: 'Find one account’s payments without reading the whole table.',
   say: 'Without the index, PostgreSQL reads every block of the table. With a B-tree on account and time, it goes from the root to the right leaf and reads only a few blocks. The trace does this lookup at every hop.',
   q: 'Why is the account first in the index and the time second?', a: 'The query fixes one account and then asks for a range of times. With the account first, all the matching rows sit next to each other in the index.'},
  {id: 'recursive-trace', line: 'yellow', name: 'Recursive trace', cap: 'hop by hop', what: 'A query that uses its own result to find the next hop.',
   say: 'The first part finds the theft. The second part joins the result back to the payments table to find the next hop, and repeats until nothing new comes back. The time rule matters: M3 paid ₹30,000 before the stolen money arrived, so that payment is not on the trail.',
   q: 'What stops it from running forever?', a: 'Three things. It only follows later payments, it stops after 6 hops, and the CYCLE clause ends a path that comes back to an account it has already visited.'},
  {id: 'row-security', line: 'pink', name: 'Row-level security', cap: 'only your own cases', what: 'Same query, different user, different rows.',
   say: 'Kavya and Rohan run the same SELECT, with no WHERE clause, and each gets only their own cases. The policy is inside the database, so the web page cannot forget it. Account numbers come from a masked view.',
   q: 'Is this filter in your Python code?', a: 'No. Python only tells the database who is logged in. The row-level security policy adds the filter to every query on that table.'},
  {id: 'audit-chain', line: 'pink', name: 'Audit chain', cap: 'edits show up', what: 'Each entry stores the fingerprint of the entry before it.',
   say: 'Every entry has a SHA-256 hash of its own contents plus the previous hash. When we secretly change one old entry, its hash no longer matches, and the check names that exact entry.',
   q: 'Is this a blockchain?', a: 'It uses the same idea of linked hashes, but in one database. There is no network of computers and no consensus.'},
  {id: 'mongodb-events', line: 'pink', name: 'MongoDB events', cap: 'NoSQL documents', what: 'Login events have different shapes, so they are stored as documents.',
   say: 'A login, a new payee and a SIM change carry different details. In one SQL table, nearly half the cells would be empty. MongoDB keeps each event as its own document, and this aggregation finds one device used by two mule accounts.',
   q: 'Why not keep the money in MongoDB too?', a: 'Our ledger depends on foreign keys, constraints and joins between many tables, and PostgreSQL enforces all of them. The events only need to be stored fast and searched by account, device and time.'}
];

/* What the lab sheet asks for, and the stops that show it */
const LAB_SHEET = [
  ['ER model and relational schema', ['er-model']], ['Normalisation up to 3NF', ['normal-forms']], ['Integrity constraints and triggers', ['constraints']], ['Complex SQL queries', ['detection-rules', 'recursive-trace', 'indexes']], ['Transactions and concurrency', ['acid-ledger', 'concurrency', 'safe-retries']], ['Database programming with dynamic SQL', ['dynamic-sql']], ['Security', ['row-security', 'audit-chain']], ['SQL and NoSQL together', ['mongodb-events']], ['A recent technology', ['audit-chain']]
];

/* The theft page: button, name of the step, words to say */
const THEFT = [
  {b: 'Post the theft', s: 'Ready', say: 'Ravi has ₹2,50,000 in his account. M1 to M5 are accounts opened in the last week. Nothing has happened yet, and the ledger is balanced.'},
  {b: 'Let M1 split it', s: 'Theft', say: 'The theft is one payment, so it is one transaction: a debit for Ravi and a credit for M1. A trigger checks it at once, and M1 gets its first alert.'},
  {b: 'Collect it at M5', s: 'Split', say: 'M1 splits the money into three payments within ten minutes. Three rules have now fired for M1, so its score is 85 and it turns high.'},
  {b: 'Trace the money', s: 'Collect', say: 'The money comes together again at M5. M5 has only 25 points, because it has not moved the money yet. The rules alone would miss it.'},
  {b: 'Hold the money at M5', s: 'Trace', say: 'We open a case and run one recursive query. It follows the money hop by hop and reaches M5. The grey payment left M3 before the stolen money arrived, so the time rule leaves it out.'},
  {b: 'Let the thief try the ATM', s: 'Hold', say: 'We hold only the ₹1,92,000 that we traced. The account is not frozen, so an innocent person would still be able to use the rest of their money.'},
  {b: 'Start again', s: 'ATM', say: 'The thief tries the ATM four times, and the database refuses all four. The money is still in the bank and can go back to Ravi.'}
];

/* A worked example for the Normal forms stop. It is a teaching sheet, not bank data, and the page says so.
   real = the table or view of our database that solves the problem. */
const FORMS = [
  {t: 'Messy sheet', n: 'One cell holds two phone numbers, and M1’s holder is written in two rows.', k: [['case_sheet', ['case', 'account', 'holder', 'phones', 'role', 'investigator', 'risk score', 'severity'], [[1, 'M1', 'Arjun', '<mark>98450 11, 97311 40</mark>', 'Mule', 'Kavya', 85, 'HIGH'], [1, 'M5', 'Neha', '96200 77', 'Cash-out', 'Kavya', 25, 'LOW'], [2, 'M1', 'Arjun', '<mark>98450 11, 97311 40</mark>', 'Mule', 'Rohan', 85, 'HIGH']]]]},
  {t: '1NF', n: 'Every cell now holds one value. Phone numbers are rows of their own table.', k: [['customer_phone', ['holder', 'phone'], [['Arjun', '98450 11'], ['Arjun', '97311 40'], ['Neha', '96200 77']]], ['case_sheet', ['case', 'account', 'holder', 'role', 'investigator', 'risk score', 'severity'], [[1, 'M1', '<mark>Arjun</mark>', 'Mule', '<mark>Kavya</mark>', 85, 'HIGH'], [1, 'M5', 'Neha', 'Cash-out', '<mark>Kavya</mark>', 25, 'LOW'], [2, 'M1', '<mark>Arjun</mark>', 'Mule', 'Rohan', 85, 'HIGH']]]]},
  {t: '2NF', n: 'The key was case + account. The holder needs only the account, and the investigator only the case, so each moves to its own table.', k: [['account', ['account', 'holder'], [['M1', 'Arjun'], ['M5', 'Neha']]], ['fraud_case', ['case', 'investigator'], [[1, 'Kavya'], [2, 'Rohan']]], ['case_account', ['case', 'account', 'role', 'risk score', 'severity'], [[1, 'M1', 'Mule', 85, '<mark>HIGH</mark>'], [1, 'M5', 'Cash-out', 25, '<mark>LOW</mark>'], [2, 'M1', 'Mule', 85, '<mark>HIGH</mark>']]]]},
  {t: '3NF', n: 'Severity depends on the risk score, not on the key. We stopped storing it, and a view works it out.', k: [['account', ['account', 'holder'], [['M1', 'Arjun'], ['M5', 'Neha']]], ['fraud_case', ['case', 'investigator'], [[1, 'Kavya'], [2, 'Rohan']]], ['case_account', ['case', 'account', 'role', 'risk score'], [[1, 'M1', 'Mule', 85], [1, 'M5', 'Cash-out', 25], [2, 'M1', 'Mule', 85]]]]}];

/* Names for the entries of the audit log */
const ACTIONS = {ALERT_RAISED: 'Alert raised', CASE_OPENED: 'Case opened', NOTE_ADDED: 'Note added', CASE_CLOSED: 'Case closed', DECISION_HOLD_AMOUNT: 'Money held', DECISION_FREEZE: 'Account frozen', DECISION_CLEAR: 'Account cleared', DECISION_ESCALATE: 'Case escalated', PAYMENT_REFUSED: 'Payment refused', DEMO_RUN_STARTED: 'New demo run', OLD_ALERTS_STORED: 'Old alerts stored'};

/* The 12 presentation steps: page, what to do there, words to say */
const SHOW = [
  ['map', null, 'This is FraudTrace. A thief takes ₹2,00,000 from Ravi and moves it through five mule accounts in under an hour. The red line is that theft. The coloured lines are the database ideas that catch it.'],
  ['er-model', a => a.pick('account'), 'We have 19 tables. Account is in the middle, because payments, devices, alerts and cases all point to it.'],
  ['normal-forms', a => a.show(3), 'We started from one messy sheet and normalised it, so every fact is stored once. Severity is not stored at all. A view works it out from the risk score.'],
  ['theft', a => a.step(3), 'Now the theft runs. Each payment is one transaction, and a trigger checks every payment as it posts. M1 already has a score of 85.'],
  ['detection-rules', a => a.show('M1'), 'This is why M1 was flagged. It sent 97.5 percent of the money on within ten minutes. A window function adds that up.'],
  ['theft', a => a.step(4), 'One recursive query follows the money to M5. M5 has only 25 points, so the rules alone would have missed it.'],
  ['theft', a => a.step(6), 'We hold only the traced amount. When the thief tries the ATM, the database refuses all four withdrawals.'],
  ['concurrency', a => a.both(), 'A bank also gets many requests at once. With no lock, 100 withdrawals create money from nowhere. With a row lock, exactly 10 succeed.'],
  ['row-security', a => a.show('rohan'), 'Kavya and Rohan run the same query, and each sees only their own cases. The database enforces that, not the web page.'],
  ['audit-chain', async a => { await a.tamper(true); await wait(900); await a.verify(); }, 'Every decision goes into a hash chain. When we change one old entry, the check names it at once.'],
  ['mongodb-events', a => a.find(), 'Login events have different shapes, so they live in MongoDB. This query finds one device used by two mule accounts.'],
  ['map', null, 'So one real problem covers design, transactions, queries, security and NoSQL. Which stop would you like to see again?']
];
