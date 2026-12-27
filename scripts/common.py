"""Small helpers shared by every script: settings, connections and PASS/FAIL lines."""
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / ".env").exists():
    sys.exit("There is no .env file yet. Run this first: py scripts\\install.py")
load_dotenv(ROOT / ".env")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # so Windows can print the rupee sign

DB = os.environ.get("PG_DATABASE", "fraudtrace")


def conninfo(user="owner", db=None):
    """Connection text for the owner (creates things) or the app (may only call functions)."""
    prefix = "PG_OWNER" if user == "owner" else "PG_APP"
    return psycopg.conninfo.make_conninfo(
        host=os.environ["PG_HOST"], port=os.environ["PG_PORT"], dbname=db or DB,
        user=os.environ[prefix + "_USER"], password=os.environ[prefix + "_PASSWORD"],
        connect_timeout=5, options="-c timezone=Asia/Kolkata")


def connect(user="owner", db=None, **kw):
    return psycopg.connect(conninfo(user, db), **kw)


class Checks:
    """Collects PASS and FAIL lines and sets the exit code."""
    def __init__(self):
        self.failed = 0

    def line(self, name, ok, detail=""):
        self.failed += not ok
        print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail != "" else ""), flush=True)

    def refused(self, name, conn, fn, expect):
        """PASS when fn raises a database error whose text or SQLSTATE contains expect."""
        try:
            with conn.transaction():
                fn()
            self.line(name, False, "it was allowed")
        except psycopg.Error as e:
            text = f"{e.sqlstate} {str(e).splitlines()[0]}"
            self.line(name, expect in text, text)

    def finish(self):
        print("\nAll checks passed." if not self.failed else f"\n{self.failed} check(s) FAILED.")
        sys.exit(1 if self.failed else 0)
