"""/problems, /problems/{id}, /problems/{id}/posts, /stats, /impact/{problem_id}"""
from fastapi import APIRouter, HTTPException

from common import fixtures
from nlp.build_problems import load_problems
from backend.routes.runs import CARDS_BY_ID
from backend.routes.live import NOTIFIED

router = APIRouter()
SUMMARY = ["id", "name_ar", "name_en", "root_cause", "post_count", "trend_pct", "switch_intent_pct", "spike"]


def _get(problem_id: str) -> dict:
    p = next((p for p in load_problems() if p["id"] == problem_id), None)
    if not p:
        raise HTTPException(404, "problem not found")
    return p


@router.get("/problems")
def list_problems():
    return [{k: p[k] for k in SUMMARY} for p in load_problems()]


@router.get("/problems/{problem_id}")
def get_problem(problem_id: str):
    p = _get(problem_id)
    ids = set(p["example_post_ids"])
    return {**p, "example_posts": [x for x in fixtures.posts() if x["id"] in ids]}


@router.get("/problems/{problem_id}/posts")
def get_posts(problem_id: str, limit: int = 50):
    _get(problem_id)
    return fixtures.posts()[:limit]  # TODO(Platform): query posts table by problem_id


@router.get("/stats")
def stats():
    problems = load_problems()
    return {
        "posts": sum(p["post_count"] for p in problems),
        "open_problems": len(problems),
        "switch_pct": problems[0]["switch_intent_pct"] if problems else 0,
        "decisions_waiting": sum(1 for c in CARDS_BY_ID.values() if c["status"] == "waiting"),
    }


@router.get("/impact/{problem_id}")
def impact(problem_id: str):
    before = _get(problem_id)["daily_counts"]
    after = [{"date": d["date"], "count": round(d["count"] * 0.55)} for d in before[-5:]]  # simulated
    return {"before": before, "after": after, "notified": NOTIFIED.get(problem_id, 0)}
