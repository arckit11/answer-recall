-- JSON is stored as text. See BUILD_PLAN.md 3.6.
CREATE TABLE IF NOT EXISTS snapshot (
  id text PRIMARY KEY, commit_sha text NOT NULL UNIQUE,
  as_of text NOT NULL, position int NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS chunk (  -- one row per distinct text, shared by snapshots
  hash text PRIMARY KEY,            -- of embed_text, so one row never serves two headings
  body_hash text NOT NULL,          -- of the body alone: equal means the text did not change
  body text NOT NULL, embed_text text NOT NULL,
  token_count int NOT NULL, embedding blob,  -- 384 float32
  sentences text NOT NULL            -- JSON list, numbered from 1
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunk_words
  USING fts5(hash UNINDEXED, embed_text, tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS chunk_term (  -- exact code tokens: --grace-period, spec.replicas
  term text NOT NULL, hash text NOT NULL REFERENCES chunk, PRIMARY KEY (term, hash)
);
CREATE TABLE IF NOT EXISTS section (     -- where a text lives in one snapshot
  id integer PRIMARY KEY, snapshot_id text NOT NULL REFERENCES snapshot,
  path text NOT NULL, anchor text NOT NULL, part int NOT NULL DEFAULT 0,
  heading_trail text NOT NULL, url text NOT NULL,
  chunk_hash text NOT NULL REFERENCES chunk,
  UNIQUE (snapshot_id, path, anchor, part)
);
CREATE TABLE IF NOT EXISTS run (
  id text PRIMARY KEY, kind text NOT NULL, created_at text NOT NULL DEFAULT CURRENT_TIMESTAMP,
  git_sha text NOT NULL, git_dirty integer NOT NULL, config text NOT NULL,
  config_hash text NOT NULL, dataset_hash text, snapshot_id text REFERENCES snapshot,
  is_fake_model integer NOT NULL, status text NOT NULL
);
CREATE TABLE IF NOT EXISTS trace (
  id text PRIMARY KEY, run_id text REFERENCES run, case_id text, repeat int,
  question text NOT NULL, snapshot_id text NOT NULL REFERENCES snapshot,
  outcome text NOT NULL, answer text, input_tokens int NOT NULL DEFAULT 0,
  output_tokens int NOT NULL DEFAULT 0, seed int,
  latency_ms int NOT NULL DEFAULT 0, created_at text NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS step (
  trace_id text NOT NULL REFERENCES trace ON DELETE CASCADE, n int NOT NULL,
  kind text NOT NULL CHECK (kind IN ('model','tool','check')), name text NOT NULL,
  input text, output text, error text, latency_ms int NOT NULL,
  input_tokens int, output_tokens int, PRIMARY KEY (trace_id, n)
);
CREATE TABLE IF NOT EXISTS grade (
  trace_id text NOT NULL REFERENCES trace ON DELETE CASCADE, grader text NOT NULL,
  family text NOT NULL, passed integer, score real, reason text NOT NULL,
  method text NOT NULL CHECK (method IN ('rule','model','human')),
  PRIMARY KEY (trace_id, grader)
);
CREATE TABLE IF NOT EXISTS ledger_answer (
  id text PRIMARY KEY, trace_id text NOT NULL REFERENCES trace, question text NOT NULL,
  question_embedding blob, snapshot_id text NOT NULL REFERENCES snapshot,
  status text NOT NULL DEFAULT 'current'
    CHECK (status IN ('current','flagged','corrected','withdrawn')),
  supersedes text REFERENCES ledger_answer
);
CREATE TABLE IF NOT EXISTS ledger_quote (
  answer_id text NOT NULL REFERENCES ledger_answer ON DELETE CASCADE, claim_no int NOT NULL,
  path text NOT NULL, anchor text NOT NULL, chunk_hash text NOT NULL REFERENCES chunk,
  quote text NOT NULL, PRIMARY KEY (answer_id, claim_no, chunk_hash, quote)
);
CREATE TABLE IF NOT EXISTS recall_item (
  id integer PRIMARY KEY, answer_id text NOT NULL REFERENCES ledger_answer,
  to_snapshot text NOT NULL REFERENCES snapshot, trigger text NOT NULL,
  verdict text NOT NULL, reason text NOT NULL, evidence text NOT NULL, draft text,
  decision text CHECK (decision IN ('approved','dismissed')), decided_at text,
  UNIQUE (answer_id, to_snapshot)
);
CREATE TABLE IF NOT EXISTS gpu_job (
  id text PRIMARY KEY, purpose text NOT NULL, git_sha text NOT NULL, status text NOT NULL,
  started_at text, ended_at text, gpu_hours real
);
CREATE INDEX IF NOT EXISTS section_lookup_idx ON section (snapshot_id, chunk_hash);
CREATE INDEX IF NOT EXISTS section_page_idx ON section (snapshot_id, path, anchor);
