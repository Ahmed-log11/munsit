"""Load data/*.csv and the fixtures into Postgres.  Run from the repo root:  python -m backend.db.load

Idempotent: run it as often as you like.
- posts, customers, outages, problems: upsert on the primary key.
  posts only overwrites the raw columns, so NLP labels / embeddings already in the table survive.
- recharges (no primary key): truncate + insert.

TODO(Platform): also load nlp/output/labeled_posts.csv and problems.json.
"""
import csv
import json
import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import psycopg

from common import fixtures

DSN = os.getenv("DATABASE_URL", "postgresql://munsit:munsit@localhost:5432/munsit")
DATA = Path(__file__).resolve().parents[2] / "data"
BATCH = 1000
RIYADH = timezone(timedelta(hours=3))  # outage times in the CSV are Saudi local time (no DST)


# ---------- value helpers: empty string -> None ----------

def _s(v):
    return v if v not in (None, "") else None


def _int(v):
    return int(v) if v not in (None, "") else None


def _date(v):
    return date.fromisoformat(v) if v not in (None, "") else None


def _ts(v):
    if v in (None, ""):
        return None
    dt = datetime.fromisoformat(v)
    return dt if dt.tzinfo else dt.replace(tzinfo=RIYADH)


def _bool(v):
    if v in (None, ""):
        return None
    return str(v).strip().lower() in ("true", "1", "yes")


def _read_csv(name):
    with open(DATA / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _insert_batches(cur, sql, rows):
    for i in range(0, len(rows), BATCH):
        cur.executemany(sql, rows[i : i + BATCH])


# ---------- tables ----------

POSTS_SQL = """
INSERT INTO posts (id, source, operator, text, rating, date, area, query_type, video_title)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (id) DO UPDATE SET
  source = EXCLUDED.source, operator = EXCLUDED.operator, text = EXCLUDED.text,
  rating = EXCLUDED.rating, date = EXCLUDED.date, area = EXCLUDED.area,
  query_type = EXCLUDED.query_type, video_title = EXCLUDED.video_title
"""


def _post_row(p):
    return (
        p["id"], p["source"], _s(p.get("operator")), p["text"], _int(p.get("rating")),
        _date(p.get("date")), _s(p.get("area")), _s(p.get("query_type")), _s(p.get("video_title")),
    )


def load_posts(cur):
    rows = [_post_row(p) for p in _read_csv("posts.csv")]
    # The fixture problem cites the sample posts (gp_1001, x_2001, ...) as evidence, so keep them.
    rows += [_post_row(p) for p in fixtures.posts()]
    _insert_batches(cur, POSTS_SQL, rows)


def load_customers(cur):
    rows = [
        (c["customer_id"], _s(c["segment"]), _s(c["plan"]), _s(c["area"]), _bool(c["consent_contact"]))
        for c in _read_csv("customers.csv")
    ]
    _insert_batches(cur, """
        INSERT INTO customers (customer_id, segment, plan, area, consent_contact)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (customer_id) DO UPDATE SET
          segment = EXCLUDED.segment, plan = EXCLUDED.plan, area = EXCLUDED.area,
          consent_contact = EXCLUDED.consent_contact
    """, rows)


def load_recharges(cur):
    rows = [
        (r["customer_id"], _date(r["date"]), Decimal(r["amount"]) if r["amount"] else None,
         _int(r["data_runout_day"]))
        for r in _read_csv("recharges.csv")
    ]
    cur.execute("TRUNCATE recharges")
    _insert_batches(cur, """
        INSERT INTO recharges (customer_id, date, amount, data_runout_day) VALUES (%s, %s, %s, %s)
    """, rows)


def load_outages(cur):
    rows = [
        (o["id"], _s(o["area"]), _ts(o["start"]), _ts(o["end"]), _int(o["affected_customers"]))
        for o in _read_csv("outages.csv")
    ]
    _insert_batches(cur, """
        INSERT INTO outages (id, area, start, "end", affected_customers) VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
          area = EXCLUDED.area, start = EXCLUDED.start, "end" = EXCLUDED."end",
          affected_customers = EXCLUDED.affected_customers
    """, rows)


def load_problem(cur):
    problem = fixtures.problem()
    cur.execute(
        "INSERT INTO problems (id, json) VALUES (%s, %s) ON CONFLICT (id) DO UPDATE SET json = EXCLUDED.json",
        (problem["id"], json.dumps(problem, ensure_ascii=False)),
    )


TABLES = ["posts", "customers", "recharges", "outages", "problems"]


def main():
    # One transaction: if any file fails, nothing is half-loaded.
    with psycopg.connect(DSN) as conn, conn.cursor() as cur:
        load_posts(cur)
        load_customers(cur)
        load_recharges(cur)
        load_outages(cur)
        load_problem(cur)
        conn.commit()

        print("Row counts:")
        for t in TABLES:
            cur.execute(f"SELECT count(*) FROM {t}")
            print(f"  {t:<10} {cur.fetchone()[0]:>6}")


if __name__ == "__main__":
    main()
