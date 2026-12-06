"""Step 5b of docs/tasks/nlp-labeling.md: write the LLM labels into the posts table.

Run from the repo root, after `python -m backend.db.load` (posts must already be in the table):
    python -m nlp.save_labels_db

Reads nlp/output/labeled_posts.csv and updates is_relevant, operator, root_causes, switch_intent,
sentiment, segment for each post id. Idempotent. Posts with label_error=true are skipped, so a
re-label can fill them in later. problem_id and embedding are left alone (next pipeline steps).
"""
import csv
import json
import os
import sys

import psycopg

from nlp.label_llm import OUTPUT

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DSN = os.getenv("DATABASE_URL", "postgresql://munsit:munsit@localhost:5432/munsit")
BATCH = 1000
SQL = """
UPDATE posts SET is_relevant = %s, operator = %s, root_causes = %s, switch_intent = %s,
                 sentiment = %s, segment = %s
WHERE id = %s
"""


def rows_from_csv(path=OUTPUT) -> list[tuple]:
    with open(path, encoding="utf-8", newline="") as f:
        labeled = list(csv.DictReader(f))
    return [(r["is_relevant"] == "true", r["operator"] or None, json.loads(r["root_causes"] or "[]"),
             r["switch_intent"] == "true", r["sentiment"] or None, r["segment"] or None, r["id"])
            for r in labeled if r.get("label_error") != "true"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if not OUTPUT.exists():
        raise SystemExit(f"{OUTPUT} not found: run python -m nlp.label_llm first")
    rows = rows_from_csv()
    with psycopg.connect(DSN) as conn, conn.cursor() as cur:
        for i in range(0, len(rows), BATCH):
            cur.executemany(SQL, rows[i:i + BATCH])
        cur.execute("SELECT count(*) FROM posts WHERE is_relevant IS NOT NULL")
        labeled = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM posts")
        total = cur.fetchone()[0]
    print(f"Updated labels for {len(rows)} posts. posts table: {labeled}/{total} labeled.")
    if labeled < len(rows):
        print("Some ids were not in the table: run `python -m backend.db.load` first, then this again.")


if __name__ == "__main__":
    main()
