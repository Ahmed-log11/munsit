"""Read-only data layer for the dashboard endpoints (/problems, /stats, /impact).

Source: Postgres (DATABASE_URL) when reachable, else the REAL NLP output files:
  nlp/output/problems.json, nlp/output/labeled_posts.csv, nlp/output/notifications.jsonl
Never the old fixtures (data/fixtures/).

Every public function sets the data source for the current request (`source()` -> "postgres" | "files");
the routes copy it into the X-Data-Source response header. The source is logged once per change.

Rules: never SELECT the embedding column; Decimal -> float, date/datetime -> ISO string.
This module only reads: no INSERT / UPDATE / DELETE.
"""
from __future__ import annotations

import contextvars
import csv
import json
import logging
import math
import os
import threading
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

log = logging.getLogger("munsit.repo")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "nlp" / "output"
PROBLEMS_JSON = OUTPUT / "problems.json"
LABELED_CSV = OUTPUT / "labeled_posts.csv"
NOTIFICATIONS_JSONL = OUTPUT / "notifications.jsonl"

DEMO_PROBLEM = "p_validity_28"
RIYADH = "Asia/Riyadh"   # user-facing dates (approved_on) are Riyadh dates
# Same order nlp/build_problems.py uses to give each post ONE problem_id (posts.problem_id).
PRIMARY_ORDER = ["validity_plan", "coverage", "speed", "billing", "sim_esim", "pricing",
                 "app", "customer_service", "other"]

SUMMARY_FIELDS = ["id", "name_ar", "name_en", "root_cause", "post_count", "trend_pct",
                  "switch_intent_pct", "spike", "level"]
EXAMPLE_FIELDS = ["id", "source", "operator", "text", "rating", "date", "root_causes", "switch_intent"]
# All posts columns except `embedding`.
POST_COLUMNS = ("id, source, operator, text, rating, date, area, query_type, video_title, "
                "is_relevant, root_causes, switch_intent, sentiment, segment, problem_id")

MAX_POSTS_LIMIT = 100
DB_RETRY_SECONDS = 15        # after a failure, skip the DB for this long so requests stay fast
PROJECTION_DAYS = 14

_source: contextvars.ContextVar[str] = contextvars.ContextVar("munsit_data_source", default="files")
_lock = threading.Lock()
_state = {"pool": None, "down_until": 0.0, "logged": None}


class DBUnavailable(Exception):
    pass


# ---------------------------------------------------------------- source tracking

def source() -> str:
    """Data source of the last repo call in this request: "postgres" or "files"."""
    return _source.get()


def _set_source(name: str, reason: str = "") -> None:
    _source.set(name)
    if _state["logged"] != name:
        _state["logged"] = name
        msg = f"[backend.repo] data source: {name}" + (f" ({reason})" if reason else "")
        log.warning(msg)


# ---------------------------------------------------------------- Postgres

def _pool():
    if _state["pool"] is None:
        with _lock:
            if _state["pool"] is None:
                dsn = os.getenv("DATABASE_URL")
                if not dsn:
                    raise DBUnavailable("DATABASE_URL not set")
                from psycopg.rows import dict_row
                from psycopg_pool import ConnectionPool
                _state["pool"] = ConnectionPool(
                    dsn, min_size=1, max_size=5, open=False, timeout=2,
                    kwargs={"connect_timeout": 2, "row_factory": dict_row},
                    reconnect_timeout=0, name="munsit-repo",
                )
                _state["pool"].open(wait=False)
    return _state["pool"]


def _query(sql: str, params: tuple | dict | None = None) -> list[dict]:
    """Rows as plain dicts, or DBUnavailable. Tests monkeypatch this to force the DB down."""
    if time.monotonic() < _state["down_until"]:
        raise DBUnavailable("DB marked down, retrying later")
    try:
        with _pool().connection(timeout=2) as conn:
            return [_clean(r) for r in conn.execute(sql, params).fetchall()]
    except DBUnavailable:
        _mark_down()
        raise
    except Exception as exc:
        _mark_down()
        raise DBUnavailable(f"{type(exc).__name__}: {exc}") from exc


def _mark_down() -> None:
    """Skip the DB for a while, and drop the pool so the next try starts from a fresh one."""
    _state["down_until"] = time.monotonic() + DB_RETRY_SECONDS
    with _lock:
        pool, _state["pool"] = _state["pool"], None
    if pool is not None:
        try:
            pool.close(timeout=0)
        except Exception:
            pass


def _value(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, list):
        return [_value(x) for x in v]
    if isinstance(v, dict):
        return {k: _value(x) for k, x in v.items()}
    return v


def _clean(row: dict) -> dict:
    return {k: _value(v) for k, v in row.items()}


# ---------------------------------------------------------------- files

def _bool(v) -> bool:
    return v if isinstance(v, bool) else str(v).strip().lower() in ("true", "1", "yes", "t")


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _list(v) -> list:
    if isinstance(v, list):
        return v
    if not v:
        return []
    try:
        return json.loads(v)
    except ValueError:
        return [x.strip() for x in str(v).strip("{}").split(",") if x.strip()]


def _problem_id(root_cause: str) -> str:
    return DEMO_PROBLEM if root_cause == "validity_plan" else f"p_{root_cause}"


def _primary_problem(root_causes: list[str], built: set[str]) -> str | None:
    """Mirror of nlp/build_problems._primary_problem (the CSV has no problem_id)."""
    for rc in PRIMARY_ORDER + sorted(root_causes):
        if rc in root_causes and _problem_id(rc) in built:
            return _problem_id(rc)
    return None


def _file_problems() -> list[dict]:
    if not PROBLEMS_JSON.exists():
        raise FileNotFoundError(f"{PROBLEMS_JSON} missing: run python -m nlp.build_problems")
    return _problems_cached(PROBLEMS_JSON.stat().st_mtime)


@lru_cache(maxsize=2)
def _problems_cached(_mtime: float) -> list[dict]:
    return json.loads(PROBLEMS_JSON.read_text(encoding="utf-8"))


def _file_posts() -> list[dict]:
    """All labeled posts from the CSV (relevant and not), with problem_id filled like the DB."""
    built = {p["id"] for p in _file_problems()}
    return _posts_cached(LABELED_CSV.stat().st_mtime, frozenset(built))


@lru_cache(maxsize=2)
def _posts_cached(_mtime: float, built: frozenset) -> list[dict]:
    with open(LABELED_CSV, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        relevant = _bool(r.get("is_relevant"))
        rcs = _list(r.get("root_causes"))
        out.append({
            "id": r["id"], "source": r.get("source") or None, "operator": r.get("operator") or None,
            "text": r.get("text") or "", "rating": _int(r.get("rating")),
            "date": (r.get("date") or "")[:10] or None, "area": r.get("area") or None,
            "query_type": r.get("query_type") or None, "video_title": r.get("video_title") or None,
            "is_relevant": relevant, "root_causes": rcs, "switch_intent": _bool(r.get("switch_intent")),
            "sentiment": r.get("sentiment") or None, "segment": r.get("segment") or None,
            "problem_id": (r.get("problem_id") or _primary_problem(rcs, set(built))) if relevant else None,
        })
    return out


def _file_notifications() -> list[dict]:
    if not NOTIFICATIONS_JSONL.exists():
        return []
    out = []
    with open(NOTIFICATIONS_JSONL, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    return out


def _with_fallback(db_fn, file_fn):
    try:
        result = db_fn()
        _set_source("postgres")
        return result
    except DBUnavailable as exc:
        _set_source("files", str(exc))
        return file_fn()


# ---------------------------------------------------------------- problems

def _sort_problems(problems: list[dict]) -> list[dict]:
    # Same order as nlp/output/problems.json: the demo problem first, then by post_count.
    return sorted(problems, key=lambda p: (p["id"] != DEMO_PROBLEM, -(p.get("post_count") or 0), p["id"]))


def _all_problems() -> list[dict]:
    def db():
        rows = _query("SELECT json FROM problems")
        problems = [r["json"] for r in rows]
        if any(p.get("level") is None for p in problems):
            # Old fixture row (no `level`; backend/db/load.py upserts it under p_validity_28):
            # use the real problems.json entry for that id instead, never the fixture.
            real = {p["id"]: p for p in _file_problems()} if PROBLEMS_JSON.exists() else {}
            problems = [p if p.get("level") is not None else real.get(p["id"]) for p in problems]
            problems = [p for p in problems if p is not None]
        if not problems:
            raise DBUnavailable("problems table empty")
        return _sort_problems(problems)
    return _with_fallback(db, lambda: _sort_problems(_file_problems()))


def list_problems() -> list[dict]:
    """Summary fields (contract) + level, in the current order."""
    return [{k: p.get(k) for k in SUMMARY_FIELDS} for p in _all_problems()]


def get_problem(problem_id: str) -> dict | None:
    """Full problem + example_posts (in example_post_ids order), or None if unknown."""
    p = next((p for p in _all_problems() if p["id"] == problem_id), None)
    if p is None:
        return None
    src = source()
    by_id = {x["id"]: x for x in get_posts_by_ids(p.get("example_post_ids") or [])}
    _source.set(src if src == source() else "files")
    examples = [{k: by_id[i].get(k) for k in EXAMPLE_FIELDS}
                for i in (p.get("example_post_ids") or []) if i in by_id]
    return {**p, "example_posts": examples}


# ---------------------------------------------------------------- posts

def get_posts(problem_id: str, limit: int = 20) -> list[dict]:
    """Labeled posts of a problem, newest first. limit is capped at MAX_POSTS_LIMIT."""
    limit = max(1, min(int(limit), MAX_POSTS_LIMIT))

    def db():
        return _query(f"SELECT {POST_COLUMNS} FROM posts WHERE problem_id = %s "
                      "ORDER BY date DESC NULLS LAST, id LIMIT %s", (problem_id, limit))

    def files():
        rows = [p for p in _file_posts() if p["problem_id"] == problem_id]
        rows.sort(key=lambda p: p["id"])
        rows.sort(key=lambda p: p["date"] or "", reverse=True)
        return rows[:limit]
    return _with_fallback(db, files)


def get_posts_by_ids(ids: list[str]) -> list[dict]:
    """Posts by id, in the order given (unknown ids are skipped)."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []

    def db():
        rows = _query(f"SELECT {POST_COLUMNS} FROM posts WHERE id = ANY(%s)", (ids,))
        by_id = {r["id"]: r for r in rows}
        return [by_id[i] for i in ids if i in by_id]

    def files():
        by_id = {p["id"]: p for p in _file_posts()}
        return [by_id[i] for i in ids if i in by_id]
    return _with_fallback(db, files)


# ---------------------------------------------------------------- stats

def get_stats(extra_waiting_ids: set[str] | None = None) -> dict:
    """posts = relevant posts. extra_waiting_ids: decision ids waiting in the backend's memory
    (cards are not written to the decisions table yet); merged with the table, no double count."""
    extra = set(extra_waiting_ids or ())

    def db():
        totals = _query("SELECT count(*) AS total, count(*) FILTER (WHERE is_relevant) AS relevant, "
                        "count(*) FILTER (WHERE is_relevant AND switch_intent) AS switch FROM posts "
                        "WHERE is_relevant IS NOT NULL")[0]  # labeled only, like labeled_posts.csv
        by_src = _query("SELECT source, count(*) AS total, count(*) FILTER (WHERE is_relevant) AS relevant "
                        "FROM posts WHERE is_relevant IS NOT NULL GROUP BY source ORDER BY source")
        waiting = {r["id"] for r in _query("SELECT id FROM decisions WHERE status = 'waiting'")}
        n_problems = len(_all_problems())
        return totals, by_src, waiting, n_problems

    def files():
        posts = _file_posts()
        totals = {"total": len(posts), "relevant": sum(p["is_relevant"] for p in posts),
                  "switch": sum(p["is_relevant"] and p["switch_intent"] for p in posts)}
        srcs: dict[str, dict] = {}
        for p in posts:
            s = srcs.setdefault(p["source"], {"source": p["source"], "total": 0, "relevant": 0})
            s["total"] += 1
            s["relevant"] += p["is_relevant"]
        return totals, sorted(srcs.values(), key=lambda s: s["source"] or ""), set(), len(_file_problems())

    totals, by_src, waiting, n_problems = _with_fallback(db, files)
    relevant = totals["relevant"] or 0
    return {
        "posts": relevant,
        "open_problems": n_problems,
        "switch_pct": round(100 * (totals["switch"] or 0) / relevant, 1) if relevant else 0.0,
        "decisions_waiting": len(waiting | extra),
        "posts_total": totals["total"],
        "posts_by_source": {s["source"]: s["relevant"] for s in by_src},
        "posts_total_by_source": {s["source"]: s["total"] for s in by_src},
    }


# ---------------------------------------------------------------- impact

def _riyadh_date(ts: str) -> str:
    """ISO date in Asia/Riyadh of an ISO timestamp (files mode). Naive timestamps are taken as UTC."""
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(RIYADH)
    except Exception:  # no tz database (e.g. a slim image without tzdata): Riyadh is UTC+3, no DST
        tz = timezone(timedelta(hours=3))
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return ts[:10]
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(tz).date().isoformat()


def _notifications(problem_id: str) -> tuple[int, str | None]:
    """(distinct customers notified, Asia/Riyadh date of the latest notification) for a problem.
    The date is the Riyadh date, not the UTC one, so an approval after midnight local time shows today.
    Legacy rows without payload.problem_id are counted for the demo problem p_validity_28:
    agents/tools.notify_customers does not write problem_id yet (see docs/reviews/chat-A.md)."""
    def db():
        r = _query("SELECT count(DISTINCT customer_id) AS n, (max(sent_at) AT TIME ZONE %(tz)s)::date::text AS last FROM notifications "
                   "WHERE payload->>'problem_id' = %(p)s "
                   "   OR (payload->>'problem_id' IS NULL AND %(p)s = %(demo)s)",
                   {"p": problem_id, "demo": DEMO_PROBLEM, "tz": RIYADH})[0]
        return r["n"] or 0, (r["last"] or None)

    def files():
        rows = [n for n in _file_notifications()
                if (n.get("payload") or {}).get("problem_id", DEMO_PROBLEM if problem_id == DEMO_PROBLEM else None)
                == problem_id]
        last = max((n.get("sent_at") or "" for n in rows), default=None)
        return len({n.get("customer_id") for n in rows}), (_riyadh_date(last) if last else None)
    n, last = _with_fallback(db, files)
    return n, (last[:10] if last else None)


def latest_notification(customer_id: str) -> dict | None:
    """The newest notification stored for a customer ({id, title_ar, body_ar, offer, sent_at}), or None.
    The phone view calls it after its WebSocket reconnects, so a push sent while it was offline isn't lost."""
    def db():
        rows = _query("SELECT id, payload, sent_at FROM notifications WHERE customer_id = %(c)s "
                      "ORDER BY sent_at DESC, id DESC LIMIT 1", {"c": customer_id})
        return ({**(rows[0]["payload"] or {}), "id": str(rows[0]["id"]), "sent_at": rows[0]["sent_at"]}
                if rows else None)

    def files():
        rows = [(i, n) for i, n in enumerate(_file_notifications()) if n.get("customer_id") == customer_id]
        if not rows:
            return None
        i, n = rows[-1]
        return {**(n.get("payload") or {}), "id": f"f_{i}", "sent_at": n.get("sent_at")}
    return _with_fallback(db, files)


def _projection(before: list[dict], start: date) -> list[dict]:
    """Deterministic simulated 'after' curve: from the recent daily average, complaints ease to
    ~45% of it over the first week and stay there. Same input -> same output."""
    recent = [d["count"] for d in before[-7:]] or [0]
    base = sum(recent) / len(recent)
    return [{"date": (start + timedelta(days=i)).isoformat(),
             "count": round(base * (0.45 + 0.55 * math.exp(-(i + 1) / 2.5)))}
            for i in range(PROJECTION_DAYS)]


def get_impact(problem_id: str) -> dict | None:
    p = next((p for p in _all_problems() if p["id"] == problem_id), None)
    if p is None:
        return None
    src = source()
    before = p.get("daily_counts") or []
    notified, approved_on = _notifications(problem_id)
    if source() != src:
        _source.set("files")
    if approved_on:
        start = date.fromisoformat(approved_on) + timedelta(days=1)
    elif before:
        start = date.fromisoformat(before[-1]["date"][:10]) + timedelta(days=1)
    else:
        start = date.today() + timedelta(days=1)
    return {
        "before": before,
        "after": _projection(before, start),
        "notified": notified,
        "after_simulated": True,
        "approved_on": approved_on,
        "after_starts": start.isoformat(),
    }
