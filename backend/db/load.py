"""Load the fixtures into Postgres.  Run from the repo root:  python -m backend.db.load

TODO(Platform): also load data/*.csv, nlp/output/labeled_posts.csv and problems.json.
"""
import json
import os

import psycopg

from common import fixtures

DSN = os.getenv("DATABASE_URL", "postgresql://munsit:munsit@localhost:5432/munsit")


def main():
    with psycopg.connect(DSN) as conn, conn.cursor() as cur:
        for p in fixtures.posts():
            cur.execute(
                """INSERT INTO posts (id, source, operator, text, rating, date, area)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING""",
                (p["id"], p["source"], p["operator"], p["text"], p["rating"] or None, p["date"], p["area"] or None),
            )
        problem = fixtures.problem()
        cur.execute(
            "INSERT INTO problems (id, json) VALUES (%s, %s) ON CONFLICT (id) DO UPDATE SET json = EXCLUDED.json",
            (problem["id"], json.dumps(problem, ensure_ascii=False)),
        )
    print("Loaded fixtures.")


if __name__ == "__main__":
    main()
