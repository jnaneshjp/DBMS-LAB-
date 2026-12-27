"""Measures how many mule accounts the rules catch, with the first rules and with the improved rules.

  python scripts/evaluate.py --diagnose   which ring accounts stay below HIGH, and why (standard rings, seed 42)
  python scripts/evaluate.py              seeds 101 to 105, every ring type, medium size
  python scripts/evaluate.py --full       one full dataset, and how much of each ring the trace reaches
It works in databases of its own (fraudtrace_eval_N, fraudtrace_full), so the demo is not touched.
"""
import argparse
import json
import platform
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

import generate_data
from common import ROOT, connect
from setup_db import create

SEEDS = [101, 102, 103, 104, 105]
WORKERS = 5  # one database each
NAMES = {"standard": "Standard", "slow": "Slow", "old_accounts": "Old accounts", "small_cashout": "Small withdrawals",
         "no_shared_ids": "No shared device", "all": "All together"}
RESULTS = ROOT / "docs" / "results"


def cpu():
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    return platform.processor()


def save(name, data):
    """Adds these keys to docs/results/<name>.json."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    f = RESULTS / f"{name}.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    f.write_text(json.dumps(old | {"date": datetime.now().strftime("%d %B %Y"), "cpu": cpu()} | data, indent=2, ensure_ascii=False), encoding="utf-8")


def empty(conn):
    """Empties one of the evaluation databases, but keeps the rules and the two SYSTEM accounts."""
    assert conn.info.dbname != "fraudtrace"
    conn.execute("""TRUNCATE customer, phone, device, ip_address, txn, alert, fraud_case, audit_log,
        eval.gt_ring, eval.gt_benign, account RESTART IDENTITY CASCADE""")
    conn.execute("""INSERT INTO account (account_id, account_number, account_type, opened_at) VALUES
        (1, 'EXTERNAL_IN', 'SYSTEM', '2020-01-01'), (2, 'CASH_OUT', 'SYSTEM', '2020-01-01')""")


def score(conn, improved):
    """Runs one rule set over everything and compares it with the planted truth."""
    with conn.transaction(force_rollback=True):  # both rule sets start from the same clean state
        if not improved:  # the first rules looked only 60 minutes ahead and had no PAID_BY_HIGH
            conn.execute("""UPDATE detection_rule SET sql_definition =
                replace(sql_definition, 'interval ''24 hours''', 'interval ''60 minutes''') WHERE rule_code = 'PASS_THROUGH'""")
        conn.execute("SELECT store_old_alerts()")
        conn.execute("ANALYZE alert")
        if improved:
            conn.execute("SELECT store_paid_by_high()")
        ring, ring_high, ring_medium, innocent_high, innocent_medium = conn.execute("""
            SELECT count(*) FILTER (WHERE g.account_id IS NOT NULL),
                   count(*) FILTER (WHERE g.account_id IS NOT NULL AND r.risk_score >= 60),
                   count(*) FILTER (WHERE g.account_id IS NOT NULL AND r.risk_score >= 35),
                   count(*) FILTER (WHERE g.account_id IS NULL AND r.risk_score >= 60),
                   count(*) FILTER (WHERE g.account_id IS NULL AND r.risk_score >= 35)
            FROM account a LEFT JOIN eval.gt_account g USING (account_id) LEFT JOIN v_account_risk r USING (account_id)""").fetchone()
        missed = conn.execute("""
            SELECT g.role, coalesce(r.risk_score, 0),
                   coalesce((SELECT string_agg(DISTINCT d.rule_code, ' + ') FROM alert a JOIN detection_rule d USING (rule_id)
                             WHERE a.account_id = g.account_id), 'no rule')
            FROM eval.gt_account g LEFT JOIN v_account_risk r USING (account_id)
            WHERE coalesce(r.risk_score, 0) < 60""").fetchall()
    return {"ring": ring, "ring_high": ring_high, "ring_medium": ring_medium,
            "innocent_high": innocent_high, "innocent_medium": innocent_medium, "missed": missed}


def rates(parts):
    """Adds up several datasets and turns the counts into precision and recall."""
    t = {k: sum(p[k] for p in parts) for k in ("ring", "ring_high", "ring_medium", "innocent_high", "innocent_medium")}
    flagged = t["ring_high"] + t["innocent_high"]
    precision = t["ring_high"] / flagged if flagged else None
    recall = t["ring_high"] / t["ring"]
    return t | {"precision": precision, "recall_high": recall, "recall_medium": t["ring_medium"] / t["ring"],
                "f1": 2 * precision * recall / (precision + recall) if precision and recall else 0}


def one_dataset(job):
    worker_db, size, seed, ring_type = job
    data = generate_data.build(size, seed, ring_type)
    with connect(db=worker_db, autocommit=True) as conn:
        empty(conn)
        generate_data.load(conn, *data)
        return ring_type, seed, len(data[2]), score(conn, False), score(conn, True)


def worker(jobs):
    return [one_dataset(j) for j in jobs]


def why(missed):
    return [{"role": r, "score": s, "rules": rules, "accounts": n} for (r, s, rules), n in Counter(map(tuple, missed)).most_common()]


def show(name, first, improved):
    for label, x in (("first", first), ("improved", improved)):
        p = "none" if x["precision"] is None else f"{x['precision']:.3f}"
        print(f"{name:18} {label:9} precision {p}  recall HIGH {x['recall_high']:.3f}  recall MEDIUM+ {x['recall_medium']:.3f}  "
              f"innocent at HIGH {x['innocent_high']}, at MEDIUM+ {x['innocent_medium']}", flush=True)


def diagnose():
    create("fraudtrace_eval_0", reset=True)
    _, _, n, first, _ = one_dataset(("fraudtrace_eval_0", "medium", 42, "standard"))
    x = rates([first])
    print(f"{n:,} payments, {x['ring']} ring accounts. HIGH: {x['ring_high']}, below HIGH: {x['ring'] - x['ring_high']}")
    for w in why(first["missed"]):
        print(f"  {w['accounts']:3} x {w['role']:9} score {w['score']:3}  {w['rules']}")
    save("evaluation", {"diagnosis": {"payments": n, **x, "missed": why(first["missed"])}})


def all_types():
    t = time.time()
    dbs = [f"fraudtrace_eval_{i}" for i in range(WORKERS)]
    for d in dbs:
        create(d, reset=True)
    jobs = [("medium", s, rt) for rt in generate_data.RING_TYPES for s in SEEDS]
    split = [[(d, *j) for j in jobs[i::WORKERS]] for i, d in enumerate(dbs)]
    with ProcessPoolExecutor(WORKERS) as pool:
        done = [x for part in pool.map(worker, split) for x in part]
    rings = []
    for rt in generate_data.RING_TYPES:
        mine = [x for x in done if x[0] == rt]
        first, improved = rates([x[3] for x in mine]), rates([x[4] for x in mine])
        show(NAMES[rt], first, improved)
        rings.append({"type": rt, "name": NAMES[rt], "first": first, "improved": improved,
                      "still_missed": why([m for x in mine for m in x[4]["missed"]])})
    payments = [x[2] for x in done]
    save("evaluation", {"rings": rings, "seeds": SEEDS, "payments_per_dataset": [min(payments), max(payments)],
                        "note": f"Seeds {SEEDS[0]} to {SEEDS[-1]} added together, about {round(sum(payments) / len(payments), -3):,.0f} payments each."})
    print(f"{len(done)} datasets in {time.time() - t:.0f} s")


def full(again):
    t = time.time()
    if not again:
        create("fraudtrace_full", reset=True)
        data = generate_data.build("full", 42, "standard")
    with connect(db="fraudtrace_full", autocommit=True) as conn:
        if again:
            conn.execute("TRUNCATE alert, audit_log RESTART IDENTITY CASCADE")
        else:
            generate_data.load(conn, *data)
        payments = conn.execute("SELECT count(*) FROM txn").fetchone()[0]
        print(f"{payments:,} payments ready after {time.time() - t:.0f} s", flush=True)
        first, improved = rates([score(conn, False)]), rates([score(conn, True)])
        reached = conn.execute("""
            SELECT g.ring_id, count(*) AS accounts, count(t.to_account) AS reached,
                   (SELECT coalesce(sum(f.stolen), 0) FROM trace_funds(max(r.theft_txn)) f WHERE f.to_account = 2) AS cash,
                   max(r.amount) AS stolen,
                   (SELECT coalesce(sum(x.amount), 0) FROM txn x JOIN eval.gt_account c ON c.account_id = x.from_account
                    WHERE c.ring_id = g.ring_id AND x.to_account = 2) AS withdrawn
            FROM eval.gt_account g JOIN eval.gt_ring r USING (ring_id)
            LEFT JOIN LATERAL (SELECT DISTINCT f.to_account FROM trace_funds(r.theft_txn) f WHERE f.to_account = g.account_id) t ON true
            GROUP BY g.ring_id ORDER BY 1""").fetchall()
        accounts = conn.execute("SELECT count(*) FROM account").fetchone()[0]
        conn.execute("SELECT store_old_alerts()")
        conn.execute("SELECT store_paid_by_high()")
        conn.execute("ANALYZE")
    show("Full, standard", first, improved)
    trace = {"rings": len(reached), "ring_accounts": sum(x[1] for x in reached), "accounts_reached": sum(x[2] for x in reached),
             "rings_fully_reached": sum(x[1] == x[2] for x in reached), "withdrawn": float(sum(x[5] for x in reached)),
             "withdrawn_traced": float(sum(x[3] for x in reached))}
    print(trace)
    save("evaluation", {"full": {"payments": payments, "accounts": accounts, "first": first, "improved": improved, "trace": trace}})
    print(f"finished in {time.time() - t:.0f} s")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--diagnose", action="store_true")
    p.add_argument("--full", action="store_true")
    p.add_argument("--again", action="store_true", help="with --full: use the payments that are already loaded")
    a = p.parse_args()
    diagnose() if a.diagnose else full(a.again) if a.full else all_types()
