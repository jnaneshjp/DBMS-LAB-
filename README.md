# FraudTrace

A DBMS lab project: a simulated bank that catches a theft, follows the money with one recursive query, holds it and proves nobody changed the records. All data is synthetic.

## Setup (once)

1. Install Docker Desktop and Python 3.11 or newer, and start Docker Desktop.
2. Copy `.env.example` to `.env` and type a password of your own after `PG_OWNER_PASSWORD=` and `PG_APP_PASSWORD=`.
3. In this folder:

```powershell
docker compose up -d
py -3.12 -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python scripts\setup_db.py
```

If PostgreSQL 16 and MongoDB are installed on Windows, skip Docker and put their addresses in `.env`.

## Run

For the demo, one command starts everything and opens http://127.0.0.1:8000:

```powershell
venv\Scripts\python scripts\start.py
```

The page needs no internet. `docs/CLICK_LIST.md` lists 15 things to try.

| Command | What it does |
|---|---|
| `venv\Scripts\python scripts\check_1.py` | Checks the tables, payments and the race |
| `venv\Scripts\python scripts\check_2.py` | Checks detection, tracing, holds, audit and security |
| `venv\Scripts\python scripts\check_3.py` | Checks MongoDB and every API endpoint. It stops and starts MongoDB once |
| `venv\Scripts\python scripts\race.py` | Shows 100 withdrawals at the same time |
| `venv\Scripts\python scripts\setup_db.py --reset` | Deletes everything and builds it again |
| `venv\Scripts\python scripts\evaluate.py` | Compares the first and the improved rules on 30 test datasets |
| `venv\Scripts\python scripts\evaluate.py --full` | Builds one dataset of about a million payments and measures it |
| `venv\Scripts\python scripts\explain_study.py` | Measures the speed with and without indexes. Run the line above first |
| `venv\Scripts\python scripts\write_results.py` | Writes `docs/results/results.md` from the measured files |

## Read next

`docs/PRESENTATION_GUIDE.md` to present it, `docs/DEMO.md` for the demo, `docs/EXPLAIN.md` for the viva, `docs/results/results.md` for the results and `docs/REPORT_NUMBERS.md` for the numbers to change in the report.
