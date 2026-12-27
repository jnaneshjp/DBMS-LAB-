"""Login events in MongoDB. Every event type has different fields, so each event is one document.

  python scripts/events.py          adds missing events, then updates account_device
PostgreSQL stays the only place for money, alerts and cases. Without MongoDB everything else still works.
"""
import os
import random
from datetime import timedelta

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import PyMongoError

from common import connect  # also loads .env

TYPES = ["LOGIN", "PIN_RESET", "PAYEE_ADDED", "SIM_CHANGED"]
VALIDATOR = {"$jsonSchema": {
    "bsonType": "object", "required": ["account_id", "ts", "type"],
    "properties": {"account_id": {"bsonType": ["int", "long"]}, "ts": {"bsonType": "date"}, "type": {"enum": TYPES}}}}
_client = MongoClient(os.environ.get("MONGO_URL", "mongodb://127.0.0.1:27017"),
                      serverSelectionTimeoutMS=700, tz_aware=True)


def database():
    return _client[os.environ.get("MONGO_DATABASE", "fraudtrace")]


def is_on():
    try:
        _client.admin.command("ping")
        return True
    except PyMongoError:
        return False


def collection():
    """The collection login_events, created with its validator and indexes the first time."""
    db = database()
    if "login_events" not in db.list_collection_names():
        db.create_collection("login_events", validator=VALIDATOR)
        db.login_events.create_index([("account_id", ASCENDING), ("ts", DESCENDING)])
        db.login_events.create_index([("device", ASCENDING)])
    return db.login_events


def make(account, ts, kind, device, ip, rnd):
    """One document. Each type adds its own fields."""
    doc = {"account_id": account, "ts": ts, "type": kind, "device": device, "ip": ip}
    if kind == "LOGIN":
        doc |= {"method": rnd.choice(["PIN", "FINGERPRINT"]), "success": rnd.random() < 0.95}
    elif kind == "PIN_RESET":
        doc |= {"verified_by": rnd.choice(["OTP", "DEBIT_CARD"])}
    elif kind == "PAYEE_ADDED":
        doc |= {"payee": {"name": rnd.choice(["Landlord", "Brother", "School", "Shop"]), "bank": rnd.choice(["RVB", "KSB", "NMB"])}}
    else:
        doc |= {"old_sim": f"..{rnd.randrange(10**4):04d}", "new_sim": f"..{rnd.randrange(10**4):04d}"}
    return doc


def add_missing(conn, accounts=None):
    """Creates events from account_device and account_ip for accounts that have none yet."""
    col, docs = collection(), []
    have = set(col.distinct("account_id"))
    rows = conn.execute("""
        SELECT ad.account_id, d.fingerprint, ad.first_seen, ad.last_seen,
               (SELECT host(min(i.ip)) FROM account_ip i WHERE i.account_id = ad.account_id)
        FROM account_device ad JOIN device d USING (device_id)
        WHERE %(ids)s::bigint[] IS NULL OR ad.account_id = ANY (%(ids)s) ORDER BY 1, 2""", {"ids": accounts}).fetchall()
    for account, device, first, last, ip in rows:
        if account in have:
            continue
        rnd = random.Random(f"{account}{device}")
        times = [first, *(first + (last - first) * rnd.random() for _ in range(2)), last]
        for i, ts in enumerate(times):
            kind = "LOGIN" if i in (0, 3) else rnd.choices(TYPES, [70, 10, 15, 5])[0]
            docs.append(make(account, ts, kind, device, ip, rnd))
    if docs:
        col.insert_many(docs)
    return len(docs)


def add_run(conn, run, a, theft_at):
    """Events for a new theft, plus the two that belong to the story."""
    if not is_on():
        return
    add_missing(conn, list(a.values()))
    collection().insert_many([
        {"account_id": a["m4"], "ts": theft_at - timedelta(minutes=10), "type": "PAYEE_ADDED",
         "device": f"d-{run}03", "payee": {"name": "M5", "bank": "RVB"}},
        {"account_id": a["ravi"], "ts": theft_at - timedelta(minutes=47), "type": "SIM_CHANGED",
         "old_sim": "..4410", "new_sim": "..9027", "city": "Pune"}])


def sync(conn):
    """MongoDB groups the events, and PostgreSQL stores first_seen and last_seen. Needs the owner login."""
    groups = collection().aggregate([
        {"$match": {"device": {"$exists": True}}},
        {"$group": {"_id": {"account_id": "$account_id", "device": "$device"},
                    "first": {"$min": "$ts"}, "last": {"$max": "$ts"}}}])
    rows = [(g["_id"]["account_id"], g["_id"]["device"], g["first"], g["last"]) for g in groups]
    # Only rows that really change are written. MongoDB has no microseconds, so we compare milliseconds.
    return conn.execute("""
        INSERT INTO account_device AS ad (account_id, device_id, first_seen, last_seen)
        SELECT e.account_id, d.device_id, e.first_seen, e.last_seen
        FROM unnest(%s::bigint[], %s::text[], %s::timestamptz[], %s::timestamptz[])
             AS e (account_id, fingerprint, first_seen, last_seen)
        JOIN device d USING (fingerprint)
        ON CONFLICT (account_id, device_id) DO UPDATE
        SET first_seen = LEAST(ad.first_seen, excluded.first_seen),
            last_seen = GREATEST(ad.last_seen, excluded.last_seen)
        WHERE excluded.first_seen < date_trunc('milliseconds', ad.first_seen)
           OR excluded.last_seen > ad.last_seen""", [list(c) for c in zip(*rows)]).rowcount


def shared_pipeline(accounts):
    return [
        {"$match": {"account_id": {"$in": accounts}, "device": {"$exists": True}}},
        {"$group": {"_id": "$device", "accounts": {"$addToSet": "$account_id"}, "events": {"$sum": 1}}},
        {"$match": {"accounts.1": {"$exists": True}}}]


def shared_devices(accounts):
    """Devices used by two or more of these accounts."""
    return [{"device": g["_id"], "accounts": sorted(g["accounts"]), "events": g["events"]}
            for g in collection().aggregate(shared_pipeline(accounts))]


if __name__ == "__main__":
    with connect(autocommit=True) as c:
        print(f"{add_missing(c)} events added, {sync(c)} rows of account_device changed")
