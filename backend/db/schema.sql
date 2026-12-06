-- Munsit schema (contract section 4). Runs automatically on first `docker compose up`.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS posts (
  id            TEXT PRIMARY KEY,
  source        TEXT NOT NULL,
  operator      TEXT,
  text          TEXT NOT NULL,
  rating        INT,
  date          DATE,
  area          TEXT,
  query_type    TEXT,          -- X only: topic, brand, mentions
  video_title   TEXT,          -- YouTube only
  is_relevant   BOOLEAN,
  root_causes   TEXT[],
  switch_intent BOOLEAN,
  sentiment     TEXT,
  segment       TEXT,
  problem_id    TEXT,
  embedding     vector(1024)
);
CREATE INDEX IF NOT EXISTS posts_problem_idx ON posts (problem_id);
CREATE INDEX IF NOT EXISTS posts_embedding_idx ON posts USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS problems (id TEXT PRIMARY KEY, json JSONB NOT NULL);

CREATE TABLE IF NOT EXISTS runs (
  run_id     TEXT PRIMARY KEY,
  problem_id TEXT,
  status     TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS trace_events (
  run_id  TEXT,
  ts      TIMESTAMPTZ,
  agent   TEXT,
  type    TEXT,
  tool    TEXT,
  message TEXT
);

CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, json JSONB NOT NULL, status TEXT);

CREATE TABLE IF NOT EXISTS customers (
  customer_id     TEXT PRIMARY KEY,
  segment         TEXT,
  plan            TEXT,
  area            TEXT,
  consent_contact BOOLEAN
);

CREATE TABLE IF NOT EXISTS recharges (
  customer_id     TEXT,
  date            DATE,
  amount          NUMERIC,
  data_runout_day INT
);

CREATE TABLE IF NOT EXISTS outages (
  id                 TEXT PRIMARY KEY,
  area               TEXT,
  start              TIMESTAMPTZ,
  "end"              TIMESTAMPTZ,
  affected_customers INT
);

CREATE TABLE IF NOT EXISTS notifications (
  id          SERIAL PRIMARY KEY,
  customer_id TEXT,
  payload     JSONB,
  sent_at     TIMESTAMPTZ DEFAULT now()
);
