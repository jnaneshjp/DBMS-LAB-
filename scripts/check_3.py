"""Checks Prompt 3: MongoDB events and every API endpoint, on a real server at port 8011."""
import faulthandler
import json
import subprocess
import sys
import threading
import time

import httpx
import uvicorn

import events
import theft
from common import ROOT, Checks, connect

sys.path.insert(0, str(ROOT / "app"))
import main  # noqa: E402

faulthandler.dump_traceback_later(100, exit=True)  # never hang: show where it stopped, then end
ck = Checks()
own = connect(autocommit=True)
one = lambda q, *p: own.execute(q, p).fetchone()[0]
server = uvicorn.Server(uvicorn.Config(main.app, port=8011, log_level="warning", timeout_graceful_shutdown=2))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.05)
web = httpx.Client(base_url="http://127.0.0.1:8011", timeout=60)
no_sql = []


def call(method, path, user="kavya", expect=200, **body):
    x = web.request(method, path, headers={"X-User": user}, json=body or None)
    d = x.json()
    if x.status_code != expect:
        ck.line(f"{method} {path}", False, f"{x.status_code} {d}")
    if "sql" not in d or "ms" not in d or (expect == 200 and not d["sql"] and path not in ("/api/results", "/api/lab/untamper")):
        no_sql.append(path)
    return d


events.add_missing(own)
s = call("GET", "/api/status")
ck.line("Status: balances right, audit chain intact, MongoDB on", not s["balance_errors"] and s["audit_ok"] and s["mongodb"], {k: s[k] for k in ("accounts", "payments")})
t = call("GET", "/api/schema")["tables"]
kinds = [x["kind"] for x in t.values()]
counts = (len(t), kinds.count("link"), kinds.count("weak"))
ck.line("The schema has 19 tables, 4 relationships and 2 weak entities", counts == (19, 4, 2), counts)

# ---- the theft, while a page listens to the stream ----
seen = []


def listen():
    with httpx.stream("GET", "http://127.0.0.1:8011/api/stream", timeout=60) as x:
        for line in x.iter_lines():
            if line.startswith("data: {\""):
                seen.append(json.loads(line[6:]))
            elif line == "event: ready":
                ready.set()


ready = threading.Event()
threading.Thread(target=listen, daemon=True).start()
ready.wait(10)
ck.line("A new run starts at step 0", call("POST", "/api/theft/new")["step"] == 0)
early = call("GET", "/api/lab/detect/M1")
ck.line("Before step 3, detect says it is not ready", early["ready"] is False)
call("POST", "/api/theft/4", expect=409)
for n in range(1, 7):
    d = call("POST", f"/api/theft/{n}")
again = call("GET", "/api/theft")
score = {}
for x in d["alerts"]:
    score[x["account"]] = max(score.get(x["account"], 0), x["score"])
ck.line("The theft has the right scores", {k: score.get(k) for k in ("M1", "M2", "M3", "M4", "M5")} == {"M1": 85, "M2": 85, "M3": 85, "M4": 85, "M5": 25}, score)
at = lambda k: {a: max(x["score"] for x in d["alerts"] if x["account"] == a and x["step"] <= k) for a in {x["account"] for x in d["alerts"] if x["step"] <= k}}
ck.line("Earlier moments can be shown again", at(1).get("M1") == 25 and at(2).get("M1") == 85 and at(2).get("M2") == 25, {1: at(1), 2: at(2)})
ck.line("Trail, excluded payment, links, hold and four refusals", len(d["trail"]) == 7 and [x["to"] for x in d["excluded"]] == ["Earlier payee"]
        and len(d["links"]) == 2 and d["held"] == 192000 and len(d["refusals"]) == 4, d["refusals"][0]["message"])
ck.line("After a reload the theft is the same", all(again[k] == d[k] for k in ("run", "step", "payments", "alerts", "trail", "held")) and set(again["boards"]) == set("0123456"))
time.sleep(0.5)
ck.line("Alerts arrive through the stream", any(x["account"] == "M1" and x["score"] == 85 for x in seen), f"{len(seen)} alerts")

# ---- the lab ----
for kind, word in (("negative", "amount_must_be_positive"), ("self", "accounts_must_differ"), ("ghost", "account_customer_must_exist"),
                   ("unbalanced", "not balanced"), ("delete", "append-only")):
    d = call("POST", f"/api/lab/break/{kind}")
    ck.line(f"Break attempt '{kind}' is refused", d["refused"] and word in d["message"], d["message"])
d = call("POST", "/api/lab/transfer", crash=True)
ck.line("After a crash, balances and row counts are unchanged", d["before"] == d["after"] and not d["saved"] and "terminat" in d["sql"], d["sql"].splitlines()[-2])
d = call("POST", "/api/lab/transfer", crash=False)
ck.line("Without a crash, 5,000 moves", d["after"]["payer"] == d["before"]["payer"] - 5000 and d["after"]["shop"] == d["before"]["shop"] + 5000)
for m in ("none", "lock", "ser"):
    d = call("POST", f"/api/lab/race/{m}")
    ck.line(f"Race '{m}'", d["allowed"] == 10 if m != "none" else d["allowed"] > 20, f"allowed {d['allowed']}, created {d['created']}")
key = f"check-{time.time_ns()}"
a, b, c = (call("POST", "/api/lab/pay", key=key, amount=x) for x in (2500, 2500, 9000))
ck.line("The same key pays once, another amount is refused", a["isNew"] and not b["isNew"] and a["txn"] == b["txn"] and "already used" in c["error"], c["error"])
for name, want in (("M1", 85), ("M5", 25), ("Asha", 35)):
    d = call("GET", f"/api/lab/detect/{name}")
    ck.line(f"Detect {name}", d["score"] == want, f"{d['score']}, running totals {[x['running'] for x in d['rows']]}")
rounds = [len(call("GET", f"/api/lab/trace/{i}")["rows"]) for i in range(4)]
ck.line("The trace grows round by round", rounds == [1, 4, 7, 11], rounds)
wrong = call("GET", "/api/lab/trace/3?time_rule=false")["rows"]
ck.line("Without the time rule the earlier payee is blamed", any(x["to"] == "Earlier payee" for x in wrong))
ck.line("All six rules are listed", len(call("GET", "/api/lab/rules")["rules"]) == 6)
d = call("POST", "/api/lab/rule", code="PASS_THROUGH")
ck.line("PASS_THROUGH finds M1 to M4 and Asha", d["hits"] == ["M1", "M2", "M3", "M4", "Asha"], d["hits"])
d = call("POST", "/api/lab/rule", code="PAID_BY_HIGH")
ck.line("PAID_BY_HIGH finds M2 to M4", d["hits"] == ["M2", "M3", "M4"], d["hits"])
d = call("POST", "/api/lab/rule", code="X'; DROP TABLE txn; --")
ck.line("An SQL injection is refused", "unknown rule" in d["error"], d["error"])
off, on = call("POST", "/api/lab/index/off"), call("POST", "/api/lab/index/on")
ck.line("Without the index PostgreSQL reads the whole table", off["plan"] == "Seq Scan" and off["blocks_read"] >= off["blocks_total"], f"{off['blocks_read']} of {off['blocks_total']} blocks, {off['time_ms']} ms")
ck.line("With the index it reads a few blocks", on["index"] == "txn_from_time" and on["blocks_read"] < 50, f"{on['plan']}, {on['blocks_read']} blocks, {on['time_ms']} ms")
ck.line("After 'off' the index still exists", one("SELECT to_regclass('txn_from_time') IS NOT NULL"))

# ---- security ----
c = {u: call("GET", "/api/cases", user=u) for u in ("kavya", "rohan", "auditor")}
ids = {u: {x["id"] for x in d["cases"]} for u, d in c.items()}
ck.line("Kavya, Rohan and the auditor get different cases", ids["kavya"] and ids["rohan"] and not ids["kavya"] & ids["rohan"]
        and len(ids["auditor"]) == c["kavya"]["total"], {u: len(i) for u, i in ids.items()})
changed = call("POST", "/api/lab/tamper")["log_id"]
found = call("GET", "/api/audit/verify")["first_broken"]
shown = [x["log_id"] for x in call("GET", "/api/audit")["entries"]]
call("POST", "/api/lab/untamper")
ck.line("Tampering is detected and untamper repairs it", found == changed == shown[2] and call("GET", "/api/audit/verify")["first_broken"] is None, f"entry {found}")

# ---- MongoDB ----
d = call("GET", "/api/lab/events")["events"]
ck.line("Three events with three shapes", len({tuple(x) for x in d}) == 3, [x["type"] for x in d])
d = call("GET", "/api/lab/shared-devices")["devices"]
ck.line("M2 and M4 share a device", [x["accounts"] for x in d] == [["M2", "M4"]], d)
call("GET", "/api/results")
ck.line("Every answer has sql and ms", not no_sql, no_sql)

rows = "SELECT account_id, device_id, date_trunc('milliseconds', first_seen), date_trunc('milliseconds', last_seen) FROM account_device ORDER BY 1, 2"
events.sync(own)
with own.transaction(force_rollback=True):  # the test leaves the table as it was
    before = own.execute(rows).fetchall()
    own.execute("DELETE FROM account_device")
    events.sync(own)
    after = own.execute(rows).fetchall()
    second = events.sync(own)
ck.line("account_device can be rebuilt from MongoDB", before == after, f"{len(after)} rows")
ck.line("Running sync twice changes nothing", second == 0, second)
bad = None
try:
    events.collection().insert_one({"account_id": 1, "type": "LOGIN"})
except Exception as e:
    bad = type(e).__name__
ck.line("The validator refuses an event without a time", bad == "WriteError", bad)

docker = lambda verb: subprocess.run(["docker", "compose", verb, "mongo"], cwd=ROOT, capture_output=True, check=True)
docker("stop")
try:
    ck.line("With MongoDB stopped, the status says so", call("GET", "/api/status")["mongodb"] is False)
    call("POST", "/api/theft/new")
    d = call("POST", "/api/theft/1")
    ck.line("With MongoDB stopped, a payment still posts and raises an alert", len(d["payments"]) == 1 and any(x["account"] == "M1" for x in d["alerts"]))
    d = call("GET", "/api/lab/shared-devices", expect=503)
    ck.line("The events page gets a plain message", d["error"].startswith("MongoDB"), d["error"])
finally:
    docker("start")
    for _ in range(40):
        if events.is_on():
            break
        time.sleep(0.25)
    events.add_missing(own)
server.should_exit = True
ck.finish()
