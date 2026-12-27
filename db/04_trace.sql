-- Follows stolen money hop by hop. Concept: WITH RECURSIVE.
-- Say: the first part finds the theft, and the second part joins the result back to txn until nothing new comes.
-- Several paths can reach one payment, so the shares are added, but never above the amount.
CREATE FUNCTION trace_funds(p_txn bigint, p_max_hops int DEFAULT 6, p_window interval DEFAULT '48 hours')
RETURNS TABLE (hop int, txn_id bigint, from_account bigint, to_account bigint,
               amount numeric, created_at timestamptz, stolen numeric)
LANGUAGE sql STABLE AS $$
WITH RECURSIVE trail AS (
  -- start: the theft
  SELECT txn_id, from_account, to_account,
         amount, created_at, 1 AS hop,
         amount::numeric AS stolen
  FROM txn WHERE txn_id = p_txn
  UNION ALL
  -- repeat: later payments out of that account
  SELECT n.txn_id, n.from_account, n.to_account,
         n.amount, n.created_at, t.hop + 1,
         LEAST(n.amount, round(
           n.amount * t.stolen / o.total_out, 2))
  FROM trail t
  JOIN txn n
    ON  n.from_account = t.to_account
    AND n.created_at > t.created_at
    AND n.created_at <= t.created_at + p_window
  CROSS JOIN LATERAL (
    SELECT SUM(x.amount) AS total_out FROM txn x
    WHERE x.from_account = t.to_account
      AND x.created_at > t.created_at
      AND x.created_at <= t.created_at + p_window) o
  WHERE t.hop < p_max_hops
    AND t.to_account NOT IN (SELECT account_id FROM account WHERE account_type = 'SYSTEM')
) CYCLE to_account SET is_cycle USING path
SELECT min(hop), txn_id, from_account, to_account, amount, created_at,
       LEAST(amount, sum(stolen))
FROM trail WHERE NOT is_cycle
GROUP BY txn_id, from_account, to_account, amount, created_at
ORDER BY 1, created_at
$$;

-- Payments that left a traced account before the stolen money came. Concept: join to a function.
-- Say: these are drawn grey, because that money was not stolen.
CREATE FUNCTION excluded_payments(p_txn bigint)
RETURNS TABLE (txn_id bigint, from_account bigint, to_account bigint, amount numeric, created_at timestamptz)
LANGUAGE sql STABLE AS $$
  SELECT t.txn_id, t.from_account, t.to_account, t.amount, t.created_at
  FROM (SELECT f.to_account AS account_id, min(f.created_at) AS arrived
        FROM trace_funds(p_txn) f GROUP BY f.to_account) a
  JOIN txn t ON t.from_account = a.account_id
    AND t.created_at <= a.arrived AND t.created_at > a.arrived - interval '24 hours'
  JOIN account x ON x.account_id = a.account_id AND x.account_type <> 'SYSTEM'
  ORDER BY t.created_at
$$;

-- Accounts that share a device, phone or address. Concept: GROUP BY ... HAVING.
-- Say: anything shared by more than 20 accounts, like office Wi-Fi, tells us nothing, so we ignore it.
CREATE FUNCTION linked_accounts(p_accounts bigint[])
RETURNS TABLE (account_id bigint, linked_account_id bigint, link_type text, shared_value text)
LANGUAGE sql STABLE AS $$
  WITH link AS NOT MATERIALIZED (
    SELECT account_id, 'DEVICE' AS kind, device_id::text AS value FROM account_device
    UNION ALL
    SELECT a.account_id, 'PHONE', c.phone_number FROM customer_phone c JOIN account a USING (customer_id)
    UNION ALL
    SELECT account_id, 'IP', host(ip) FROM account_ip),
  mine AS (SELECT * FROM link WHERE account_id = ANY (p_accounts)),
  small AS (
    SELECT kind, value FROM link
    WHERE (kind, value) IN (SELECT kind, value FROM mine)
    GROUP BY kind, value HAVING count(DISTINCT account_id) BETWEEN 2 AND 20)
  SELECT m.account_id, o.account_id, m.kind, m.value
  FROM mine m
  JOIN small USING (kind, value)
  JOIN link o USING (kind, value)
  WHERE o.account_id <> m.account_id
    AND NOT (o.account_id = ANY (p_accounts) AND o.account_id < m.account_id)
  ORDER BY 3, 1, 2
$$;
