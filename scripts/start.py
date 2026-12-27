"""One command for demo day: checks the databases, prepares a new theft, starts the server and opens the page.

  venv\\Scripts\\python scripts\\start.py
"""
import subprocess
import sys
import threading
import time
import webbrowser

import psycopg
import uvicorn

import events
import theft
from common import ROOT, connect

URL = "http://127.0.0.1:8000"


def postgres_is_on():
    try:
        connect(db="postgres").close()
        return True
    except psycopg.OperationalError:
        return False


def wait_for(check, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(1)
    return check()


def start_databases():
    if postgres_is_on() and events.is_on():
        return
    print("A database is off. Starting both with: docker compose up -d")
    try:
        done = subprocess.run(["docker", "compose", "up", "-d"], cwd=ROOT, capture_output=True, text=True)
        if done.returncode:
            print("Docker did not start them. Open Docker Desktop, wait until it says it is running, and try again.")
            return
    except FileNotFoundError:
        print("Docker is not installed. Start PostgreSQL and MongoDB as Windows services.")
        return
    wait_for(postgres_is_on)
    wait_for(events.is_on)


def prepare():
    with connect(db="postgres", autocommit=True) as c:
        exists = c.execute("SELECT 1 FROM pg_database WHERE datname = 'fraudtrace'").fetchone()
    if exists:
        with connect() as c:
            exists = c.execute("SELECT to_regclass('public.txn')").fetchone()[0]
    if not exists:
        print("The database is empty, so I am creating it.")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "setup_db.py")], check=True)
    if events.is_on():
        with connect(autocommit=True) as c:
            events.add_missing(c)
    with connect("app", autocommit=True) as c:
        theft.finished_run(c)
        print(f"Theft number {theft.new_run(c)} is ready.")


def main():
    start_databases()
    if postgres_is_on():
        prepare()
        print("PostgreSQL is on. MongoDB is " + ("on." if events.is_on() else "off: only the MongoDB stop is missing."))
    else:
        print("PostgreSQL is off. The page will open and tell you how to start it.")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, (URL,)).start()
    print(f"Open {URL}. Press Ctrl+C here to stop.")
    sys.path.insert(0, str(ROOT / "app"))
    uvicorn.run("main:app", host="127.0.0.1", port=8000, log_level="warning", timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
