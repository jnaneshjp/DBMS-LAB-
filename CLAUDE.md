# FraudTrace

A simulated bank with synthetic data. ₹2,00,000 is stolen from Ravi and moves through mule accounts M1 to M5. PostgreSQL keeps the ledger, detects, traces, holds and logs. MongoDB keeps login events. The full plan is in `PROMPTS.md`.

## Rules for every prompt
- The database does the work: constraints, triggers, functions, views and policies in SQL. Python only calls them. No ORM.
- PostgreSQL 16, Python 3.11+ with psycopg 3.2 or newer and its ConnectionPool, FastAPI, and plain HTML, CSS and JavaScript. No async code: plain functions and threads.
- Scripts are Python files, so they run on Windows.
- Every SQL object starts with a comment of at most 3 lines: what it does, which DBMS concept it shows, and one sentence to say about it.
- `docs/EXPLAIN.md` grows with every prompt. For each concept: what it is, where it is, what to show, and one viva question with a two-sentence answer.
- Never invent a number. Results come only from running the code.
- Start each prompt with a short plan. Work in small steps, run each step and commit after it. Ask before pushing.
- End each prompt with at most 10 simple sentences on what was built and how to explain it.

## This laptop
- PostgreSQL 16 and MongoDB 8 run in Docker: `docker compose up -d`. The containers are `fraudtrace-postgres` and `fraudtrace-mongo`. Other containers belong to other projects, so leave them alone.
- Python 3.12 in `venv/`. Passwords are in `.env`, which is never committed and never printed.
- This folder has its own git repository. The user folder above it is a different one.

## Where things are
- `db/*.sql` runs in number order. `scripts/setup_db.py --reset` deletes and rebuilds the database.
- `scripts/theft.py` plays the story. Runs are numbered and never deleted.
- `app/main.py` is the API, `scripts/events.py` is MongoDB. Every answer has `sql` and `ms`.
- `fraud_app` may only call functions. Functions that write are SECURITY DEFINER (`db/08_security.sql`).
- `scripts/common.py` has the connections. `scripts/check_N.py` checks prompt N.
- `app/static` is the page. `design/reference.html` decides its look, so do not redesign it. No results may be typed into it.
- `scripts/start.py` is the one command for the demo.
- `scripts/evaluate.py` and `scripts/explain_study.py` measure in their own databases (`fraudtrace_eval_N`, `fraudtrace_full`). The rules are final: do not tune them to the results.
