# 15 things to click

Start with `venv\Scripts\python scripts\start.py`.

| # | Click | You should see |
|---|---|---|
| 1 | Start the theft | The theft page, with no payments and no alerts |
| 2 | Post the theft | ₹2,00,000 from Ravi to M1, and a red notice for M1 with score 25 |
| 3 | Let M1 split it | Three more payments, and M1 at 85, HIGH |
| 4 | Collect it at M5 | Money at M5, but M5 has only 25, LOW |
| 5 | Trace the money | The red line grows hop by hop to M5. The earlier ₹30,000 stays grey |
| 6 | Hold the money at M5, then Let the thief try the ATM | "₹1,92,000 on hold", then "Refused" at the ATM |
| 7 | Ready, at the top | The first moment again. Nothing is undone in the database |
| 8 | ER model, then `case_account` | Its links light up and its real CREATE TABLE appears |
| 9 | Constraints, then all five Try buttons | Five refusals in PostgreSQL's own words |
| 10 | ACID, Send ₹5,000 and cut the power | Four steps crossed out, and the balances unchanged |
| 11 | Concurrency, No lock, then Row lock | Far more than 10 allowed and money from nowhere, then exactly 10 |
| 12 | Dynamic SQL, Try an SQL injection | "Refused: unknown rule" |
| 13 | Indexes, Without, then With the index | All squares yellow, then only the red ones |
| 14 | Row-level security, Kavya, Rohan, Auditor | Three different lists from the same query |
| 15 | Audit chain, Secretly change, then Verify | The changed entry turns red and is named |
