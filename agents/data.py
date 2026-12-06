"""One data-access layer for the agents (task 1 of docs/tasks/ai-tonight.md).

    from agents import data
    data.load_posts()                       # labeled posts (list of dicts)
    data.posts_for_problem("p_validity_28") # relevant posts of a problem
    data.affected_customers("p_validity_28", segment="student")

Source: Postgres when DATABASE_URL is reachable (and the table has data), else the files:
  posts      nlp/output/labeled_posts.csv   (DB only if its labels are loaded)
  customers  data/customers.csv             (python -m data.simulate.make_sim)
  recharges  data/recharges.csv
  outages    data/outages.csv
  problems   nlp/output/problems.json (Ahmed's build_problems); DB rows that are not the fixture
Everything is cached in memory after the first read; the source of each table is logged once.
reload() clears the cache (e.g. after build_problems writes a new problems.json).

Problem ids map to root causes until problems.json exists:
  p_validity_28 -> validity_plan, p_<root_cause> -> <root_cause>
"""
import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path

from common import fixtures

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
LABELED = ROOT / "nlp" / "output" / "labeled_posts.csv"
PROBLEMS = ROOT / "nlp" / "output" / "problems.json"
DATA = ROOT / "data"

ROOT_CAUSES = ["coverage", "speed", "pricing", "validity_plan", "app", "customer_service",
               "billing", "sim_esim", "other"]
DEMO_PROBLEM = "p_validity_28"
EARLY_RUNOUT_MAX_DAY = 23   # contract: "affected by p_validity_28"
MIN_EARLY_CYCLES = 2

_cache: dict = {}
_logged: set = set()
_db_state: dict = {}


def reload() -> None:
    _cache.clear()


def _log(table: str, source: str) -> None:
    if table not in _logged:
        _logged.add(table)
        print(f"[agents.data] {table}: {source}", file=sys.stderr)


# ---------- Postgres (optional) ----------

def _db_query(sql: str) -> list[dict] | None:
    """Rows as dicts, or None when the DB is not reachable (checked once per process)."""
    if _db_state.get("down"):
        return None
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        _db_state["down"] = True
        return None
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(dsn, connect_timeout=2, row_factory=dict_row) as conn:
            return conn.execute(sql).fetchall()
    except Exception as exc:
        if "down" not in _db_state:
            print(f"[agents.data] Postgres not reachable ({type(exc).__name__}); using CSV files",
                  file=sys.stderr)
        _db_state["down"] = True
        return None


# ---------- value helpers ----------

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


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------- tables ----------

def _post(r: dict) -> dict:
    return {
        "id": r["id"], "source": r.get("source") or "", "operator": r.get("operator") or "unknown",
        "text": r.get("text") or "", "rating": _int(r.get("rating")), "date": str(r.get("date") or "")[:10],
        "area": r.get("area") or None, "query_type": r.get("query_type") or "",
        "video_title": r.get("video_title") or "",
        "is_relevant": _bool(r.get("is_relevant")), "root_causes": _list(r.get("root_causes")),
        "switch_intent": _bool(r.get("switch_intent")), "sentiment": r.get("sentiment") or "neutral",
        "segment": r.get("segment") or None, "problem_id": r.get("problem_id") or "",
    }


def load_posts() -> list[dict]:
    if "posts" not in _cache:
        rows = _db_query("SELECT id, source, operator, text, rating, date::text AS date, area, query_type, "
                         "video_title, is_relevant, root_causes, switch_intent, sentiment, segment, problem_id "
                         "FROM posts WHERE is_relevant IS NOT NULL ORDER BY id")
        if rows:
            _log("posts", f"Postgres ({len(rows)} labeled)")
        else:
            rows = _read_csv(LABELED)
            _log("posts", f"{LABELED.relative_to(ROOT)} ({len(rows)})" if rows
                 else "NO labeled posts found (nlp/output/labeled_posts.csv missing)")
        # sorted by id: Postgres and the CSV give the same order, so prompts (and cache keys) match
        _cache["posts"] = sorted((_post(r) for r in rows), key=lambda p: p["id"])
    return _cache["posts"]


def _table(name: str, sql: str, convert) -> list[dict]:
    if name not in _cache:
        rows = _db_query(sql)
        if rows:
            _log(name, f"Postgres ({len(rows)})")
        else:
            rows = _read_csv(DATA / f"{name}.csv")
            _log(name, f"data/{name}.csv ({len(rows)})" if rows
                 else "NO data (run: python -m data.simulate.make_sim)")
        _cache[name] = [convert(r) for r in rows]
    return _cache[name]


def load_customers() -> list[dict]:
    return _table("customers", "SELECT * FROM customers ORDER BY customer_id", lambda r: {
        "customer_id": r["customer_id"], "segment": r.get("segment"), "plan": r.get("plan"),
        "area": r.get("area"), "consent_contact": _bool(r.get("consent_contact"))})


def load_recharges() -> list[dict]:
    return _table("recharges", "SELECT customer_id, date::text AS date, amount, data_runout_day FROM recharges "
                  "ORDER BY customer_id, date",
                  lambda r: {"customer_id": r["customer_id"], "date": str(r.get("date"))[:10],
                             "amount": float(r.get("amount") or 0), "data_runout_day": _int(r.get("data_runout_day"))})


def load_outages() -> list[dict]:
    return _table("outages", 'SELECT id, area, start::text AS start, "end"::text AS "end", affected_customers FROM outages ORDER BY id',
                  lambda r: {"id": r["id"], "area": r.get("area"), "start": str(r.get("start")),
                             "end": str(r.get("end")), "affected_customers": _int(r.get("affected_customers"))})


def load_problems() -> list[dict]:
    """Real problems only: Ahmed's problems.json, plus DB rows that are not the fixture.
    The fixture's numbers are made up, so it is never returned here (get_problem builds a
    problem from the real posts instead)."""
    if "problems" not in _cache:
        problems = {}
        fixture = fixtures.problem()
        for r in _db_query("SELECT json FROM problems ORDER BY id") or []:
            p = r["json"] if isinstance(r["json"], dict) else json.loads(r["json"])
            if p != fixture:
                problems[p["id"]] = p
        if PROBLEMS.exists():
            for p in json.loads(PROBLEMS.read_text(encoding="utf-8")):
                problems[p["id"]] = p
        _log("problems", f"{len(problems)} real problems" if problems
             else "none yet (problems are built from posts by root cause)")
        _cache["problems"] = list(problems.values())
    return _cache["problems"]


# ---------- problems -> posts / customers ----------

def root_cause_of(problem_id: str) -> str | None:
    p = next((p for p in load_problems() if p["id"] == problem_id), None)
    if p and p.get("root_cause"):
        return p["root_cause"]
    if problem_id == DEMO_PROBLEM:
        return "validity_plan"
    rc = problem_id[2:] if problem_id.startswith("p_") else None
    return rc if rc in ROOT_CAUSES else None


def posts_for_problem(problem_id: str) -> list[dict]:
    """Relevant posts of a problem: by problem_id once clustering has filled it, else by root cause."""
    relevant = [p for p in load_posts() if p["is_relevant"]]
    if any(p["problem_id"] for p in relevant):
        by_id = [p for p in relevant if p["problem_id"] == problem_id]
        if by_id:
            return by_id
    rc = root_cause_of(problem_id)
    return [p for p in relevant if rc and rc in p["root_causes"]]


def can_contact(customer_ids: list[str]) -> list[str]:
    """The given customers who agreed to be contacted (consent_contact), same order."""
    ok = {c["customer_id"] for c in load_customers() if c["consent_contact"]}
    return [cid for cid in customer_ids if cid in ok]


def _plan_days() -> dict:
    return {p["id"]: p["validity_days"] for p in fixtures.plan_catalog()}


def affected_customers(problem_id: str, segment: str | None = None, consent_only: bool = False) -> list[dict]:
    """Customers affected by a problem (simulated operator data).
    p_validity_28 (contract): on a 28-day plan AND data ran out by day 23 in >= 2 of their 3 cycles.
    consent_only=True keeps only customers who agreed to be contacted. Other problems: none yet."""
    if problem_id != DEMO_PROBLEM:
        return []
    days = _plan_days()
    early = Counter(r["customer_id"] for r in load_recharges()
                    if r["data_runout_day"] is not None and r["data_runout_day"] <= EARLY_RUNOUT_MAX_DAY)
    return [c for c in load_customers()
            if days.get(c["plan"]) == 28 and early[c["customer_id"]] >= MIN_EARLY_CYCLES
            and (not consent_only or c["consent_contact"])
            and (segment is None or c["segment"] == segment)]
