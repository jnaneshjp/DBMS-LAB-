"""Measures the trace and the check of one payment with and without indexes, on the full dataset.

  python scripts/evaluate.py --full      builds the database first
  python scripts/explain_study.py
Each query runs three times and the middle one counts. DROP INDEX is rolled back every time.
"""
import random
import re
import statistics
import time

from psycopg import sql

from common import connect
from evaluate import save

DB = "fraudtrace_full"
INDEXES = ("txn_from_time", "txn_to_time")


def explain(conn, query):
    """Time in ms and blocks read, for one run of the query."""
    plan = conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query).fetchone()[0][0]
    top = plan["Plan"]
    return plan["Execution Time"], top["Shared Hit Blocks"] + top["Shared Read Blocks"]


def middle(conn, queries):
    """Runs the whole list three times. Returns the run with the middle total time."""
    runs = []
    for _ in range(3):
        parts = [explain(conn, q) for q in queries]
        runs.append((sum(p[0] for p in parts), sum(p[1] for p in parts)))
    ms, blocks = sorted(runs)[1]
    return {"ms": round(ms, 2), "blocks": blocks, "all_ms": [round(r[0], 2) for r in runs]}


def without_indexes(conn, queries):
    with conn.transaction(force_rollback=True):
        for i in INDEXES:
            conn.execute(sql.SQL("DROP INDEX {}").format(sql.Identifier(i)))
        return middle(conn, queries)


def trace_query(conn, txn):
    """The SQL inside trace_funds, with its parameters filled in."""
    q = conn.execute("SELECT prosrc FROM pg_proc WHERE proname = 'trace_funds'").fetchone()[0]
    for name, value in (("p_txn", str(txn)), ("p_max_hops", "6"), ("p_window", "interval '48 hours'")):
        q = re.sub(rf"\b{name}\b", value, q)
    return q


def rule_queries(conn, accounts, since):
    """The stored SQL of all six rules, with the two accounts of the payment filled in."""
    a = "'{" + ",".join(map(str, accounts)) + "}'::bigint[]"
    s = f"'{since.isoformat()}'::timestamptz"
    return [q.replace("$1", a).replace("$2", s) for q, in
            conn.execute("SELECT sql_definition FROM detection_rule ORDER BY rule_id")]


def payment_times(n=300):
    """Posts small payments through the app login, trigger and commit included."""
    with connect(db=DB, autocommit=True) as own:
        ids = [x[0] for x in own.execute("""SELECT account_id FROM account WHERE account_type <> 'SYSTEM'
            AND status = 'ACTIVE' AND balance - held_amount > 1000 ORDER BY account_id LIMIT 2000""")]
    rnd, times = random.Random(1), []
    with connect("app", db=DB, autocommit=True) as app:
        for _ in range(n):
            x, y = rnd.sample(ids, 2)
            t = time.perf_counter()
            app.execute("SELECT post_transfer(%s, %s, 1, 'TRANSFER', 'UPI')", (x, y))
            times.append((time.perf_counter() - t) * 1000)
    return {"payments": n, "median_ms": round(statistics.median(times), 2), "p95_ms": round(sorted(times)[int(n * 0.95)], 2)}


def main():
    with connect(db=DB, autocommit=True) as conn:
        conn.execute("SET statement_timeout = '120s'")
        rows = conn.execute("SELECT count(*) FROM txn").fetchone()[0]
        theft = conn.execute("SELECT theft_txn FROM eval.gt_ring ORDER BY ring_id LIMIT 1").fetchone()[0]
        # the last payment out of the first mule: by then every rule has something to look at
        frm, to, at = conn.execute("""SELECT x.from_account, x.to_account, x.created_at FROM txn x
            JOIN txn t ON t.txn_id = %s AND x.from_account = t.to_account AND x.created_at > t.created_at
            ORDER BY x.created_at DESC LIMIT 1""", (theft,)).fetchone()
        since = conn.execute("SELECT %s::timestamptz - interval '24 hours'", (at,)).fetchone()[0]
        conn.execute("SELECT count(*) FROM txn")  # start with the table in memory
        queries = []
        for name, q in (("Trace of one theft", [trace_query(conn, theft)]),
                        ("Check of one payment, all six rules", rule_queries(conn, [frm, to], since))):
            r = {"name": name, "with": middle(conn, q), "without": without_indexes(conn, q)}
            r["times_faster"] = round(r["without"]["ms"] / r["with"]["ms"])
            print(r, flush=True)
            queries.append(r)
    pay = payment_times()
    print(pay)
    save("speed", {"queries": queries, "posting": pay, "payments_in_table": rows, "indexes": list(INDEXES),
                   "note": f"{rows:,} payments. The middle of three runs."})


if __name__ == "__main__":
    main()
