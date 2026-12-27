-- Fingerprint of one entry. Concept: SHA-256 over the previous hash plus the contents.
-- Say: the time is written in UTC in a fixed format, so the same entry always gives the same hash.
CREATE FUNCTION audit_hash(p_prev_hash text, p_action text, p_entity_type text, p_entity_id bigint,
                           p_actor bigint, p_payload jsonb, p_logged_at timestamptz) RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT encode(sha256(convert_to(concat_ws('|',
    coalesce(p_prev_hash, 'start'), p_action, p_entity_type,
    coalesce(p_entity_id::text, '-'), coalesce(p_actor::text, '-'), p_payload::text,
    to_char(p_logged_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US')), 'UTF8')), 'hex')
$$;

-- Adds one entry to the chain. Concept: an advisory lock puts writers in a queue.
-- Say: two entries can never both follow the same one, because only one writer enters at a time.
CREATE FUNCTION audit_append(p_action text, p_entity_type text, p_entity_id bigint,
                             p_actor bigint, p_payload jsonb) RETURNS bigint
LANGUAGE plpgsql AS $$
DECLARE v_prev audit_log; v_now timestamptz := clock_timestamp(); v_id bigint;
BEGIN
  PERFORM pg_advisory_xact_lock(4028);
  SELECT * INTO v_prev FROM audit_log ORDER BY log_id DESC LIMIT 1;
  INSERT INTO audit_log (prev_log_id, action, entity_type, entity_id, actor_investigator_id,
                         payload, entry_hash, logged_at)
  VALUES (v_prev.log_id, p_action, p_entity_type, p_entity_id, p_actor, p_payload,
          audit_hash(v_prev.entry_hash, p_action, p_entity_type, p_entity_id, p_actor, p_payload, v_now), v_now)
  RETURNING log_id INTO v_id;
  RETURN v_id;
END $$;

-- Finds the first entry that was changed. Concept: window function LAG.
-- Say: it recomputes every hash and returns NULL when the chain is intact.
CREATE FUNCTION verify_audit_chain() RETURNS bigint
LANGUAGE sql STABLE AS $$
  SELECT MIN(log_id) AS first_broken_entry
  FROM (
    SELECT log_id, prev_log_id, entry_hash,
           LAG(log_id) OVER (ORDER BY log_id) AS real_prev,
           audit_hash(
             LAG(entry_hash) OVER (ORDER BY log_id),
             action, entity_type, entity_id, actor_investigator_id,
             payload, logged_at) AS should_be
    FROM audit_log) x
  WHERE entry_hash <> should_be OR prev_log_id IS DISTINCT FROM real_prev
$$;
