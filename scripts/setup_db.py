"""Creates the database, runs db/*.sql in order and loads the sample data.

  python scripts/setup_db.py                  first time
  python scripts/setup_db.py --reset          delete everything in this database and build it again
"""
import argparse
import os

import psycopg
from psycopg import sql

import events
import generate_data
from common import DB, ROOT, connect


def create(db, reset=False):
    """Returns False when the tables are already there and reset is off."""
    with connect(db="postgres", autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db,)).fetchone():
            c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
    with connect(db=db, autocommit=True) as c:
        if c.execute("SELECT to_regclass('public.txn')").fetchone()[0]:
            if not reset:
                return False
            c.execute("DROP SCHEMA IF EXISTS eval CASCADE; DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        with c.transaction():
            for f in sorted((ROOT / "db").glob("*.sql")):
                c.execute(f.read_text(encoding="utf-8"))
        if c.execute("SELECT 1 FROM pg_roles WHERE rolname = 'fraud_app'").fetchone():
            c.execute(sql.SQL("ALTER ROLE fraud_app LOGIN PASSWORD {}").format(sql.Literal(os.environ["PG_APP_PASSWORD"])))
    return True


def old_alerts_and_cases(c):
    """Alerts for the loaded history, and two cases for Rohan from planted rings (one closed)."""
    with c.transaction():
        n = c.execute("SELECT store_old_alerts()").fetchone()[0]
        n += c.execute("SELECT store_paid_by_high()").fetchone()[0]
        c.execute("SELECT set_config('app.investigator_id', '2', true)")
        alerts = c.execute("""SELECT DISTINCT ON (g.ring_id) a.alert_id FROM eval.gt_ring g
            JOIN alert a ON a.txn_id = g.theft_txn AND a.account_id IN (SELECT account_id FROM eval.gt_account)
            ORDER BY g.ring_id, a.alert_id LIMIT 2""").fetchall()
        cases = [c.execute("SELECT open_case(%s, 2)", x).fetchone()[0] for x in alerts]
        c.execute("SELECT add_note(%s, 2, 'Money returned to the victim')", (cases[-1],))
        c.execute("SELECT close_case(%s, 2)", (cases[-1],))
    return n


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reset", action="store_true")
    p.add_argument("--size", choices=generate_data.SIZES, default="small")
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    if not create(DB, a.reset):
        raise SystemExit("The tables already exist. Use --reset to delete everything and build again.")
    data = generate_data.build(a.size, a.seed)
    with connect(autocommit=True) as c:
        generate_data.load(c, *data)
        n = old_alerts_and_cases(c)
        c.execute("ANALYZE")
        if events.is_on():
            events.collection().drop()  # events of the old database
            print(f"{events.add_missing(c):,} login events stored in MongoDB.")
        else:
            print("MongoDB is not running, so there are no login events yet.")
    print(f"{n:,} old alerts and 2 cases stored.")
    print(f"Ready: {len(data[0].customers):,} customers and {len(data[2]):,} payments.")


if __name__ == "__main__":
    main()
