"""pgvector store + local embeddings (BAAI/bge-small-en-v1.5, 384-d, Hugging Face text-embeddings-inference)."""
from __future__ import annotations

import json
import os
import urllib.request

EMBED_URL = os.environ.get("EMBED_URL", "http://127.0.0.1:18099/v1/embeddings")
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DSN = os.environ.get("PG_DSN", "host=127.0.0.1 port=15499 dbname=mp user=mp password=local-only")


def embed(texts: list[str], query: bool = False) -> list[list[float]]:
    out = []
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # local service, never via a proxy
    for i in range(0, len(texts), 32):
        batch = [(QUERY_PREFIX + t if query else t)[:2000] for t in texts[i:i + 32]]
        req = urllib.request.Request(EMBED_URL, data=json.dumps({"input": batch, "model": EMBED_MODEL}).encode(),
                                     headers={"Content-Type": "application/json"})
        with opener.open(req, timeout=120) as r:
            out += [d["embedding"] for d in json.loads(r.read())["data"]]
    return out


def vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def connect():
    import psycopg  # only needed for a full run, not for the offline report

    conn = psycopg.connect(DSN, autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    return conn


SCHEMA = """
DROP TABLE IF EXISTS a_chunks, b_cases, b_knowledge;
-- System A: one flat vector table, everything goes in.
CREATE TABLE a_chunks (id serial PRIMARY KEY, text text NOT NULL, meta jsonb, emb vector(384));
-- System B, episodic layer: distilled resolved cases (PII-masked).
CREATE TABLE b_cases (id text PRIMARY KEY, thread_id text, intent text, policy_version int,
  problem text, checks text, action text, outcome text, summary text, date date,
  embedding_model text NOT NULL, content_hash text UNIQUE, emb vector(384));
-- System B, curated knowledge layer.
CREATE TABLE b_knowledge (id text PRIMARY KEY, kind text, intent_tags text[], text text NOT NULL,
  source_type text NOT NULL, trust int NOT NULL, version text, valid_from date,
  supersedes text[] DEFAULT '{}', superseded_by text, status text NOT NULL DEFAULT 'active',
  embedding_model text NOT NULL, content_hash text UNIQUE, created_round int DEFAULT 0, emb vector(384));
"""
