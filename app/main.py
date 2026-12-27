"""The FraudTrace API. Plain functions: each one asks the database and returns the answer with the SQL that ran.

The app logs in as fraud_app. Only the endpoints under /api/lab that break things on purpose use the owner login.
"""
import json
import re
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from textwrap import dedent

import psycopg
from fastapi import Body, FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool, PoolTimeout
from pymongo.errors import PyMongoError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import events  # noqa: E402
import race  # noqa: E402
import theft  # noqa: E402
from common import conninfo  # noqa: E402

app = FastAPI(title="FraudTrace")
pool = ConnectionPool(conninfo("app"), min_size=1, max_size=10, timeout=4, open=False,
                      kwargs={"autocommit": True}, check=ConnectionPool.check_connection)
# The owner login. Used only by lab endpoints that break something on purpose, or need the demo accounts.
owner_pool = ConnectionPool(conninfo("owner"), min_size=0, max_size=4, timeout=4, open=False,
                            kwargs={"autocommit": True}, check=ConnectionPool.check_connection)
DATA = ROOT / "data"
USERS = {"kavya": "1", "rohan": "2", "auditor": ""}
START_COMMAND = "docker compose up -d"


# ---------- the helper that runs every statement ----------
class Recorder:
    """Runs statements and remembers the exact text of each, with its values filled in, and its time."""

    def __init__(self, conn):
        self.conn, self.log = conn, []

    def execute(self, query, params=None):
        query = dedent(query).strip()
        text = psycopg.ClientCursor(self.conn).mogrify(query, params)
        start = time.perf_counter()
        try:
            return self.conn.execute(query, params)
        finally:
            self.log.append((text, (time.perf_counter() - start) * 1000))

    def transaction(self):
        return self.conn.transaction()

    def one(self, query, params=None):
        return self.execute(query, params).fetchone()[0]

    def dicts(self, query, params=None):
        cur = self.execute(query, params)
        names = [c.name for c in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def board(self, *words, source=(), after=""):
        """The statements that contain one of these words, and the source of the functions they call."""
        shown = [x for x in self.log if any(w in x[0] for w in words)] if words else self.log
        text = ";\n\n".join(t for t, _ in shown) + ";"
        for f in source:
            body = self.conn.execute("SELECT prosrc FROM pg_proc WHERE proname = %s", (f,)).fetchone()[0]
            text += f"\n\n-- inside {f}\n{body.strip()}"
        return {"sql": text + after, "ms": round(sum(ms for _, ms in shown), 2)}


@contextmanager
def session(user="kavya"):
    """One transaction as this person. The database, not Python, decides what they may see."""
    user = user if user in USERS else "kavya"
    with pool.connection() as conn, conn.transaction():
        rec = Recorder(conn)
        rec.execute("SELECT set_config('app.investigator_id', %s, true)", (USERS[user],))
        if user == "auditor":
            rec.execute("SET LOCAL ROLE fraud_auditor")
        yield rec


@contextmanager
def steps():
    """No surrounding transaction: every payment of the theft is a transaction of its own."""
    with pool.connection() as conn:
        yield Recorder(conn)


@contextmanager
def owner():
    """The owner login, only for the lab endpoints that break things on purpose."""
    with owner_pool.connection() as conn:
        yield Recorder(conn)


@app.on_event("startup")
def startup():
    pool.open(wait=False)
    owner_pool.open(wait=False)
    try:
        put_back()  # in case the server stopped while an audit entry was changed
    except (psycopg.Error, PoolTimeout):
        pass


@app.on_event("shutdown")
def shutdown():
    pool.close()
    owner_pool.close()


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
def postgres_off(request: Request, exc):
    return JSONResponse({"error": "PostgreSQL is not answering.", "fix": START_COMMAND, "off": "postgres",
                         "sql": "", "ms": 0}, 503)


@app.exception_handler(PyMongoError)
def mongo_off(request: Request, exc):
    return JSONResponse({"error": "MongoDB is not answering.", "fix": START_COMMAND, "off": "mongo",
                         "sql": "", "ms": 0}, 503)


@app.exception_handler(Exception)
def anything_else(request: Request, exc):
    return JSONResponse({"error": "Something went wrong. The server window shows the details.", "sql": "", "ms": 0}, 500)


# ---------- names ----------
def names(rec, ids):
    """account_id to a name in the story or a masked number, never the full number."""
    rows = rec.conn.execute("SELECT account_id, coalesce(label, masked_number) FROM v_account_masked WHERE account_id = ANY (%s)",
                            (list(set(ids)),)).fetchall()
    return dict(rows)


def clock(t):
    return t.strftime("%H:%M")


# ---------- status and schema ----------
@app.get("/api/status")
def status(x_user: str = Header("kavya")):
    with session(x_user) as r:
        accounts, payments = r.execute("SELECT (SELECT count(*) FROM account), (SELECT count(*) FROM txn)").fetchone()
        wrong = r.one("SELECT count(*) FROM v_balance_check WHERE account_number NOT LIKE 'RACE-%'")
        broken = r.one("SELECT verify_audit_chain()")
        return {"accounts": accounts, "payments": payments, "balance_errors": wrong, "audit_ok": broken is None,
                "mongodb": events.is_on(), **r.board("count(*)", "verify")}


def create_table_text(name):
    """The CREATE TABLE statement, with its comment, from db/01_tables.sql."""
    text = (ROOT / "db" / "01_tables.sql").read_text(encoding="utf-8")
    return re.search(rf"(?:^--[^\n]*\n)*^CREATE TABLE {name} \([\s\S]*?^\);", text, re.M).group(0)


@app.get("/api/schema")
def schema(x_user: str = Header("kavya")):
    with session(x_user) as r:
        rows = r.dicts("""
            SELECT c.relname AS table, obj_description(c.oid) AS comment, a.attname AS column,
                   format_type(a.atttypid, a.atttypmod) AS type,
                   EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conrelid = c.oid AND k.contype = 'p'
                           AND a.attnum = ANY (k.conkey)) AS pk,
                   EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conrelid = c.oid AND k.contype = 'u'
                           AND a.attnum = ANY (k.conkey)) AS uq,
                   (SELECT k.confrelid::regclass::text FROM pg_constraint k WHERE k.conrelid = c.oid
                    AND k.contype = 'f' AND a.attnum = ANY (k.conkey) LIMIT 1) AS fk
            FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r'
              AND a.attnum > 0 AND NOT a.attisdropped
            ORDER BY c.relname, a.attnum""")
        tables = {}
        for x in rows:
            t = tables.setdefault(x["table"], {"comment": x["comment"], "columns": [], "create": create_table_text(x["table"])})
            t["columns"].append({k: x[k] for k in ("column", "type", "pk", "uq", "fk")})
        for t in tables.values():
            key = [c for c in t["columns"] if c["pk"]]
            own = [c for c in key if not c["fk"]]
            # a key made only of foreign keys is a relationship; a key with one foreign key and a number is a weak entity
            t["kind"] = "link" if len(key) > 1 and not own else "weak" if len(key) > 1 else ""
        view = from_file("01_tables.sql", "CREATE FUNCTION severity", "\n$$;") + "\n$$;\n\n" + from_file("03_detection.sql", "CREATE VIEW v_alert")
        return {"tables": tables, "severity_view": view, **r.board("pg_class")}


# ---------- the theft ----------
def boards_file(run):
    return DATA / f"boards_{run}.json"


def boards(run):
    f = boards_file(run)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def keep_board(run, step, board):
    """Keeps the SQL of each step, so that going back or reloading shows what really ran."""
    DATA.mkdir(exist_ok=True)
    boards_file(run).write_text(json.dumps(boards(run) | {str(step): board}), encoding="utf-8")


def ages_of(r, run, who):
    """How many days old each account was at the moment of the theft."""
    return {who[i]: d for i, d in r.execute(
        "SELECT account_id, extract(day FROM %s - opened_at)::int FROM account WHERE account_id = ANY (%s)",
        (run["theft_at"], list(run["accounts"].values()))).fetchall()}


def theft_state(r):
    """Everything the theft page shows, read from the database."""
    run = theft.find_run(r)
    if not run:
        return {"run": None, "step": 0}
    a = run["accounts"]
    ids = list(a.values())
    who = names(r, ids + [theft.CASH_OUT])
    paid = r.dicts("""
        SELECT split_part(k.idem_key, '-', 2) AS edge, t.txn_id, t.from_account, t.to_account, t.amount,
               t.created_at, k.created_at AS posted_at
        FROM idempotency_key k JOIN txn t USING (txn_id) WHERE k.idem_key LIKE %s ORDER BY k.created_at""", (f"run{run['run']}-e%",))
    step_of = {e: p[0] for e, p in theft.PAYMENTS.items()}
    step = max([step_of[p["edge"]] for p in paid], default=0)
    # An alert belongs to the last payment that was posted before it was logged.
    alerts = r.dicts("""
        SELECT a.account_id, d.rule_code, d.rule_name, a.risk_score, severity(a.risk_score) AS severity, l.logged_at
        FROM alert a JOIN detection_rule d USING (rule_id)
        JOIN audit_log l ON l.action = 'ALERT_RAISED' AND l.entity_id = a.alert_id
        WHERE a.account_id = ANY (%s) ORDER BY a.alert_id""", (ids,))
    for x in alerts:
        before = [p for p in paid if p["posted_at"] <= x["logged_at"]]
        x["step"] = step_of[before[-1]["edge"]] if before else 0
    trail = excluded = links = []
    first = next((p["txn_id"] for p in paid if p["edge"] == "e1"), None)
    if first:
        trail = r.dicts("SELECT * FROM trace_funds(%s)", (first,))
        excluded = r.dicts("SELECT * FROM excluded_payments(%s)", (first,))
        links = r.dicts("SELECT * FROM linked_accounts(%s)", ([x["to_account"] for x in trail],))
    who |= names(r, [x["linked_account_id"] for x in links] + [x["to_account"] for x in excluded])
    with r.transaction():  # the theft page is always Inspector Kavya's case
        r.execute("SELECT set_config('app.investigator_id', '1', true)")
        case = r.execute("SELECT max(case_id) FROM case_account WHERE account_id = %s", (a["m5"],)).fetchone()[0]
    held = r.one("SELECT held_amount FROM account WHERE account_id = %s", (a["m5"],))
    refused = r.dicts("""SELECT (payload->>'amount')::numeric AS amount, payload->>'message' AS message
        FROM audit_log WHERE action = 'PAYMENT_REFUSED' AND entity_id = %s ORDER BY log_id""", (a["m5"],))
    step = 6 if refused else 5 if held else 4 if case else step
    flat = lambda x: {"from": who[x["from_account"]], "to": who[x["to_account"]], "amount": x["amount"],
                      "at": clock(x["created_at"]), "txn_id": x["txn_id"]}
    times = {t: clock(run["theft_at"] + theft.minutes(m)) for t, m in (("start", 0), ("atm", theft.ATM[0][1]))}
    ages = ages_of(r, run, who)
    return {"run": run["run"], "step": step, "times": times, "ages": ages,
            "payments": [flat(p) | {"edge": p["edge"], "step": step_of[p["edge"]]} for p in paid],
            "alerts": [{"account": who[x["account_id"]], "rule": x["rule_name"], "score": x["risk_score"],
                        "severity": x["severity"], "step": x["step"]} for x in alerts if who[x["account_id"]] != "Asha"],
            "trail": [flat(x) | {"hop": x["hop"], "stolen": x["stolen"]} for x in trail],
            "excluded": [flat(x) for x in excluded],
            "links": [{"account": who[x["account_id"]], "linked": who[x["linked_account_id"]], "type": x["link_type"]} for x in links],
            "case_id": case, "held": held, "refusals": refused, "boards": boards(run["run"])}


@app.get("/api/theft")
def get_theft():
    with steps() as r:
        state = theft_state(r)
        return state | r.board("trace_funds" if state["step"] else "DEMO_RUN_STARTED")


@app.post("/api/theft/new")
def new_theft():
    with steps() as r:
        run = theft.new_run(r)
        r.log.clear()
        r.execute("SELECT * FROM v_balance_check WHERE account_id = ANY (%s)", (list(theft.find_run(r)["accounts"].values()),))
        board = r.board("v_balance_check", after="\n-- no rows: every balance equals its ledger")
        keep_board(run, 0, board)
        return theft_state(r) | board


@app.post("/api/theft/{step}")
def theft_step(step: int):
    if not 1 <= step <= 6:
        return JSONResponse({"error": "Steps are 1 to 6.", "sql": "", "ms": 0}, 404)
    with steps() as r:
        run = theft.find_run(r)
        now = theft_state(r)["step"] if run else -1
        if step != now + 1:
            return JSONResponse({"error": f"The theft is at step {max(now, 0)}, so step {step} cannot run now.",
                                 "step": max(now, 0), "sql": "", "ms": 0}, 409)
        r.log.clear()
        theft.step(r, step, run)
        if step == 4:
            first = r.conn.execute("SELECT txn_id FROM idempotency_key WHERE idem_key = %s", (f"run{run['run']}-e1",)).fetchone()[0]
            r.execute("SELECT * FROM trace_funds(%s)", (first,))
        elif step < 4:
            r.execute("SELECT account_id, risk_score, severity\nFROM v_account_risk\nWHERE account_id = ANY (%s)",
                      (list(run["accounts"].values()),))
        board = r.board("post_transfer(", "open_case(", "record_decision(", "trace_funds(", "v_account_risk",
                        source=[{4: "trace_funds", 5: "record_decision"}.get(step, "post_transfer")])
        keep_board(run["run"], step, board)
        return theft_state(r) | board


@app.get("/api/stream")
def stream():
    """Server-Sent Events: one connection of its own that LISTENs for new alerts."""
    def listen():
        with psycopg.connect(conninfo("app"), autocommit=True) as conn:
            conn.execute("LISTEN fraud_alerts")
            yield "event: ready\ndata: {}\n\n"
            while True:
                for n in list(conn.notifies(timeout=2, stop_after=1)):  # a list, so the connection is free again
                    x = json.loads(n.payload)
                    x["account"] = names(Recorder(conn), [x["account_id"]]).get(x["account_id"], "an account")
                    x["severity"] = conn.execute("SELECT severity(%s)", (x["score"],)).fetchone()[0]
                    x["rule_name"] = conn.execute("SELECT rule_name FROM detection_rule WHERE rule_code = %s", (x["rule"],)).fetchone()[0]
                    yield f"data: {json.dumps(x)}\n\n"
                yield ": still here\n\n"  # also notices when the page was closed
    return StreamingResponse(listen(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


# ---------- lab: break the data ----------
def from_file(file, start, end=";"):
    """A piece of our own SQL files, to show the rule that stopped something."""
    text = (ROOT / "db" / file).read_text(encoding="utf-8")
    i = text.index(start)
    return text[i:text.index(end, i) + (len(end) if end == ";" else 0)].strip()


def lab_accounts(r):
    """A demo account and a demo shop of our own, so the theft is not affected. Created the first time."""
    rows = r.conn.execute("""SELECT account_id, balance FROM account
        WHERE account_number IN ('LAB-PAYER', 'LAB-SHOP') ORDER BY account_number""").fetchall()
    if not rows:
        with r.conn.transaction():
            for number, type_, amount in (("LAB-PAYER", "SAVINGS", 250000), ("LAB-SHOP", "CURRENT", 12000)):
                r.conn.execute("""WITH c AS (INSERT INTO customer (first_name, last_name, email)
                    VALUES ('Demo', %s, lower(%s) || '@example.in') RETURNING customer_id)
                    INSERT INTO account (account_number, customer_id, account_type) SELECT %s, customer_id, %s FROM c""",
                               (type_.title(), number, number, type_))
                r.conn.execute("""SELECT post_transfer(1, account_id, %s, 'DEPOSIT', 'NEFT')
                    FROM account WHERE account_number = %s""", (amount, number))
        return lab_accounts(r)
    if rows[0][1] < 10000:  # nearly empty after many demos
        r.conn.execute("SELECT post_transfer(1, %s, 250000, 'DEPOSIT', 'NEFT')", (rows[0][0],))
        return lab_accounts(r)
    return [x[0] for x in rows]


NEW_TXN = "INSERT INTO txn (from_account, to_account, amount, txn_type, channel)\nVALUES (%s, %s, %s, 'TRANSFER', 'UPI')"


@app.post("/api/lab/break/{kind}")
def break_it(kind: str):
    """Owner login: fraud_app is not even allowed to try these."""
    with owner() as r:
        payer, shop = lab_accounts(r)

        def unbalanced():
            t = r.one(NEW_TXN + "\nRETURNING txn_id", (payer, shop, 10000))
            r.execute("INSERT INTO ledger_entry VALUES\n  (%s, 1, %s, 'DEBIT', 10000)", (t, payer))
            r.execute("INSERT INTO ledger_entry VALUES\n  (%s, 2, %s, 'CREDIT', 9000)", (t, shop))

        tries = {
            "negative": (lambda: r.execute(NEW_TXN, (payer, shop, -500)), "CHECK constraint",
                         lambda: from_file("01_tables.sql", "CONSTRAINT amount_must_be_positive", ",\n")),
            "self": (lambda: r.execute(NEW_TXN, (payer, payer, 500)), "CHECK constraint",
                     lambda: from_file("01_tables.sql", "CONSTRAINT accounts_must_differ", "\n);")),
            "ghost": (lambda: r.execute("INSERT INTO account (account_number, customer_id, account_type)\n"
                                        "VALUES ('4028990099', 999999999, 'SAVINGS')"), "Foreign key",
                      lambda: from_file("01_tables.sql", "customer_id bigint CONSTRAINT account_customer_must_exist", ",\n")),
            "unbalanced": (unbalanced, "Deferred trigger, at COMMIT",
                           lambda: from_file("02_payments.sql", "CREATE CONSTRAINT TRIGGER ledger_balanced")),
            "delete": (lambda: r.execute("DELETE FROM txn WHERE txn_id = %s", (r.conn.execute(
                "SELECT max(txn_id) FROM txn").fetchone()[0],)), "Trigger",
                       lambda: from_file("02_payments.sql", "CREATE TRIGGER txn_append_only")),
        }
        if kind not in tries:
            return JSONResponse({"error": "Unknown test.", "sql": "", "ms": 0}, 404)
        attempt, by, rule = tries[kind]
        error = None
        try:
            with r.transaction():
                attempt()
        except psycopg.Error as e:
            error = e.diag.message_primary
        b = r.board()
        text = f"BEGIN;\n{b['sql']}\nCOMMIT;  -- the check runs here" if kind == "unbalanced" else b["sql"]
        return {"refused": error is not None, "message": error, "stopped_by": by,
                "sql": f"{text}\n\n-- stopped by\n{rule()}", "ms": b["ms"]}


@app.get("/api/lab/transfer")
def transfer_balances():
    """The two balances before anything happens."""
    with owner() as r:
        payer, shop = lab_accounts(r)
        bal = dict(r.execute("SELECT account_id, balance FROM account\nWHERE account_id IN (%s, %s)", (payer, shop)).fetchall())
        return {"payer": bal[payer], "shop": bal[shop], **r.board()}


@app.post("/api/lab/transfer")
def transfer(body: dict = Body({})):
    """Owner login: runs the seven steps of a payment one by one, and can cut the connection in the middle."""
    crash = bool(body.get("crash"))
    with owner() as r:
        payer, shop = lab_accounts(r)

        def snapshot():
            bal = dict(r.conn.execute("SELECT account_id, balance FROM account WHERE account_id IN (%s, %s)", (payer, shop)).fetchall())
            rows = r.conn.execute("SELECT (SELECT count(*) FROM txn), (SELECT count(*) FROM ledger_entry)").fetchone()
            return {"payer": bal[payer], "shop": bal[shop], "payments": rows[0], "entries": rows[1]}

        before, done = snapshot(), []
        with psycopg.connect(conninfo("owner"), autocommit=True) as conn:  # a separate connection, so we can cut it
            w = Recorder(conn)

            def step(name, query, params=None):
                cur = w.execute(query, params)
                done.append({"name": name, "sql": w.log[-1][0] + ";"})
                return cur
            step("BEGIN", "BEGIN")
            step("Lock both accounts", "SELECT * FROM account\nWHERE account_id IN (%s, %s)\nORDER BY account_id FOR UPDATE", (payer, shop))
            t = step("Insert the payment", "INSERT INTO txn (from_account, to_account, amount, txn_type, channel)\n"
                     "VALUES (%s, %s, 5000, 'TRANSFER', 'UPI') RETURNING txn_id", (payer, shop)).fetchone()[0]
            step("Insert the debit", "INSERT INTO ledger_entry VALUES\n  (%s, 1, %s, 'DEBIT', 5000)", (t, payer))
            if crash:
                r.execute("SELECT pg_terminate_backend(%s)", (conn.info.backend_pid,))
                try:
                    conn.execute("SELECT 1")
                    cut = "the connection survived"
                except psycopg.OperationalError as e:
                    cut = str(e).splitlines()[0]
            else:
                step("Insert the credit", "INSERT INTO ledger_entry VALUES\n  (%s, 2, %s, 'CREDIT', 5000)", (t, shop))
                step("Update both balances", "UPDATE account SET balance = balance - 5000\nWHERE account_id = %s", (payer,))
                w.execute("UPDATE account SET balance = balance + 5000\nWHERE account_id = %s", (shop,))
                done[-1]["sql"] += "\n" + w.log[-1][0] + ";"
                step("COMMIT", "COMMIT")
        after = snapshot()
        sql = "\n".join(s["sql"] for s in done)
        if crash:
            sql += f"\n\n-- the power goes out here, before COMMIT\n{r.log[-1][0]};\n-- {cut}\n-- so PostgreSQL does the ROLLBACK by itself"
        return {"crash": crash, "txn_id": t, "saved": after["payments"] > before["payments"], "before": before, "after": after,
                "steps": done, "sql": sql, "ms": round(sum(ms for _, ms in w.log), 2)}


@app.post("/api/lab/race/{mode}")
def run_race(mode: str):
    """Owner login: the version without a lock writes a wrong balance on purpose."""
    if mode not in ("none", "lock", "ser"):
        return JSONResponse({"error": "Mode is none, lock or ser.", "sql": "", "ms": 0}, 404)
    start = time.perf_counter()
    x = race.run(mode)
    return x | {"ms": round((time.perf_counter() - start) * 1000, 2)}


@app.post("/api/lab/pay")
def pay(body: dict = Body()):
    with owner() as o:
        payer, shop = lab_accounts(o)
    with steps() as r:
        known = r.conn.execute("SELECT 1 FROM idempotency_key WHERE idem_key = %s", (body["key"],)).fetchone()
        out = {"txn": None, "isNew": False, "error": None}
        try:
            out |= {"txn": r.one("SELECT post_transfer(%s, %s, %s, 'TRANSFER', 'UPI', %s)",
                                 (payer, shop, body["amount"], body["key"])), "isNew": not known}
        except psycopg.Error as e:
            out["error"] = e.diag.message_primary
        return out | r.board("post_transfer", source=["post_transfer"])


# ---------- lab: queries ----------
@app.get("/api/lab/detect/{name}")
def why_flagged(name: str):
    """Each payment of this account with its running total, and the rules that fired."""
    with steps() as r:
        run = theft.find_run(r)
        if not run or name.lower() not in ("m1", "m5", "asha"):
            return JSONResponse({"error": "Pick M1, M5 or Asha.", "sql": "", "ms": 0}, 404)
        ready = theft_state(r)["step"] >= 3
        r.log.clear()
        acc = run["accounts"][name.lower()]
        since = run["theft_at"] - theft.minutes(300)
        rows = r.dicts("""
            SELECT created_at, to_account, amount,
                   SUM(amount) OVER (
                     PARTITION BY from_account
                     ORDER BY created_at
                     RANGE interval '24 hours' PRECEDING
                   ) AS sent_in_last_day
            FROM txn
            WHERE from_account = %s AND created_at >= %s
            ORDER BY created_at""", (acc, since))
        board = r.board()
        got = r.execute("""SELECT coalesce(sum(amount), 0), min(created_at), max(created_at) FROM txn
            WHERE to_account = %s AND created_at >= %s""", (acc, since)).fetchone()
        rules = r.dicts("""SELECT d.rule_name AS name, d.weight, a.evidence FROM alert a JOIN detection_rule d USING (rule_id)
            WHERE account_id = %s ORDER BY d.weight DESC, d.rule_id""", (acc,))
        risk = r.execute("SELECT risk_score, severity FROM v_account_risk WHERE account_id = %s", (acc,)).fetchone() or (0, "LOW")
        age = r.one("SELECT extract(day FROM %s - opened_at)::int FROM account WHERE account_id = %s", (run["theft_at"], acc))
        who = names(r, [x["to_account"] for x in rows])
        return {"account": name, "ready": ready or name == "Asha", "received": got[0], "age_days": age,
                "received_at": [clock(got[1]), clock(got[2])] if got[1] else [], "rules": rules,
                "minutes": round((rows[-1]["created_at"] - got[1]).total_seconds() / 60) if rows and got[1] else None,
                "rows": [{"at": clock(x["created_at"]), "to": who[x["to_account"]], "amount": x["amount"],
                          "running": x["sent_in_last_day"]} for x in rows],
                "score": risk[0], "severity": risk[1], **board}


@app.get("/api/lab/trace/{round}")
def trace_round(round: int, time_rule: bool = True):
    """The trail of the finished theft up to this round. Without the time rule the answer is wrong on purpose."""
    with steps() as r:
        run = theft.finished_run(r)
        first = r.conn.execute("SELECT txn_id FROM idempotency_key WHERE idem_key = %s", (f"run{run['run']}-e1",)).fetchone()[0]
        body = r.conn.execute("SELECT prosrc FROM pg_proc WHERE proname = 'trace_funds'").fetchone()[0].strip()
        body = body.replace("p_txn", str(first)).replace("p_max_hops", str(max(0, min(round, 5)) + 1)).replace("p_window", "interval '48 hours'")
        if not time_rule:
            body = body.replace("    AND n.created_at > t.created_at\n", "    -- time rule removed\n")
        r.log.clear()
        rows = r.execute(body).fetchall()
        board = r.board("trail")
        early = r.execute("SELECT from_account, to_account, amount, created_at FROM excluded_payments(%s)", (first,)).fetchall()
        who = names(r, [i for x in rows for i in x[2:4]] + list(run["accounts"].values()))
        return {"round": round, "time_rule": time_rule, "ages": ages_of(r, run, who),
                "excluded": [{"from": who[a], "to": who[b], "amount": x, "at": clock(t)} for a, b, x, t in early],
                "rows": [{"hop": x[0], "from": who[x[2]], "to": who[x[3]], "amount": x[4], "at": clock(x[5]), "stolen": x[6]} for x in rows],
                **board}


@app.get("/api/lab/rules")
def rules():
    with session() as r:
        return {"rules": r.dicts("SELECT rule_code, rule_name, description, weight, sql_definition\nFROM detection_rule ORDER BY rule_id"),
                **r.board("detection_rule")}


@app.post("/api/lab/rule")
def rule(body: dict = Body()):
    """Runs one stored rule for the people of the current theft. An unknown code is refused by the database."""
    code = str(body.get("code", ""))
    with steps() as r:
        run = theft.find_run(r)
        try:
            rows = r.execute("SELECT * FROM run_rule(%s, %s, %s)",
                             (code, list(run["accounts"].values()), run["theft_at"] - theft.minutes(300))).fetchall()
        except psycopg.Error as e:
            return {"hits": [], "error": e.diag.message_primary, **r.board("run_rule", source=["run_rule"])}
        who = names(r, [x[0] for x in rows])
        stored = r.conn.execute("SELECT sql_definition FROM detection_rule WHERE rule_code = %s", (code,)).fetchone()[0]
        return {"hits": sorted({who[x[0]] for x in rows}, key=lambda n: (n[0] != "M", n)), "error": None,
                **r.board("run_rule", source=["run_rule"], after=f"\n\n-- v_sql, the stored text of this rule\n{stored}")}


@app.post("/api/lab/index/{state}")
def index(state: str):
    """Owner login: drops an index inside a transaction and rolls back, so it comes straight back."""
    if state not in ("on", "off"):
        return JSONResponse({"error": "Say on or off.", "sql": "", "ms": 0}, 404)
    with owner() as r:
        run = theft.find_run(r)
        find = "FROM txn\nWHERE from_account = %s\n  AND created_at > %s"
        values = (run["accounts"]["ravi"], run["theft_at"] - theft.minutes(60 * 24 * 14))
        r.conn.execute("SELECT count(*) FROM txn")  # both ways start with the table in memory
        r.execute("BEGIN")
        try:
            if state == "off":
                r.execute("SET LOCAL lock_timeout = '3s'")
                r.execute("DROP INDEX txn_from_time")
            plan = r.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)\nSELECT * " + find, values).fetchone()[0][0]
        finally:
            r.execute("ROLLBACK")
        top = node = plan["Plan"]
        while node.get("Plans") and not node.get("Relation Name"):
            node = node["Plans"][0]
        used = node.get("Index Name") or next((p.get("Index Name") for p in node.get("Plans", [])), None)
        total = r.conn.execute("SELECT pg_relation_size('txn') / current_setting('block_size')::int").fetchone()[0]
        hits = [x[0] for x in r.conn.execute("SELECT DISTINCT (ctid::text::point)[0]::int " + find, values)]
        ddl = from_file("09_indexes.sql", "CREATE INDEX IF NOT EXISTS txn_from_time")
        b = r.board("BEGIN", "DROP INDEX", "EXPLAIN", "ROLLBACK")
        return {"state": state, "plan": node["Node Type"], "index": used,
                "rows": top["Actual Rows"], "blocks_read": top["Shared Hit Blocks"] + top["Shared Read Blocks"],
                "blocks_total": total, "account_id": values[0], "hit_blocks": hits, "time_ms": plan["Execution Time"],
                "sql": f"{b['sql']}\n\n-- PostgreSQL chose: {node['Node Type']}" + (f" using {used}\n\n{ddl}" if used else " on txn"),
                "ms": plan["Execution Time"]}


# ---------- security ----------
@app.get("/api/cases")
def cases(x_user: str = Header("kavya")):
    with session(x_user) as r:
        rows = r.dicts("SELECT * FROM fraud_case")
        board = r.board()
        more = {c: (i, a) for c, i, a in r.conn.execute("""
            SELECT DISTINCT ON (c.case_id) c.case_id, i.name, m.masked_number FROM fraud_case c
            JOIN investigator i USING (investigator_id) JOIN case_account ca USING (case_id)
            JOIN v_account_masked m ON m.account_id = ca.account_id
            WHERE ca.role_in_case <> 'VICTIM' ORDER BY c.case_id, ca.hop_depth""")}
        policy = from_file("08_security.sql", "CREATE POLICY own_cases ON fraud_case")
        return {"user": x_user, "total": r.conn.execute("SELECT case_count()").fetchone()[0],
                "cases": [{"id": c["case_id"], "investigator": more[c["case_id"]][0], "account": more[c["case_id"]][1],
                           "priority": c["priority"], "status": c["status"]} for c in sorted(rows, key=lambda c: c["case_id"])],
                "sql": f"-- Python says who is logged in, nothing more\n{board['sql']}\n\n-- the policy adds the filter by itself\n{policy}",
                "ms": board["ms"]}


TAMPERED = DATA / "tampered.json"  # the original entry, kept until it is put back


def put_back():
    """Restores the audit entry that the demo changed."""
    if not TAMPERED.exists():
        return None
    old = json.loads(TAMPERED.read_text(encoding="utf-8"))
    with owner() as r:
        r.execute("UPDATE audit_log\nSET payload = %s::jsonb\nWHERE log_id = %s", (json.dumps(old["payload"]), old["log_id"]))
        TAMPERED.unlink()
        return r.board()


@app.get("/api/audit")
def audit(x_user: str = Header("kavya")):
    """The last five entries. While one is changed, the same five stay on the page."""
    upto = json.loads(TAMPERED.read_text(encoding="utf-8"))["upto"] if TAMPERED.exists() else None
    with session(x_user) as r:
        rows = r.dicts("""
            SELECT log_id, action, entity_type, entity_id, payload, logged_at, entry_hash,
                   (SELECT p.entry_hash FROM audit_log p WHERE p.log_id = a.prev_log_id) AS previous_hash
            FROM audit_log a
            WHERE %(upto)s::bigint IS NULL OR log_id <= %(upto)s
            ORDER BY log_id DESC LIMIT 5""", {"upto": upto})[::-1]
        ids = [x["payload"]["account_id"] for x in rows if "account_id" in x["payload"]]
        ids += [x["entity_id"] for x in rows if x["entity_type"] == "account"]
        who = names(r, ids)
        for x in rows:
            x["account"] = who.get(x["payload"].get("account_id") or (x["entity_id"] if x["entity_type"] == "account" else None))
        return {"entries": rows, "tampered": TAMPERED.exists(), **r.board("audit_log")}


@app.get("/api/audit/verify")
def verify(x_user: str = Header("kavya")):
    with session(x_user) as r:
        return {"first_broken": r.one("SELECT verify_audit_chain()"), **r.board("verify", source=["verify_audit_chain", "audit_hash"])}


@app.post("/api/lab/tamper")
def tamper():
    """Owner login: changes one old audit entry by hand, as a dishonest administrator would."""
    if TAMPERED.exists():
        return JSONResponse({"error": "An entry is already changed. Put it back first.", "sql": "", "ms": 0}, 409)
    with owner() as r:
        last = [x[0] for x in r.conn.execute("SELECT log_id FROM audit_log ORDER BY log_id DESC LIMIT 5")]
        target = last[2]
        payload = r.conn.execute("SELECT payload FROM audit_log WHERE log_id = %s", (target,)).fetchone()[0]
        DATA.mkdir(exist_ok=True)
        TAMPERED.write_text(json.dumps({"log_id": target, "upto": last[0], "payload": payload}), encoding="utf-8")
        key = next((k for k in ("amount", "score") if k in payload), "amount")
        r.execute("UPDATE audit_log\nSET payload = jsonb_set(payload, %s, '0')\nWHERE log_id = %s", ("{" + key + "}", target))
        return {"log_id": target, "field": key, **r.board()}


@app.post("/api/lab/untamper")
def untamper():
    """Owner login: puts the entry back."""
    return {"restored": TAMPERED.exists(), **(put_back() or {"sql": "", "ms": 0})}


# ---------- MongoDB ----------
def mongo_text(value, pad=0):
    """A pipeline in the way the MongoDB shell prints it."""
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k if re.fullmatch(r'[$\w]+', k) else json.dumps(k)}: {mongo_text(v)}" for k, v in value.items()) + " }"
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return "[\n" + ",\n".join("  " + mongo_text(v) for v in value) + "\n]"
    return json.dumps(value, default=str)


@app.get("/api/lab/events")
def login_events():
    """Three events of the current theft, each with a different shape."""
    with steps() as r:
        run = theft.find_run(r)
        a = run["accounts"]
        want = [(a["m2"], "LOGIN"), (a["m4"], "PAYEE_ADDED"), (a["ravi"], "SIM_CHANGED")]
        query = {"$or": [{"account_id": i, "type": t} for i, t in want]}
        start, docs = time.perf_counter(), {}
        for d in events.collection().find(query, {"_id": 0}).sort("ts", 1):
            docs[(d["account_id"], d["type"])] = d  # the latest of each
        ms = (time.perf_counter() - start) * 1000
        who = names(r, list(a.values()))
        out = [{"account": who[d["account_id"]], "type": d["type"], "at": clock(d["ts"].astimezone(run["theft_at"].tzinfo)),
                **{k: v for k, v in d.items() if k not in ("account_id", "type", "ts")}} for d in (docs[w] for w in want if w in docs)]
        return {"events": out, "sql": f"db.login_events.find({mongo_text(query)}).sort({{ ts: 1 }})", "ms": round(ms, 2)}


@app.get("/api/lab/shared-devices")
def shared_devices():
    with steps() as r:
        run = theft.find_run(r)
        ids = [run["accounts"][m] for m in ("m1", "m2", "m3", "m4", "m5", "m6")]
        start = time.perf_counter()
        rows = events.shared_devices(ids)
        ms = (time.perf_counter() - start) * 1000
        who = names(r, ids)
        return {"devices": [x | {"accounts": [who[i] for i in x["accounts"]]} for x in rows],
                "sql": f"db.login_events.aggregate({mongo_text(events.shared_pipeline(ids))})", "ms": round(ms, 2)}


@app.get("/api/results")
def results():
    """Only what the measuring scripts wrote. Empty until they have run."""
    folder = ROOT / "docs" / "results"
    files = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))} if folder.exists() else {}
    return {"results": files, "sql": "", "ms": 0}


class Page(StaticFiles):
    """The files of the page. The browser asks again each time, so an edit shows after a reload."""

    def file_response(self, *args, **kw):
        response = super().file_response(*args, **kw)
        response.headers["Cache-Control"] = "no-cache"
        return response


static = ROOT / "app" / "static"
if static.exists():
    app.mount("/", Page(directory=static, html=True), name="static")
