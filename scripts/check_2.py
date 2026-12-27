"""Checks Prompt 2: detection, tracing, holds, the audit chain and security."""
import random
import statistics
import time
from datetime import timedelta
from decimal import Decimal

import theft
from common import Checks, connect

ck = Checks()
own = connect(autocommit=True)
app = connect("app", autocommit=True)


def as_user(who, fn):
    """Runs fn as the app would for that person, inside one transaction."""
    with app.transaction():
        app.execute("SELECT set_config('app.investigator_id', %s, true)", ({"kavya": "1", "rohan": "2"}.get(who, ""),))
        if who == "auditor":
            app.execute("SET LOCAL ROLE fraud_auditor")
        return fn()


# ---- the theft ----
theft.new_run(app)
r = theft.find_run(app)
a = r["accounts"]
name = {v: k for k, v in a.items()} | {2: "atm"}
ravi = app.execute("SELECT balance FROM account WHERE account_id = %s", (a["ravi"],)).fetchone()[0]
ck.line("Ravi starts with 2,50,000", ravi == 250000, ravi)
for n in (1, 2, 3):
    theft.step(app, n, r)
risk = {k: 0 for k in a} | {name[i]: s for i, s in app.execute(
    "SELECT account_id, risk_score FROM v_account_risk WHERE account_id = ANY(%s)", (list(a.values()),))}
ck.line("M1 has 85", risk["m1"] == 85, risk["m1"])
ck.line("M2, M3 and M4 have 85, because M1 is HIGH and paid them", [risk[m] for m in ("m2", "m3", "m4")] == [85] * 3, [risk[m] for m in ("m2", "m3", "m4")])
ck.line("M5 has 25", risk["m5"] == 25, risk["m5"])
ck.line("Asha has 35, which is MEDIUM", risk["asha"] == 35, risk["asha"])
ck.line("Ravi has at most 15, which is LOW", risk["ravi"] <= 15, risk["ravi"])

theft_txn = app.execute("SELECT txn_id FROM idempotency_key WHERE idem_key = %s", (f"run{r['run']}-e1",)).fetchone()[0]
trail = app.execute("SELECT hop, from_account, to_account, stolen FROM trace_funds(%s)", (theft_txn,)).fetchall()
hops = [{name[x[2]] for x in trail if x[0] == h} for h in (1, 2, 3)]
ck.line("The trace goes M1, then M2 M3 M4, then M5", hops == [{"m1"}, {"m2", "m3", "m4"}, {"m5"}], hops)
got = sum(x[3] for x in trail if x[2] == a["m5"])
ck.line("1,92,000 of stolen money reaches M5", got == 192000, got)
ex = app.execute("SELECT from_account, to_account, amount FROM excluded_payments(%s)", (theft_txn,)).fetchall()
ck.line("The earlier 30,000 is excluded", ex == [(a["m3"], a["earlier"], Decimal(30000))], [(name[x], name[y], z) for x, y, z in ex])
f = theft.finished_run(app)
fin = app.execute("""SELECT hop, sum(stolen) FROM trace_funds((SELECT txn_id FROM idempotency_key WHERE idem_key = %s))
    WHERE to_account = 2 GROUP BY hop""", (f"run{f['run']}-e1",)).fetchall()
ck.line("In finished_run, exactly 1,92,000 reaches CASH_OUT at hop 4", fin == [(4, Decimal(192000))], fin)
links = {(name[x], name[y], k) for x, y, k in app.execute(
    "SELECT account_id, linked_account_id, link_type FROM linked_accounts(%s)", ([a[m] for m in ("m1", "m2", "m3", "m4", "m5")],))}
ck.line("linked_accounts finds the M2-M4 device and M6's phone",
        links == {("m2", "m4", "DEVICE"), ("m3", "m6", "PHONE")}, links)

case = theft.step(app, 4, r)["case_id"]
theft.step(app, 5, r)
out = theft.step(app, 6, r)["withdrawals"]
ck.line("After the hold, all four withdrawals are refused", len(out) == 4 and all(x["error"] for x in out), out[0]["error"])

# ---- dynamic SQL ----
ck.refused("An SQL injection fails with unknown rule", app,
           lambda: app.execute("SELECT * FROM run_rule(%s, NULL, now())", ("X'; DROP TABLE txn; --",)), "unknown rule")
ck.line("The table txn is still there", own.execute("SELECT to_regclass('txn') IS NOT NULL").fetchone()[0])

# ---- audit chain ----
ck.line("The audit chain is intact", app.execute("SELECT verify_audit_chain()").fetchone()[0] is None)
log, old = own.execute("SELECT log_id, payload::text FROM audit_log ORDER BY log_id DESC OFFSET 3 LIMIT 1").fetchone()
own.execute("UPDATE audit_log SET payload = '{\"amount\": 0}' WHERE log_id = %s", (log,))
found = app.execute("SELECT verify_audit_chain()").fetchone()[0]
own.execute("UPDATE audit_log SET payload = %s::jsonb WHERE log_id = %s", (old, log))
ck.line("Changing one row makes verify_audit_chain return that row", found == log, f"changed {log}, found {found}")
ck.line("After putting it back, the chain is intact again", app.execute("SELECT verify_audit_chain()").fetchone()[0] is None)

# ---- who sees what ----
count = lambda who: as_user(who, lambda: app.execute("SELECT count(*), count(*) FILTER (WHERE investigator_id = 1) FROM fraud_case").fetchone())
total = own.execute("SELECT count(*) FROM fraud_case").fetchone()[0]
k, ro, au = count("kavya"), count("rohan"), count("auditor")
ck.line("Rohan sees his cases and none of Kavya's", ro[0] >= 2 and ro[1] == 0, f"Rohan {ro[0]}, Kavya {k[0]}, all {total}")
ck.line("The auditor sees all cases", au[0] == total and k[0] + ro[0] == total, au[0])
ck.refused("Rohan cannot add a note to Kavya's case", app, lambda: as_user("rohan", lambda: app.execute(
    "SELECT add_note(%s, 2, 'hello')", (case,))), "42501")
ck.refused("Rohan cannot pretend to be Kavya", app, lambda: as_user("rohan", lambda: app.execute(
    "SELECT add_note(%s, 1, 'hello')", (case,))), "42501")
ck.refused("Rohan cannot decide in Kavya's case", app, lambda: as_user("rohan", lambda: app.execute(
    "SELECT record_decision(%s, %s, 2, 'CLEAR', NULL, 'let it go')", (case, a["m5"]))), "42501")
for t in ("UPDATE audit_log SET action = 'x'", "DELETE FROM txn", "UPDATE account SET balance = 0"):
    ck.refused(f"fraud_app cannot run: {t}", app, lambda: app.execute(t), "42501")
ck.refused("fraud_app cannot read eval", app, lambda: app.execute("SELECT * FROM eval.gt_account"), "42501")
ck.refused("fraud_app cannot read account numbers", app, lambda: app.execute("SELECT account_number FROM account"), "42501")
ck.refused("The auditor cannot change anything", app, lambda: as_user("auditor", lambda: app.execute(
    "SELECT post_transfer(1, 2, 1, 'TRANSFER', 'UPI')")), "42501")

# ---- speed ----
rnd = random.Random(1)
ids = [x[0] for x in own.execute("""SELECT account_id FROM account WHERE account_number LIKE '70%'
    AND status = 'ACTIVE' AND balance - held_amount > 1000 LIMIT 500""")]
times = []
for _ in range(200):
    x, y = rnd.sample(ids, 2)
    t = time.perf_counter()
    app.execute("SELECT post_transfer(%s, %s, 1, 'TRANSFER', 'UPI')", (x, y))
    times.append((time.perf_counter() - t) * 1000)
ck.line("Median time per payment with detection, over 200 payments", True, f"{statistics.median(times):.2f} ms")
bad = own.execute("SELECT count(*) FROM v_balance_check WHERE account_number NOT LIKE 'RACE-%'").fetchone()[0]
ck.line("Every balance still equals its ledger", bad == 0)
ck.finish()
