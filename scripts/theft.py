"""The theft, step by step. Every function takes a connection that is logged in as fraud_app.

Nothing is ever deleted, because the ledger is append-only: a new demo is a new run.
"""
from datetime import datetime, timedelta, timezone

import psycopg

import events

EXTERNAL_IN, CASH_OUT = 1, 2
ROLES = ["ravi", "m1", "m2", "m3", "m4", "m5", "m6", "asha", "shop", "earlier", "rent", "sip", "family"]
# id: (step, from, to, amount, minutes after the theft)
PAYMENTS = {
    "e1": (1, "ravi", "m1", 200000, 0),
    "e2": (2, "m1", "m2", 70000, 6), "e3": (2, "m1", "m3", 65000, 8), "e4": (2, "m1", "m4", 60000, 10),
    "e5": (3, "m2", "m5", 69000, 29), "e6": (3, "m3", "m5", 64000, 32), "e7": (3, "m4", "m5", 59000, 38),
}
ATM = [(48000, 50), (48000, 51), (48000, 52), (48000, 53)]
KAVYA = 1


def minutes(n):
    return timedelta(minutes=n)


def pay(conn, src, dst, amount, at, kind="TRANSFER", channel="IMPS", key=None):
    return conn.execute("SELECT post_transfer(%s, %s, %s, %s, %s, %s, %s)",
                        (src, dst, amount, kind, channel, key, at)).fetchone()[0]


def new_run(conn, kind="live"):
    """Creates fresh people with their history. The theft starts 55 minutes before now."""
    theft_at = datetime.now(timezone.utc).replace(microsecond=0) - minutes(55)
    ago = lambda days, **kw: theft_at - timedelta(days=days, **kw)
    with conn.transaction():
        conn.execute("SELECT set_config('app.setup_mode', 'on', true)")  # history, so no alerts
        run = conn.execute("SELECT new_demo_run(%s, %s)", (theft_at, kind)).fetchone()[0]
        people = [("Ravi", "Kumar", "SAVINGS", 2200), ("Arjun", "Das", "SAVINGS", 3), ("Sunil", "Patil", "SAVINGS", 4),
                  ("Imran", "Khan", "SAVINGS", 5), ("Deepak", "Yadav", "SAVINGS", 2), ("Neha", "Gill", "SAVINGS", 6),
                  ("Kiran", "Bose", "SAVINGS", 3), ("Asha", "Nair", "SAVINGS", 1460), ("Meera", "Stores", "CURRENT", 1900),
                  ("Vinod", "Rao", "SAVINGS", 900), ("Prakash", "Hegde", "SAVINGS", 1500),
                  ("Bharat", "Funds", "CURRENT", 1800), ("Leela", "Nair", "SAVINGS", 1200)]
        a = {}
        for i, (role, (first, last, type_, days)) in enumerate(zip(ROLES, people), 1):
            phone = {"m6": "m3"}.get(role, role)    # M6's customer has the phone of M3's customer
            device = {"m4": "m2"}.get(role, role)   # M4 is used on the device of M2
            a[role] = conn.execute("SELECT new_demo_account(%s, %s, %s, %s, %s, %s, %s, %s, %s)", (
                run, i, first, last, type_, ago(days),
                f"98{run:04d}{ROLES.index(phone) + 1:04d}", f"d-{run}{ROLES.index(device) + 1:02d}",
                f"172.{16 + run // 256 % 16}.{run % 256}.{i}")).fetchone()[0]

        # Ravi: two salaries and shopping. The first deposit is set so that he ends with exactly 2,50,000.
        shopping = [(d, 180 + (d * 137) % 900) for d in range(59, 0, -2)]
        salaries = [(40, 60000), (10, 60000)]
        first = 250000 + sum(x for _, x in shopping) - sum(x for _, x in salaries)
        plan = [(ago(60), EXTERNAL_IN, a["ravi"], first, "DEPOSIT", "NEFT")]
        plan += [(ago(d), EXTERNAL_IN, a["ravi"], x, "DEPOSIT", "NEFT") for d, x in salaries]
        plan += [(ago(d, hours=2), a["ravi"], a["shop"], x, "TRANSFER", "UPI") for d, x in shopping]
        # Asha: 11 months of the same salary, split to the same people
        asha_split = [("rent", 30000, 20), ("sip", 20000, 25), ("family", 50000, 31)]
        for month in range(11, 0, -1):
            t = ago(30 * month, hours=4)
            plan.append((t, EXTERNAL_IN, a["asha"], 120000, "DEPOSIT", "NEFT"))
            plan += [(t + minutes(m), a["asha"], a[to], x, "TRANSFER", "IMPS") for to, x, m in asha_split]
        # M3's own money, about 3 hours before the theft
        plan.append((theft_at - minutes(180), EXTERNAL_IN, a["m3"], 40000, "DEPOSIT", "NEFT"))
        plan.append((theft_at - minutes(172), a["m3"], a["earlier"], 30000, "TRANSFER", "UPI"))
        for t, src, dst, x, kind_, channel in sorted(plan):
            pay(conn, src, dst, x, t, kind_, channel)

    # Detection is on from here: Asha's salary of the day
    t = theft_at - minutes(242)
    pay(conn, EXTERNAL_IN, a["asha"], 120000, t, "DEPOSIT", "NEFT")
    for to, x, m in asha_split:
        pay(conn, a["asha"], a[to], x, t + minutes(m))
    events.add_run(conn, run, a, theft_at)  # login events in MongoDB, if it is running
    return run


def find_run(conn, kind="live"):
    """The latest run of this kind: {run, theft_at, accounts}, or None."""
    row = conn.execute("""SELECT entity_id, (payload->>'theft_at')::timestamptz FROM audit_log
        WHERE action = 'DEMO_RUN_STARTED' AND payload->>'kind' = %s ORDER BY log_id DESC LIMIT 1""", (kind,)).fetchone()
    if not row:
        return None
    acc = dict(conn.execute("SELECT * FROM demo_accounts(%s)", (row[0],)).fetchall())
    return {"run": row[0], "theft_at": row[1], "accounts": {ROLES[r - 1]: i for r, i in acc.items()}}


def step(conn, n, r=None):
    """Plays step n of a run. The payment keys make a repeated step harmless."""
    r = r or find_run(conn)
    a, t0 = r["accounts"], r["theft_at"]
    if n in (1, 2, 3):
        done = []
        for e, (s, src, dst, amount, m) in PAYMENTS.items():
            if s == n:
                done.append(pay(conn, a[src], a[dst], amount, t0 + minutes(m), key=f"run{r['run']}-{e}"))
        return {"payments": done}
    if n == 4:
        alert = conn.execute("""SELECT alert_id FROM alert WHERE account_id = %s AND status = 'OPEN' AND txn_id =
            (SELECT txn_id FROM idempotency_key WHERE idem_key = %s) ORDER BY alert_id LIMIT 1""",
            (a["m1"], f"run{r['run']}-e1")).fetchone()[0]
        return {"case_id": conn.execute("SELECT open_case(%s, %s)", (alert, KAVYA)).fetchone()[0]}
    if n == 5:
        with conn.transaction():
            conn.execute("SELECT set_config('app.investigator_id', %s, true)", (str(KAVYA),))
            case = conn.execute("""SELECT case_id FROM case_account WHERE account_id = %s
                ORDER BY case_id DESC LIMIT 1""", (a["m5"],)).fetchone()[0]
            return {"case_id": case, "decision_id": conn.execute(
                "SELECT record_decision(%s, %s, %s, 'HOLD_AMOUNT', 192000, 'Traced from Ravi, 3 hops')",
                (case, a["m5"], KAVYA)).fetchone()[0]}
    if n == 6:
        out = []
        for i, (amount, m) in enumerate(ATM):
            try:
                with conn.transaction():
                    txn = pay(conn, a["m5"], CASH_OUT, amount, t0 + minutes(m), "WITHDRAWAL", "ATM",
                              f"run{r['run']}-atm{i}")
                out.append({"amount": amount, "txn_id": txn, "error": None})
            except psycopg.errors.RaiseException as e:  # refused: report it, don't crash
                text = e.diag.message_primary
                conn.execute("SELECT log_refusal(%s, %s, %s)", (a["m5"], amount, text))
                out.append({"amount": amount, "txn_id": None, "error": text})
        return {"withdrawals": out}
    raise ValueError("steps are 1 to 6")


def finished_run(conn):
    """The same theft with no hold, so the money reaches the ATM. Made once and then reused."""
    r = find_run(conn, "finished")
    if not r:
        new_run(conn, "finished")
        r = find_run(conn, "finished")
        for n in (1, 2, 3, 6):
            step(conn, n, r)
    return r
