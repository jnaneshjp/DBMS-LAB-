"""100 withdrawals of 100 rupees from an account that holds 1,000, sent by 40 threads.

none: read, think 50 ms, write the new balance worked out in Python (a lost update)
lock: the same, but the read is SELECT ... FOR UPDATE
ser:  the same under SERIALIZABLE, and try again when PostgreSQL answers 40001
"""
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from psycopg import ClientCursor, IsolationLevel, errors

from common import connect

CASH_OUT = 2


def new_account(conn):
    with conn.transaction():
        conn.execute("SET LOCAL app.setup_mode = 'on'")
        customer = conn.execute("""
            INSERT INTO customer (first_name, last_name, email) VALUES ('Race', 'Tester', 'race@example.in')
            ON CONFLICT (email) DO UPDATE SET email = excluded.email RETURNING customer_id""").fetchone()[0]
        acc = conn.execute("""
            INSERT INTO account (account_number, customer_id, account_type)
            VALUES ('RACE-' || nextval(pg_get_serial_sequence('account', 'account_id')), %s, 'WALLET')
            RETURNING account_id""", (customer,)).fetchone()[0]
        conn.execute("SELECT post_transfer(1, %s, 1000, 'DEPOSIT', 'NEFT')", (acc,))
    return acc


def withdraw(conn, acc, mode, log=None):
    """One withdrawal in one transaction. True when the money was paid out."""
    def do(query, params):
        if log is not None:  # keep the exact text, so the page can show it
            log.append(ClientCursor(conn).mogrify(query, params) + ";")
        return conn.execute(query, params)

    with conn.transaction():
        conn.execute("SET LOCAL app.setup_mode = 'on'")
        lock = " FOR UPDATE" if mode == "lock" else ""
        balance = do(f"SELECT balance FROM account\nWHERE account_id = %s{lock}", (acc,)).fetchone()[0]
        if balance < 100:
            return False
        time.sleep(0.05)
        txn = do("INSERT INTO txn (from_account, to_account, amount, txn_type, channel)\n"
                 "VALUES (%s, %s, 100, 'WITHDRAWAL', 'ATM') RETURNING txn_id", (acc, CASH_OUT)).fetchone()[0]
        do("INSERT INTO ledger_entry VALUES\n  (%s, 1, %s, 'DEBIT', 100), (%s, 2, %s, 'CREDIT', 100)", (txn, acc, txn, CASH_OUT))
        do("UPDATE account SET balance = %s\nWHERE account_id = %s", (balance - 100, acc))
        do("UPDATE account SET balance = balance + 100\nWHERE account_id = %s", (CASH_OUT,))
    return True


def run(mode):
    if mode not in ("none", "lock", "ser"):
        raise ValueError("mode must be none, lock or ser")
    mine, opened, retries, paid_log = threading.local(), [], [], []

    def request(_):
        if not hasattr(mine, "conn"):  # one connection per thread
            mine.conn = connect(autocommit=True)
            opened.append(mine.conn)
            if mode == "ser":
                mine.conn.isolation_level = IsolationLevel.SERIALIZABLE
        while True:
            try:
                log = []
                paid = withdraw(mine.conn, acc, mode, log)
                if paid:
                    paid_log.append(log)
                return paid
            except errors.SerializationFailure:  # SQLSTATE 40001
                retries.append(1)

    with connect(autocommit=True) as conn:
        acc = new_account(conn)
        try:
            with ThreadPoolExecutor(40) as pool:
                results = list(pool.map(request, range(100)))
        finally:
            for c in opened:
                c.close()
        stored, ledger = conn.execute("""
            SELECT a.balance, sum(CASE entry_type WHEN 'CREDIT' THEN amount ELSE -amount END)
            FROM account a JOIN ledger_entry USING (account_id)
            WHERE account_id = %s GROUP BY a.balance""", (acc,)).fetchone()
    return {"mode": mode, "account_id": acc, "allowed": sum(results), "refused": 100 - sum(results),
            "retries": len(retries), "stored": stored, "ledger": ledger, "created": stored - ledger,
            "sql": "\n".join(["BEGIN ISOLATION LEVEL SERIALIZABLE;" if mode == "ser" else "BEGIN;", *paid_log[0], "COMMIT;"])}


if __name__ == "__main__":
    for m in sys.argv[1:] or ("none", "lock", "ser"):
        print({k: str(v) for k, v in run(m).items() if k != "sql"})
