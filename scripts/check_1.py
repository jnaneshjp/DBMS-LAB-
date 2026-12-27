"""Checks Prompt 1: constraints, payments, retries and the race."""
import uuid

import race
from common import Checks, connect

CASH_OUT = 2
ck = Checks()
conn = connect(autocommit=True)
one = lambda q, *p: conn.execute(q, p).fetchone()[0]
PAY = "SELECT post_transfer(%s, %s, %s, 'TRANSFER', 'UPI', %s)"

n = one("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'")
ck.line("There are exactly 19 tables", n == 19, n)

a, b = [r[0] for r in conn.execute("""SELECT account_id FROM account
    WHERE account_type = 'SAVINGS' AND status = 'ACTIVE' AND account_number LIKE '70%' AND balance - held_amount > 5000
    ORDER BY account_id LIMIT 2""")]


def unbalanced():
    t = conn.execute("""INSERT INTO txn (from_account, to_account, amount, txn_type, channel)
        VALUES (%s, %s, 10000, 'TRANSFER', 'UPI') RETURNING txn_id""", (a, b)).fetchone()[0]
    conn.execute("INSERT INTO ledger_entry VALUES (%s, 1, %s, 'DEBIT', 10000), (%s, 2, %s, 'CREDIT', 9000)", (t, a, t, b))
    print("      both inserts were accepted, so the refusal below comes from COMMIT")


def frozen():
    conn.execute("UPDATE account SET status = 'FROZEN' WHERE account_id = %s", (a,))
    conn.execute(PAY, (a, b, 10, None))


ck.refused("An unbalanced payment fails at COMMIT", conn, unbalanced, "is not balanced")
ck.refused("UPDATE on txn fails", conn, lambda: conn.execute("UPDATE txn SET amount = 1 WHERE txn_id = 1"), "append-only")
ck.refused("DELETE on txn fails", conn, lambda: conn.execute("DELETE FROM txn WHERE txn_id = 1"), "append-only")
ck.refused("An overdraft fails", conn, lambda: conn.execute(PAY, (a, b, 99_999_999, None)), "P0001")
ck.refused("Paying from a FROZEN account fails", conn, frozen, "P0002")
ck.line("The frozen test left the account ACTIVE", one("SELECT status FROM account WHERE account_id = %s", a) == "ACTIVE")

key = "check-" + uuid.uuid4().hex[:8]
before = one("SELECT count(*) FROM txn")
ids = {one(PAY, a, b, 25, key) for _ in range(5)}
ck.line("The same key five times gives one payment", len(ids) == 1 and one("SELECT count(*) FROM txn") == before + 1)
ck.refused("The same key with another amount is refused", conn, lambda: conn.execute(PAY, (a, b, 26, key)), "P0003")

r = {m: race.run(m) for m in ("none", "lock", "ser")}
show = lambda x: f"allowed {x['allowed']}, retries {x['retries']}, stored {x['stored']}, ledger {x['ledger']}, created {x['created']}"
ck.line("No lock allows far more than 10", r["none"]["allowed"] > 20 and r["none"]["created"] > 0, show(r["none"]))
ck.line("A row lock allows exactly 10", r["lock"]["allowed"] == 10 and r["lock"]["created"] == 0, show(r["lock"]))
ck.line("SERIALIZABLE allows exactly 10", r["ser"]["allowed"] == 10 and r["ser"]["created"] == 0, show(r["ser"]))

bad = [x[0] for x in conn.execute("SELECT account_number FROM v_balance_check")]
ck.line("v_balance_check is empty, apart from RACE- accounts", all(x.startswith("RACE-") for x in bad), f"{len(bad)} RACE- rows")
ck.line("v_balance_check catches the lost update",
        one("SELECT count(*) FROM v_balance_check WHERE account_id = %s", r["none"]["account_id"]) == 1)
ck.finish()
