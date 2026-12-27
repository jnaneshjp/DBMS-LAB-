# FraudTrace

A DBMS lab project: a simulated bank that catches a theft, follows the money with one recursive query, holds it and proves nobody changed the records. All data is synthetic.

## Setup (once)

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [Python 3.11 or newer](https://www.python.org/downloads/). Restart the laptop if Docker asks for it.
2. Open Docker Desktop and wait until it says it is running.
3. Open PowerShell and run these lines one by one:

```powershell
git clone https://github.com/jnaneshjp/DBMS-LAB-.git
cd DBMS-LAB-
py scripts\install.py
```

`install.py` makes your own `.env` with random passwords, installs the Python packages, starts PostgreSQL and MongoDB in Docker, and creates the sample data. You can run it again at any time: it keeps your data.

No Git? Press Code, then Download ZIP on GitHub, unzip it, and open PowerShell in that folder.

## If something fails

| Message | What to do |
|---|---|
| `py` is not recognized | Use `python` in place of `py`. If that fails too, install Python again and tick "Add python.exe to PATH" |
| Docker is not running | Open Docker Desktop, wait until it is ready, and run the command again |
| Docker Desktop says WSL or virtualization is missing | Run `wsl --install` in PowerShell as administrator and restart. If it still fails, turn on virtualization in the BIOS |
| There is no .env file yet | Run `py scripts\install.py` |
| The database password is wrong | Run `py scripts\install.py` again. It repairs the password |
| Port 8000 is already in use | The project is already running in another window. Close that window first |

## Run

For the demo, one command starts everything and opens http://127.0.0.1:8000:

```powershell
venv\Scripts\python scripts\start.py
```

The page needs no internet. `docs/CLICK_LIST.md` lists 15 things to try.

| Command | What it does |
|---|---|
| `py scripts\install.py` | Prepares a new laptop, or repairs the setup |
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

`docs/PRESENTATION_GUIDE.md` to present it, `docs/DEMO.md` for the demo, `docs/EXPLAIN.md` for the viva, and `docs/results/results.md` for the results.
