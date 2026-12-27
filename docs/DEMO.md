# The demo

Press **Present** at the top right. Right arrow or Next goes on, left arrow goes back, Escape leaves. Each stop runs its own demo and shows your words. Press Hide my notes if the examiner can see the screen.

## The 12 steps

| # | Page | What to click if you do it by hand | Say this | Concept |
|---|---|---|---|---|
| 1 | Map | Nothing | A thief takes ₹2,00,000 from Ravi and moves it through five mule accounts. The red line is the theft, and the other lines are the database ideas that catch it. | The whole project |
| 2 | ER model | `account` | We have 19 tables. Payments, devices, alerts and cases all point to account. | ER model, foreign keys |
| 3 | Normal forms | 3NF | Every fact is stored once. Severity is not stored, because it depends on the risk score. | Normalisation |
| 4 | The theft | Collect | Each payment is one transaction, and a trigger checks it as it posts. M1 has 85. | Transactions, triggers |
| 5 | Detection rules | M1 | M1 sent 97.5 percent on within ten minutes. A window function adds that up. | Window functions |
| 6 | The theft | Trace | One recursive query follows the money to M5. M5 has only 25 points, so the rules alone would miss it. | WITH RECURSIVE |
| 7 | The theft | Hold, then ATM | We hold only the traced amount, and the database refuses all four withdrawals. | Row lock, holds |
| 8 | Concurrency | No lock, then Row lock | Without a lock, 100 withdrawals create money. With a row lock, exactly 10 succeed. | Lost update, FOR UPDATE |
| 9 | Row-level security | Analyst Rohan | The same query gives each person only their own cases. | RLS policies |
| 10 | Audit chain | Secretly change, then Verify | Change one old entry, and the check names it. | Hash chain |
| 11 | MongoDB events | Find shared devices | Events have different shapes, so they are documents. One query finds a device used by two mules. | Aggregation |
| 12 | Map | Nothing | One problem covers design, transactions, queries, security and NoSQL. Which stop would you like to see again? | Summary |

## The 3-minute version

1. **Map** (20 seconds): the story in two sentences.
2. **The theft, Collect** (40 seconds): payments, the trigger, and M1 at 85.
3. **The theft, Trace** (40 seconds): the recursive query, and why the rules alone miss M5.
4. **The theft, Hold and ATM** (30 seconds): four refusals.
5. **Concurrency** (30 seconds): no lock, then a row lock.
6. **Audit chain** (20 seconds): change one entry and verify.

## If something fails

| What you see | What to do |
|---|---|
| The page does not load | Open Docker Desktop and wait until it is running. Then run `venv\Scripts\python scripts\start.py` again. |
| "PostgreSQL is not answering" | Run `docker compose up -d` in the project folder, wait 10 seconds and reload the page. |
| MongoDB is off | Only the MongoDB page needs it. Run `docker compose up -d mongo`, or leave that stop out. The theft still works. |
| You are at the wrong step | Click the step you want at the top of the theft page. You can also go back in Present. |
| The story looks odd | Press Start again on the theft page. It makes a new run and deletes nothing. |
| The page reloads in Present | It comes back to the same stop. Press Next. |
| Nothing helps | Stop the program with Ctrl+C and run `venv\Scripts\python scripts\setup_db.py --reset`. This deletes the demo data and builds it again. Then run `start.py`. |

## The morning of the demo

1. Plug in the charger, start Docker Desktop and wait until it says it is running.
2. In the project folder run `docker compose up -d`.
3. Run `venv\Scripts\python scripts\start.py`.
4. Press Start again on the theft page, then click through all 12 steps once.
5. Turn Wi-Fi off and click through again. Everything runs on this laptop.
6. Open `docs/EXPLAIN.md`, `docs/results/results.md` and the `db` folder in your editor, for questions.
7. Do not run the check scripts just before the demo. `check_3.py` stops MongoDB for a moment.
