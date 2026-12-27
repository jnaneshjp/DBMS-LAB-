"""Makes a synthetic Indian bank: normal life, mule rings and innocent look-alikes.

  python scripts/generate_data.py --size small --seed 42
The planted truth goes into the schema eval, which only the evaluation script reads.
"""
import argparse
import random
import time
from datetime import datetime, timedelta, timezone

from common import ROOT, connect

IST = timezone(timedelta(hours=5, minutes=30))
SIZES = {"small": (2000, 60_000, 4), "medium": (5000, 100_000, 40), "full": (30_000, 1_050_000, 40)}
RING_TYPES = ["standard", "slow", "old_accounts", "small_cashout", "no_shared_ids", "all"]
DAYS = 90
EXTERNAL_IN, CASH_OUT = 1, 2
FIRST = "Aarav Arjun Aditya Rohan Karthik Vikram Rahul Suresh Manoj Nikhil Imran Faisal Joseph Harpreet Ananya Priya Divya Sneha Kavita Meena Lakshmi Pooja Neha Ritu Shreya Fatima Ayesha Mary Gurleen Deepa Sanjay Ramesh Ganesh Harish Naveen Tejas Varun Ishaan Nisha Swathi".split()
LAST = "Sharma Verma Gupta Iyer Nair Menon Reddy Rao Naidu Patil Kulkarni Deshmukh Joshi Shah Patel Mehta Singh Gill Khan Ansari Das Ghosh Banerjee Mukherjee Hegde Shetty Gowda Pillai Thomas Fernandes".split()
CITIES = ["Bengaluru", "Mumbai", "Delhi", "Chennai", "Hyderabad", "Pune", "Kolkata", "Kochi", "Jaipur", "Lucknow", "Mysuru", "Indore"]
HOURS = [1, 1, 0, 0, 0, 1, 3, 6, 9, 10, 11, 11, 12, 11, 9, 9, 10, 12, 13, 13, 11, 7, 4, 2]  # busier by day than at night


class Bank:
    """Collects people and planned payments, then plays the payments in time order."""

    def __init__(self, seed, end):
        self.r = random.Random(seed)
        self.start, self.end = end - timedelta(days=DAYS), end
        self.customers, self.phones, self.customer_phones = [], [], []
        self.devices, self.ips, self.account_devices, self.account_ips = [], {}, [], []
        self.accounts, self.plan = [], []
        self.rings, self.ring_accounts, self.benign = [], [], {}
        self.theft_txn = {}

    def when(self, day):
        """A believable moment on that day of the 90."""
        r = self.r
        return self.start + timedelta(days=day, hours=r.choices(range(24), HOURS)[0], seconds=r.randrange(3600))

    def device(self):
        self.devices.append((len(self.devices) + 1, f"fp-{self.r.getrandbits(40):010x}", *self.r.choice(
            [("PHONE", "Android"), ("PHONE", "Android"), ("PHONE", "iOS"), ("LAPTOP", "Windows")])))
        return len(self.devices)

    def ip(self):
        while True:
            ip = f"10.{self.r.randrange(256)}.{self.r.randrange(256)}.{self.r.randrange(1, 255)}"
            if ip not in self.ips:
                self.ips[ip] = (ip, self.r.choice(CITIES), "India", self.r.random() < 0.02)
                return ip

    def phone(self):
        self.phones.append((f"9{self.r.randrange(10**4):04d}{len(self.phones):05d}", self.r.random() < 0.9))
        return self.phones[-1][0]

    def person(self, opened, kind="SAVINGS", devices=None, phones=None, ips=None):
        """One customer with one account. Returns the account id."""
        r, cid = self.r, len(self.customers) + 1
        first, last, aid = r.choice(FIRST), r.choice(LAST), cid + 10
        self.customers.append((cid, first, last, f"{first}.{last}.{cid}@example.in".lower(),
                               "VERIFIED" if r.random() < 0.9 else "PENDING", opened))
        self.accounts.append([aid, f"70{r.randrange(10**4):04d}{cid:06d}", cid, kind, opened])
        for i, p in enumerate(phones or [self.phone() for _ in range(r.choice([1, 1, 2]))]):
            self.customer_phones.append((cid, p, opened.date(), i == 0))
        seen = max(opened, self.start)
        for table, ids in ((self.account_devices, devices or [self.device() for _ in range(r.choice([1, 1, 2]))]),
                           (self.account_ips, ips or [self.ip() for _ in range(r.choice([1, 2, 3]))])):
            for x in ids:
                a, b = sorted(seen + (self.end - seen) * r.random() for _ in range(2))
                table.append((aid, x, a, b))
        return aid

    def pay(self, at, src, dst, amount, kind="TRANSFER", channel="UPI", tag=None):
        """Plans a payment. An amount below 1 means that share of the balance at that moment."""
        self.plan.append((at, len(self.plan), src, dst, amount, kind, channel, tag))

    # ---- normal life ----
    def normal_life(self, n_people, n_payments):
        r = self.r
        shops = [self.person(self.start - timedelta(days=r.randrange(200, 2000)), "CURRENT") for _ in range(max(20, n_people // 33))]
        wholesalers = [self.person(self.start - timedelta(days=2000), "CURRENT") for _ in range(8)]
        people, family_device = [], None
        for i in range(n_people - len(shops) - len(wholesalers)):
            opened = self.start - timedelta(days=r.randrange(60, 3000)) if r.random() < 0.95 else self.when(r.randrange(80))
            family_device = family_device if family_device and r.random() < 0.5 else (self.device() if r.random() < 0.05 else None)
            people.append((self.person(opened, devices=[family_device, self.device()] if family_device else None), opened))
        weights = [1 / (i + 3) for i in range(len(shops))]
        for i, s in enumerate(shops):
            daily = i % 4 == 3  # these empty their account every evening
            if daily:
                self.benign[s] = "SHOP_EMPTIES_DAILY"
            boss = r.choice(wholesalers)
            for day in range(1, DAYS):
                if daily or day % 7 == i % 7:
                    self.pay(self.start + timedelta(days=day, hours=22, minutes=r.randrange(60)), s, boss, 0.97 if daily else 0.85, channel="NEFT")
        ids = [p for p, _ in people]
        per_person = n_payments / len(people) - 4
        special = r.sample([p for p in people if p[1] < self.start], len(people) // 45)
        passers, poolers = special[:len(special) * 2 // 3], special[len(special) * 2 // 3:]
        skip_salary = {p for p, _ in special}
        for aid, opened in people:
            first_day = max(0, (opened - self.start).days + 1)
            t0 = max(self.start, opened) + timedelta(minutes=r.randrange(5, 60))
            self.pay(t0, EXTERNAL_IN, aid, r.randrange(5, 60) * 1000, "DEPOSIT", "NEFT")
            salary, payday = int(min(180, max(12, r.lognormvariate(3.6, 0.5)))) * 1000, r.randrange(5)
            if aid not in skip_salary:
                for month in range(3):
                    if month * 30 + payday >= first_day:
                        self.pay(self.when(month * 30 + payday), EXTERNAL_IN, aid, salary, "DEPOSIT", "NEFT")
            friends = r.sample(ids, 5)
            for _ in range(max(0, int(r.gauss(per_person, per_person / 4) * (DAYS - first_day) / DAYS * 1.04))):
                at, x = self.when(r.randrange(first_day, DAYS)), r.random()
                if x < 0.68:
                    self.pay(at, aid, r.choices(shops, weights)[0], int(min(6000, max(20, r.lognormvariate(5.5, 0.9)))))
                elif x < 0.90:
                    to = r.choice(friends)
                    if to != aid:
                        self.pay(at, aid, to, r.randrange(1, 60) * 100, channel=r.choice(["UPI", "UPI", "IMPS"]))
                else:
                    self.pay(at, aid, CASH_OUT, r.randrange(1, 20) * 500, "WITHDRAWAL", "ATM")
        self.look_alikes(passers, poolers, ids)

    def look_alikes(self, passers, poolers, ids):
        """Innocent people who behave a little like a mule."""
        r = self.r
        for aid, _ in passers:
            self.benign[aid] = "PASSES_SALARY_ON"
            payees, salary, payday = r.sample([i for i in ids if i != aid], 3), r.randrange(40, 150) * 1000, r.randrange(3, 8)
            for p in payees:  # they paid these people before, too
                self.pay(self.when(1), aid, p, r.randrange(2, 9) * 100)
            for month in range(3):
                at = self.when(month * 30 + payday)
                self.pay(at, EXTERNAL_IN, aid, salary, "DEPOSIT", "NEFT")
                for p, share in zip(payees, (0.45, 0.25, 0.18)):
                    at += timedelta(minutes=r.randrange(5, 18))
                    self.pay(at, aid, p, int(salary * share), channel="IMPS")
        for aid, _ in poolers:
            self.benign[aid] = "FAMILY_POOL"
            family, landlord = r.sample([i for i in ids if i != aid], 4), None
            landlord = family.pop()
            for month in range(3):
                at, total = self.when(month * 30 + 10), 0
                for f in family:
                    share = r.randrange(8, 25) * 1000
                    self.pay(at - timedelta(hours=30), EXTERNAL_IN, f, share + 2000, "DEPOSIT", "NEFT")
                    self.pay(at, f, aid, share)
                    total += share
                    at += timedelta(minutes=r.randrange(2, 12))
                self.pay(at + timedelta(minutes=10), aid, landlord, int(total * 0.95), channel="IMPS")

    # ---- mule rings ----
    def ring(self, ring_id, victim, ring_type):
        r, every = self.r, ring_type == "all"
        slow, old = every or ring_type == "slow", every or ring_type == "old_accounts"
        small, unlinked = every or ring_type == "small_cashout", every or ring_type == "no_shared_ids"
        theft = self.when(r.randrange(20, DAYS - 3))
        amount, n = r.randrange(150, 301) * 1000, r.randint(2, 4)
        shared = {"devices": [self.device()], "phones": [self.phone()], "ips": [self.ip()]}

        def mule():
            opened = theft - (timedelta(days=r.randrange(60, 300)) if old else timedelta(days=r.uniform(1, 10)))
            use = {} if unlinked else {k: v for k, v in shared.items() if r.random() < 0.6}
            return self.person(opened, **use)

        def pause(low, high):
            return timedelta(hours=r.uniform(2, 6)) if slow else timedelta(minutes=r.uniform(low, high))

        first, middle, collector = mule(), [mule() for _ in range(n)], mule()
        self.rings.append([ring_id, ring_type, victim, amount, theft])
        self.ring_accounts += [(first, ring_id, "FIRST")] + [(m, ring_id, "MIDDLE") for m in middle] + [(collector, ring_id, "COLLECTOR")]
        self.pay(theft - timedelta(hours=20), EXTERNAL_IN, victim, amount + 5000, "DEPOSIT", "NEFT")
        self.pay(theft, EXTERNAL_IN if victim is None else victim, first, amount, channel="IMPS", tag=ring_id)
        cuts = [r.uniform(0.8, 1.2) for _ in range(n)]
        left, total, last = int(amount * r.uniform(0.95, 0.99)), 0, theft
        leave = theft + pause(5, 15)
        for m, cut in zip(middle, cuts):
            part = int(left * cut / sum(cuts) / 100) * 100
            sent = leave + timedelta(minutes=r.uniform(0, 5))
            self.pay(sent, first, m, part, channel="IMPS", tag="ring")
            onward, arrives = int(part * r.uniform(0.97, 0.995) / 100) * 100, sent + pause(15, 60)
            self.pay(arrives, m, collector, onward, channel="IMPS", tag="ring")
            total, last = total + onward, max(last, arrives)
        at, low, high = last + pause(5, 20), *((150, 400) if small else (450, 500))
        while total >= low * 100:
            cash = min(r.randrange(low, high) * 100, total // 100 * 100)
            self.pay(at, collector, CASH_OUT, cash, "WITHDRAWAL", "ATM", tag="ring")
            total, at = total - cash, at + timedelta(minutes=r.uniform(4, 25))

    # ---- play everything in time order ----
    def play(self):
        self.plan.sort()
        balance, txns = {a[0]: 0 for a in self.accounts}, []
        balance[EXTERNAL_IN] = balance[CASH_OUT] = 0
        for at, _, src, dst, amount, kind, channel, tag in self.plan:
            if amount < 1:
                amount = int(balance[src] * amount)
            if amount < 1 or at >= self.end or (src != EXTERNAL_IN and balance[src] < amount):
                if tag and at < self.end:
                    raise RuntimeError("a planted payment could not be made")
                continue  # not enough money, so this person simply does not pay
            balance[src] -= amount
            balance[dst] += amount
            txns.append((len(txns) + 1, src, dst, amount, kind, channel, "POSTED", at))
            if isinstance(tag, int):
                self.theft_txn[tag] = len(txns)
        return balance, txns


def build(size="small", seed=42, ring_type="standard", end=None):
    n_people, n_payments, n_rings = SIZES[size]
    end = end or datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    bank = Bank(seed, end)
    bank.normal_life(n_people, n_payments)
    old = [a[0] for a in bank.accounts if a[3] == "SAVINGS" and a[4] < bank.start and a[0] not in bank.benign]
    for i, victim in enumerate(bank.r.sample(old, n_rings), 1):
        bank.ring(i, victim, ring_type)
    balance, txns = bank.play()
    return bank, balance, txns


def load(conn, bank, balance, txns):
    """Loads everything with COPY in one transaction."""
    def copy(table, cols, rows):
        with cur.copy(f"COPY {table} ({cols}) FROM STDIN") as cp:
            for row in rows:
                cp.write_row(row)

    with conn.transaction(), conn.cursor() as cur:
        if cur.execute("SELECT EXISTS (SELECT 1 FROM customer)").fetchone()[0]:
            raise SystemExit("The database already has data. Run: python scripts/setup_db.py --reset")
        for ix in ("txn_from_time", "txn_to_time", "ledger_account"):
            cur.execute(f"DROP INDEX IF EXISTS {ix}")  # rebuilt below: faster than filling them row by row
        # Bulk load only: our own triggers are off, and the query below proves every payment balances.
        for t in ("txn", "ledger_entry"):
            cur.execute(f"ALTER TABLE {t} DISABLE TRIGGER USER")
        copy("customer", "customer_id, first_name, last_name, email, kyc_status, created_at", bank.customers)
        copy("phone", "phone_number, is_verified", bank.phones)
        copy("customer_phone", "customer_id, phone_number, registered_on, is_primary", bank.customer_phones)
        copy("device", "device_id, fingerprint, device_type, os", bank.devices)
        copy("ip_address", "ip, city, country, is_vpn", bank.ips.values())
        copy("account", "account_id, account_number, customer_id, account_type, opened_at, balance",
             ((*a, balance[a[0]]) for a in bank.accounts))
        for sid in (EXTERNAL_IN, CASH_OUT):
            cur.execute("UPDATE account SET balance = %s WHERE account_id = %s", (balance[sid], sid))
        copy("account_device", "account_id, device_id, first_seen, last_seen", bank.account_devices)
        copy("account_ip", "account_id, ip, first_seen, last_seen", bank.account_ips)
        copy("txn", "txn_id, from_account, to_account, amount, txn_type, channel, status, created_at", txns)
        copy("ledger_entry", "txn_id, entry_no, account_id, entry_type, amount",
             (row for t in txns for row in ((t[0], 1, t[1], "DEBIT", t[3]), (t[0], 2, t[2], "CREDIT", t[3]))))
        copy("eval.gt_ring", "ring_id, ring_type, victim_account, amount, started_at, theft_txn",
             ((*x, bank.theft_txn[x[0]]) for x in bank.rings))
        copy("eval.gt_account", "account_id, ring_id, role", bank.ring_accounts)
        copy("eval.gt_benign", "account_id, kind", bank.benign.items())
        for t in ("txn", "ledger_entry"):
            cur.execute(f"ALTER TABLE {t} ENABLE TRIGGER USER")
        for t, c in (("customer", "customer_id"), ("account", "account_id"), ("device", "device_id"), ("txn", "txn_id")):
            cur.execute(f"SELECT setval(pg_get_serial_sequence('{t}', '{c}'), (SELECT max({c}) FROM {t}))")
        cur.execute((ROOT / "db" / "09_indexes.sql").read_text(encoding="utf-8"))
        bad = cur.execute("""
            SELECT count(*) FROM txn t LEFT JOIN (
              SELECT txn_id, sum(amount) FILTER (WHERE entry_type = 'DEBIT') AS debit,
                     sum(amount) FILTER (WHERE entry_type = 'CREDIT') AS credit
              FROM ledger_entry GROUP BY txn_id) l USING (txn_id)
            WHERE l.debit IS DISTINCT FROM t.amount OR l.credit IS DISTINCT FROM t.amount""").fetchone()[0]
        if bad:
            raise SystemExit(f"{bad} payments do not balance, so nothing was loaded")
    conn.execute("ANALYZE")
    return bad


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", choices=SIZES, default="small")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--ring-type", choices=RING_TYPES, default="standard")
    p.add_argument("--db", default=None, help="another database, used by the evaluation")
    a = p.parse_args()
    t = time.time()
    data = build(a.size, a.seed, a.ring_type)
    with connect(db=a.db, autocommit=True) as conn:
        bad = load(conn, *data)
    bank, _, txns = data
    print(f"{len(bank.customers):,} customers, {len(txns):,} payments, {len(bank.rings)} rings, "
          f"{len(bank.benign)} innocent look-alikes in {time.time() - t:.0f} s. Unbalanced payments: {bad}")


if __name__ == "__main__":
    main()
