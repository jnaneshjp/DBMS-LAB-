"""Prepares a new laptop, once. It needs only Python 3.11 or newer and Docker Desktop.

  py scripts\\install.py
It is safe to run again: it keeps your .env and your data, and repairs what is missing.
"""
import re
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
VENV = ROOT / "venv"
PYTHON = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], cwd=ROOT, **kw)


def quiet(*args, **kw):
    return run(*args, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def must(step, *args):
    print(step, flush=True)
    if run(*args).returncode:
        sys.exit(f"\nThis step failed: {step}\nRead the message above, fix it and run this script again.")


def settings():
    lines = ENV.read_text(encoding="utf-8-sig").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def put(name, value):
    """Changes one line of .env, or adds it."""
    text = ENV.read_text(encoding="utf-8-sig")
    new, n = re.subn(rf"^{name}=.*$", lambda _: f"{name}={value}", text, flags=re.M)
    ENV.write_text(new if n else text.rstrip("\n") + f"\n{name}={value}\n", encoding="utf-8")


def check_tools():
    if sys.version_info < (3, 11):
        sys.exit(f"This is Python {sys.version.split()[0]}. Install Python 3.11 or newer from python.org, then try again.")
    try:
        ok = quiet("docker", "info").returncode == 0
    except FileNotFoundError:
        sys.exit("Docker is not installed. Install Docker Desktop, restart the laptop, open Docker Desktop and try again.")
    if not ok:
        sys.exit("Docker is not running. Open Docker Desktop, wait until it says it is running, and try again.")


def make_env():
    """Creates .env with random passwords. They stay on this laptop."""
    if not ENV.exists():
        ENV.write_text((ROOT / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
        print("Created .env")
    for name in ("PG_OWNER_PASSWORD", "PG_APP_PASSWORD"):
        if not settings().get(name, "").strip():
            put(name, secrets.token_hex(16))


def busy(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def free_port(container, name, default):
    """Another PostgreSQL or MongoDB may already use the port. Then we take the next free one."""
    port = int(settings().get(name) or default)
    if quiet("docker", "inspect", "-f", "{{.State.Running}}", container).stdout.strip() == "true":
        return port
    first = port
    while busy(port):
        port += 1
    if port != first:
        print(f"Port {first} is used by another program, so {container} gets port {port}.")
        put(name, port)
    return port


def psql(query, db="postgres"):
    """Runs SQL inside the container, where the owner needs no password. The SQL goes in through stdin."""
    e = settings()
    return quiet("docker", "exec", "-i", "fraudtrace-postgres", "psql", "-U", e["PG_OWNER_USER"], "-d", db,
                 "-qAt", "-v", "ON_ERROR_STOP=1", input=query)


def wait_for_postgres():
    for _ in range(90):
        if quiet("docker", "exec", "fraudtrace-postgres", "pg_isready", "-h", "127.0.0.1").returncode == 0:
            return
        time.sleep(1)
    sys.exit("PostgreSQL did not start. Read its messages with: docker logs fraudtrace-postgres")


def same_passwords():
    """An older database keeps its older password. This makes both logins match .env again."""
    e = settings()
    for user, pw in ((e["PG_OWNER_USER"], e["PG_OWNER_PASSWORD"]), (e["PG_APP_USER"], e["PG_APP_PASSWORD"])):
        name, text = user.replace('"', '""'), pw.replace("'", "''")
        if psql(f"SELECT 1 FROM pg_roles WHERE rolname = '{user}'").stdout.strip() == "1":
            r = psql(f"ALTER ROLE \"{name}\" PASSWORD '{text}'")
            if r.returncode:
                sys.exit(f"Could not set the password of {user}.")


def main():
    check_tools()
    make_env()
    free_port("fraudtrace-postgres", "PG_PORT", 5432)
    mongo = free_port("fraudtrace-mongo", "MONGO_PORT", 27017)
    put("MONGO_URL", f"mongodb://127.0.0.1:{mongo}")
    if not PYTHON.exists() or quiet(PYTHON, "--version").returncode:
        must("Making the Python environment", sys.executable, "-m", "venv", "--clear", VENV)
    must("Installing the Python packages", PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt")
    must("Starting PostgreSQL and MongoDB. The first time downloads them, so it can take some minutes",
         "docker", "compose", "up", "-d")
    wait_for_postgres()
    same_passwords()
    db = settings()["PG_DATABASE"]
    if psql("SELECT to_regclass('public.txn') IS NOT NULL", db).stdout.strip() != "t":
        must("Creating the tables and the sample data", PYTHON, "scripts/setup_db.py")
    elif psql("SELECT EXISTS (SELECT 1 FROM alert)", db).stdout.strip() != "t":
        must("An earlier setup stopped halfway, so I am building it again", PYTHON, "scripts/setup_db.py", "--reset")
    else:
        print("The database is already filled, so I keep it.")
    print("\nEverything is ready. Start the project with:\n  venv\\Scripts\\python scripts\\start.py")


if __name__ == "__main__":
    main()
