-- "Newest" snapshot by insertion order, not by the wall clock. `created_at` is `now()`, and the
-- clock can step backwards (an NTP correction, a VM resuming: about 1.9 s observed in Docker), so
-- a row inserted later can carry an earlier `created_at`. The coach's "latest input" read and the
-- snapshot pruning then took an older row for the newest, and pruning could delete the newer one.
-- `seq` is a bigserial (a sequence default): each insert draws the next value, so it only grows.
-- Existing rows are numbered in their old order (`created_at`, then `id`), and the sequence starts
-- after them. It is built by hand because `ADD COLUMN seq bigserial` would number the existing
-- rows in their physical order.
-- `created_at` stays for display.

ALTER TABLE coaching_inputs ADD COLUMN seq bigint;
UPDATE coaching_inputs c SET seq = o.n
  FROM (SELECT id, row_number() OVER (ORDER BY created_at, id) AS n FROM coaching_inputs) o
  WHERE c.id = o.id;
CREATE SEQUENCE coaching_inputs_seq_seq AS bigint OWNED BY coaching_inputs.seq;
SELECT setval('coaching_inputs_seq_seq', coalesce(max(seq), 0) + 1, false) FROM coaching_inputs;
ALTER TABLE coaching_inputs ALTER COLUMN seq SET DEFAULT nextval('coaching_inputs_seq_seq'),
  ALTER COLUMN seq SET NOT NULL;
ALTER TABLE coaching_inputs ADD CONSTRAINT coaching_inputs_seq_key UNIQUE (seq);
DROP INDEX coaching_inputs_latest_idx;
CREATE INDEX coaching_inputs_latest_idx ON coaching_inputs (account_id, time_class, seq DESC);

ALTER TABLE report_runs ADD COLUMN seq bigint;
UPDATE report_runs r SET seq = o.n
  FROM (SELECT id, row_number() OVER (ORDER BY created_at, id) AS n FROM report_runs) o
  WHERE r.id = o.id;
CREATE SEQUENCE report_runs_seq_seq AS bigint OWNED BY report_runs.seq;
SELECT setval('report_runs_seq_seq', coalesce(max(seq), 0) + 1, false) FROM report_runs;
ALTER TABLE report_runs ALTER COLUMN seq SET DEFAULT nextval('report_runs_seq_seq'),
  ALTER COLUMN seq SET NOT NULL;
ALTER TABLE report_runs ADD CONSTRAINT report_runs_seq_key UNIQUE (seq);
DROP INDEX report_runs_account_idx;
CREATE INDEX report_runs_account_idx ON report_runs (account_id, time_class, seq DESC);
