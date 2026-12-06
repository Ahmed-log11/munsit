"""Dashboard endpoints on real data: Postgres, and the nlp/output files when the DB is down.

Run from the repo root:  python -m pytest tests -q
DB tests are skipped when Postgres is not reachable. Nothing here writes to the DB.
"""
import json

import pytest
from fastapi.testclient import TestClient

from backend import repo
from backend.main import app

DEMO = "p_validity_28"
OLD_FIXTURE_NUMBERS = ("2140", "2620")
ENDPOINTS = ["/problems", f"/problems/{DEMO}", f"/problems/{DEMO}/posts?limit=20", "/stats",
             f"/impact/{DEMO}"]

client = TestClient(app)


def _db_up() -> bool:
    try:
        repo._query("SELECT 1 AS ok")
        return True
    except repo.DBUnavailable:
        return False


@pytest.fixture(params=["postgres", "files"])
def mode(request, monkeypatch):
    """Runs a test twice: against Postgres, and with the DB forced down."""
    if request.param == "postgres":
        monkeypatch.setitem(repo._state, "down_until", 0.0)
        if not _db_up():
            pytest.skip("Postgres not reachable")
    else:
        def down(*_a, **_k):
            raise repo.DBUnavailable("forced down by test")
        monkeypatch.setattr(repo, "_query", down)
    return request.param


def _get(path, mode):
    r = client.get(path)
    assert r.status_code == 200, (path, r.text)
    assert r.headers["X-Data-Source"] == mode, path
    return r.json()


# ---------------------------------------------------------------- per endpoint

def test_list_problems(mode):
    problems = _get("/problems", mode)
    assert len(problems) == 9
    assert problems[0]["id"] == DEMO  # current order: demo problem first, then by post_count
    counts = [p["post_count"] for p in problems[1:]]
    assert counts == sorted(counts, reverse=True)
    for p in problems:
        assert {"id", "name_ar", "name_en", "root_cause", "post_count", "trend_pct",
                "switch_intent_pct", "spike", "level"} <= p.keys()
        assert p["level"] in ("normal", "rising", "spike")
        assert "daily_counts" not in p  # summary only
    demo = problems[0]
    assert demo["post_count"] == 154
    assert demo["switch_intent_pct"] == 3.9
    assert demo["level"] == "spike"


def test_get_problem(mode):
    p = _get(f"/problems/{DEMO}", mode)
    assert p["post_count"] == 154
    assert p["silent_customers"] == 1374
    assert p["level"] == "spike"
    assert p["daily_counts"] and p["sub_causes"]
    examples = p["example_posts"]
    assert examples, "example posts must resolve against the real posts"
    assert [e["id"] for e in examples] == [i for i in p["example_post_ids"] if i in {e["id"] for e in examples}]
    assert [e["id"] for e in examples] == p["example_post_ids"][: len(examples)]
    for e in examples:
        assert set(e) == {"id", "source", "operator", "text", "rating", "date", "root_causes", "switch_intent"}
        assert isinstance(e["root_causes"], list)
        assert isinstance(e["switch_intent"], bool)
        assert e["date"] is None or len(e["date"]) == 10


def test_get_problem_404(mode):
    r = client.get("/problems/p_nope")
    assert r.status_code == 404
    assert client.get("/problems/p_nope/posts").status_code == 404
    assert client.get("/impact/p_nope").status_code == 404


def test_get_posts(mode):
    posts = _get(f"/problems/{DEMO}/posts?limit=20", mode)
    assert len(posts) == 20
    dates = [p["date"] for p in posts]
    assert dates == sorted(dates, reverse=True), "newest first"
    for p in posts:
        assert p["problem_id"] == DEMO
        assert p["is_relevant"] is True
        assert "embedding" not in p
    assert len(_get(f"/problems/{DEMO}/posts", mode)) == 20          # default limit
    assert len(_get(f"/problems/{DEMO}/posts?limit=500", mode)) == 100  # capped
    assert len(_get(f"/problems/{DEMO}/posts?limit=5", mode)) == 5


def test_stats(mode):
    s = _get("/stats", mode)
    assert s["posts"] == 4386
    assert s["posts_total"] == 7370
    assert s["open_problems"] == 9
    assert 0 < s["switch_pct"] < 100
    assert isinstance(s["decisions_waiting"], int) and s["decisions_waiting"] >= 0  # changes per demo run
    assert sum(s["posts_by_source"].values()) == 4386
    assert sum(s["posts_total_by_source"].values()) == 7370
    assert set(s["posts_by_source"]) >= {"google_play", "app_store", "youtube", "x_api"}


def test_impact(mode):
    i = _get(f"/impact/{DEMO}", mode)
    problem = _get(f"/problems/{DEMO}", mode)
    assert i["before"] == problem["daily_counts"]
    assert i["after_simulated"] is True
    assert i["after"], "projection must not be empty"
    assert i["after"][0]["date"] == i["after_starts"]
    assert i["after_starts"] > i["before"][-1]["date"] or i["approved_on"]
    if i["approved_on"]:
        assert i["after_starts"] > i["approved_on"]
    assert isinstance(i["notified"], int) and i["notified"] >= 0  # changes per demo run
    assert _get(f"/impact/{DEMO}", mode) == i, "projection is deterministic"
    other = _get("/impact/p_app", mode)
    assert other["after_simulated"] is True and isinstance(other["notified"], int)


def test_no_old_fixture_numbers(mode):
    for path in ENDPOINTS + ["/problems/p_app", "/impact/p_app"]:
        body = json.dumps(_get(path, mode), ensure_ascii=False)
        for n in OLD_FIXTURE_NUMBERS:
            assert n not in body, f"{path} contains old fixture number {n}"


# ---------------------------------------------------------------- DB really unreachable

def test_unreachable_db_fails_fast(monkeypatch):
    """A real dead DSN (not a monkeypatched _query): falls back to files within a few seconds."""
    import time
    monkeypatch.setenv("DATABASE_URL", "postgresql://munsit:munsit@127.0.0.1:5999/munsit")
    monkeypatch.setitem(repo._state, "pool", None)
    monkeypatch.setitem(repo._state, "down_until", 0.0)
    t = time.monotonic()
    r = client.get("/problems")
    assert time.monotonic() - t < 6
    assert r.status_code == 200 and r.headers["X-Data-Source"] == "files"
    assert len(r.json()) == 9
    t = time.monotonic()
    assert client.get("/stats").headers["X-Data-Source"] == "files"
    assert time.monotonic() - t < 1.5, "after one failure the DB is skipped for a while"


def test_fixture_row_in_db_is_replaced(monkeypatch):
    """If backend/db/load.py re-upserts the old fixture as p_validity_28, the real problem is served."""
    from common import fixtures
    real_query = repo._query

    def query(sql, params=None):
        rows = real_query(sql, params)
        if sql.strip().startswith("SELECT json FROM problems"):
            rows = [{"json": fixtures.problem()} if r["json"]["id"] == DEMO else r for r in rows]
        return rows
    monkeypatch.setitem(repo._state, "down_until", 0.0)
    if not _db_up():
        pytest.skip("Postgres not reachable")
    monkeypatch.setattr(repo, "_query", query)
    p = _get(f"/problems/{DEMO}", "postgres")
    assert p["post_count"] == 154 and p["silent_customers"] == 1374 and p["level"] == "spike"
    assert len(_get("/problems", "postgres")) == 9
