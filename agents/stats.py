"""Numbers for ask_munsit and briefing, computed from the labeled posts (never by the LLM).

Problems = root causes for now (p_validity_28 for validity_plan, p_<root_cause> otherwise), until
build_problems() fills posts.problem_id. Dates: the last day with posts is "today" (data snapshot).
"""
from collections import Counter
from datetime import date, timedelta

from agents import data
from agents.tools import PROBLEM_NAMES

OPERATORS = ["stc", "mobily", "zain", "virgin"]


def problem_id_for(root_cause: str) -> str:
    return "p_validity_28" if root_cause == "validity_plan" else f"p_{root_cause}"


def relevant() -> list[dict]:
    return [p for p in data.load_posts() if p["is_relevant"]]


def last_day() -> date:
    return max(date.fromisoformat(p["date"]) for p in relevant() if p["date"])


def overview() -> list[dict]:
    """One row per root cause: posts, switch %, last 7 days vs the 7 before, top operator."""
    rel, today = relevant(), last_day()
    week = {(today - timedelta(days=i)).isoformat() for i in range(7)}
    prev = {(today - timedelta(days=i)).isoformat() for i in range(7, 14)}
    rows = []
    for rc in data.ROOT_CAUSES:
        posts = [p for p in rel if rc in p["root_causes"]]
        if not posts:
            continue
        ops = Counter(p["operator"] for p in posts if p["operator"] in OPERATORS)
        rows.append({
            "root_cause": rc, "problem_id": problem_id_for(rc), "name_en": PROBLEM_NAMES[rc][0],
            "name_ar": PROBLEM_NAMES[rc][1], "posts": len(posts),
            "switch_pct": round(sum(p["switch_intent"] for p in posts) * 100 / len(posts), 1),
            "last_7_days": sum(p["date"] in week for p in posts),
            "previous_7_days": sum(p["date"] in prev for p in posts),
            "top_operator": ops.most_common(1)[0][0] if ops else None,
        })
    return sorted(rows, key=lambda r: -r["posts"])


def daily(root_cause: str | None = None, days: int = 14) -> list[dict]:
    today = last_day()
    counts = Counter(p["date"] for p in relevant() if root_cause is None or root_cause in p["root_causes"])
    return [{"date": d, "count": counts.get(d, 0)}
            for d in ((today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1))]


def by_operator(root_cause: str | None = None) -> list[dict]:
    posts = [p for p in relevant() if root_cause is None or root_cause in p["root_causes"]]
    counts = Counter(p["operator"] for p in posts)
    return [{"operator": o, "count": counts.get(o, 0)} for o in OPERATORS]


def charts() -> dict:
    """Every chart ask_munsit may show: id -> chart spec {type, x, y, data}."""
    out = {
        "posts_by_problem": {"type": "bar", "x": "problem", "y": "posts",
                             "data": [{"problem": r["name_en"], "posts": r["posts"]} for r in overview()]},
        "switch_by_problem": {"type": "bar", "x": "problem", "y": "switch_pct",
                              "data": [{"problem": r["name_en"], "switch_pct": r["switch_pct"]} for r in overview()]},
        "daily_all": {"type": "line", "x": "date", "y": "count", "data": daily()},
        "operators_all": {"type": "bar", "x": "operator", "y": "count", "data": by_operator()},
    }
    for rc in data.ROOT_CAUSES:
        out[f"daily:{rc}"] = {"type": "line", "x": "date", "y": "count", "data": daily(rc)}
        out[f"operators:{rc}"] = {"type": "bar", "x": "operator", "y": "count", "data": by_operator(rc)}
    return out


def examples(root_cause: str, k: int = 3, since: str | None = None) -> list[dict]:
    posts = [p for p in relevant() if root_cause in p["root_causes"] and len(p["text"]) > 30
             and (since is None or p["date"] >= since)]
    posts.sort(key=lambda p: (p["root_causes"][:1] == [root_cause], p["switch_intent"], p["date"]), reverse=True)
    return posts[:k]
