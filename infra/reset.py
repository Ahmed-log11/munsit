"""Reset Munsit to the demo starting state (Platform track).

    python -m infra.reset --dry-run      # show what would be deleted
    python -m infra.reset                # clear run state on the local DB
    python -m infra.reset --yes-remote   # needed when DATABASE_URL is not localhost (Railway)

Clears ONLY run state:
  runs, trace_events, decisions, notifications
  + LangGraph Postgres checkpoint tables (checkpoints, checkpoint_blobs, checkpoint_writes) if they exist.
Never touches posts, problems, customers, recharges, outages, embeddings or the LLM cache (cache/).

In-memory state (RUNS / CARDS_BY_ID in backend/routes/runs.py, the LangGraph MemorySaver and
RESUME_EVENTS in agents/run.py, the run-id counter) is cleared by RESTARTING the backend.

Idempotent: running it twice gives the same result. Ends with the final counts and a check that
p_validity_28 still has 154 posts.
"""
import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import psycopg

ROOT = Path(__file__).resolve().parents[1]
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

RUN_TABLES = ["runs", "trace_events", "decisions", "notifications"]
CHECKPOINT_TABLES = ["checkpoints", "checkpoint_blobs", "checkpoint_writes"]  # LangGraph PostgresSaver
KEEP_TABLES = ["posts", "problems", "customers", "recharges", "outages"]       # read-only here
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}
DEMO_PROBLEM, DEMO_POSTS = "p_validity_28", 154
NOTIFICATIONS_JSONL = ROOT / "nlp" / "output" / "notifications.jsonl"  # files-mode fallback (not touched)


def existing(cur, tables: list[str]) -> list[str]:
    cur.execute("SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = current_schema() AND table_name = ANY(%s)", (tables,))
    found = {r[0] for r in cur.fetchall()}
    return [t for t in tables if t in found]


def counts(cur, tables: list[str]) -> dict[str, int]:
    out = {}
    for t in tables:
        cur.execute(f'SELECT count(*) FROM "{t}"')
        out[t] = cur.fetchone()[0]
    return out


def show(title: str, values: dict[str, int]) -> None:
    print(title)
    for t, n in values.items():
        print(f"  {t:<18} {n:>7}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="print the counts it would delete, change nothing")
    ap.add_argument("--yes-remote", action="store_true", help="allow a DATABASE_URL that is not localhost")
    args = ap.parse_args()

    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        print("DATABASE_URL is not set (.env or environment).", file=sys.stderr)
        return 2
    url = urlparse(dsn)
    host = url.hostname or ""
    print(f"Database: {host or '(socket)'}:{url.port or 5432}/{url.path.lstrip('/')}")
    if host not in LOCAL_HOSTS and not args.yes_remote:
        print(f"Refusing: DATABASE_URL host '{host}' is not localhost. Pass --yes-remote to reset it.",
              file=sys.stderr)
        return 2

    with psycopg.connect(dsn, connect_timeout=5) as conn:
        cur = conn.cursor()
        cur.execute("SET lock_timeout = '5s'")  # don't hang behind a stuck transaction
        clear = existing(cur, RUN_TABLES + CHECKPOINT_TABLES)
        missing = [t for t in RUN_TABLES if t not in clear]
        if missing:
            print(f"Note: tables not found (skipped): {', '.join(missing)}")
        keep = existing(cur, KEEP_TABLES)

        before = counts(cur, clear)
        show("Run state now (rows that will be deleted):" if not args.dry_run
             else "DRY RUN: rows that would be deleted:", before)
        kept_before = counts(cur, keep)

        if args.dry_run:
            conn.rollback()
        else:
            # TRUNCATE in one statement = atomic; RESTART IDENTITY resets notifications.id.
            # No CASCADE: these tables have no foreign keys, and CASCADE could reach kept tables.
            cur.execute("TRUNCATE " + ", ".join(f'"{t}"' for t in clear) + " RESTART IDENTITY")
            conn.commit()

        after = counts(cur, clear)
        kept_after = counts(cur, keep)
        show("Final counts (run state):", after)
        show("Kept tables (untouched):", kept_after)

        cur.execute("SELECT count(*) FROM posts WHERE problem_id = %s", (DEMO_PROBLEM,))
        demo_posts = cur.fetchone()[0]
        cur.execute("SELECT (json->>'post_count')::int, json->>'level' FROM problems WHERE id = %s",
                    (DEMO_PROBLEM,))
        row = cur.fetchone()

    ok = True
    if kept_after != kept_before:
        print(f"ERROR: kept tables changed: {kept_before} -> {kept_after}", file=sys.stderr)
        ok = False
    if not args.dry_run and any(after.values()):
        print(f"ERROR: run state not empty after reset: {after}", file=sys.stderr)
        ok = False
    print(f"Check: posts with problem_id={DEMO_PROBLEM}: {demo_posts} (expected {DEMO_POSTS})"
          f" -> {'OK' if demo_posts == DEMO_POSTS else 'FAIL'}")
    if demo_posts != DEMO_POSTS:
        ok = False
    if row is None:
        print(f"WARNING: no '{DEMO_PROBLEM}' row in the problems table (run python -m nlp.build_problems)")
        ok = False
    else:
        print(f"Check: problems.{DEMO_PROBLEM} post_count={row[0]} level={row[1]}"
              f" -> {'OK' if row[0] == DEMO_POSTS and row[1] else 'FAIL'}")
        ok = ok and row[0] == DEMO_POSTS and bool(row[1])

    if NOTIFICATIONS_JSONL.exists():
        lines = sum(1 for _ in NOTIFICATIONS_JSONL.open(encoding="utf-8"))
        print(f"WARNING: {NOTIFICATIONS_JSONL.relative_to(ROOT)} exists ({lines} lines). It is the "
              "files-mode fallback for notifications; reset does not touch it. Delete it by hand if "
              "the demo may run without Postgres.")

    print()
    print("REMINDER: restart the backend now (stop uvicorn, start it again). Decision cards, runs, "
          "trace buffers and the LangGraph MemorySaver live in memory and only a restart clears them.")
    print("RESET OK" if ok else "RESET FINISHED WITH PROBLEMS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
