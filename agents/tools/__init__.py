"""Agent tools as pure functions (AI track). MCP servers in mcp_servers/ wrap these same functions,
so the signatures below are the MCP tool signatures too: keep them.

All data comes from agents.data: Postgres when it is reachable, else the CSV files.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from agents import data
from common import fixtures

NOTIFICATIONS = Path(__file__).resolve().parents[2] / "nlp" / "output" / "notifications.jsonl"

PROBLEM_NAMES = {  # names for a problem built from its posts (until build_problems names it)
    "validity_plan": ("28-day validity / data expires early", "صلاحية الباقة ٢٨ يوم"),
    "app": ("App problems", "مشاكل التطبيق"),
    "customer_service": ("Customer service", "خدمة العملاء"),
    "pricing": ("Prices and packages", "الأسعار والباقات"),
    "coverage": ("Weak coverage", "ضعف التغطية"),
    "speed": ("Slow internet", "بطء الإنترنت"),
    "billing": ("Billing and charges", "الفواتير والخصومات"),
    "sim_esim": ("SIM / eSIM", "الشريحة والشريحة الإلكترونية"),
    "other": ("Other", "أخرى"),
}
SOURCE_ORDER = ["x_api", "x_sim", "google_play", "app_store", "youtube"]  # prefer X and reviews
EVIDENCE_POST_FIELDS = ["id", "source", "operator", "text", "date", "area", "root_causes",
                        "switch_intent", "sentiment", "segment"]


def get_problem(problem_id: str) -> dict:
    """The problem from build_problems (problems.json / DB); until it exists, a minimal problem
    built from its real posts. {} if the id is unknown."""
    problem = next((p for p in data.load_problems() if p["id"] == problem_id), None)
    if problem:
        return problem
    root_cause = data.root_cause_of(problem_id)
    if not root_cause:
        return {}
    posts = data.posts_for_problem(problem_id)
    name_en, name_ar = PROBLEM_NAMES.get(root_cause, (root_cause, root_cause))
    switching = sum(p["switch_intent"] for p in posts)
    affected = data.affected_customers(problem_id)
    segments = {}
    for c in affected:  # who is affected, from the simulated operator data (post labels rarely say)
        segments[c["segment"]] = segments.get(c["segment"], 0) + 1
    return {
        "id": problem_id, "name_en": name_en, "name_ar": name_ar, "root_cause": root_cause,
        "post_count": len(posts),
        "switch_intent_pct": round(switching * 100 / len(posts), 1) if posts else 0.0,
        "segments": {s: round(n / len(affected), 2) for s, n in sorted(segments.items(), key=lambda x: -x[1])},
        "example_post_ids": [p["id"] for p in get_evidence(problem_id, limit=6)],
    }


def get_evidence(problem_id: str, limit: int = 5) -> list[dict]:
    """Real posts of the problem: relevant, text > 30 chars, mixing sources (X and app reviews
    before YouTube). Within a source: posts mainly about this problem first, then newest."""
    rc = data.root_cause_of(problem_id)
    posts = [p for p in data.posts_for_problem(problem_id) if len(p["text"].strip()) > 30]

    def focus(p: dict) -> int:  # 2 = only this cause, 1 = listed first, 0 = mentioned
        causes = p["root_causes"]
        return 2 if causes == [rc] else 1 if causes[:1] == [rc] else 0

    by_source: dict[str, list[dict]] = {}
    for p in sorted(posts, key=lambda p: (focus(p), p["date"]), reverse=True):
        by_source.setdefault(p["source"], []).append(p)
    order = [s for s in SOURCE_ORDER if s in by_source] + [s for s in by_source if s not in SOURCE_ORDER]
    picked = []
    while len(picked) < limit and any(by_source.get(s) for s in order):
        for s in order:  # round-robin: one post per source per round
            if by_source.get(s) and len(picked) < limit:
                picked.append(by_source[s].pop(0))
    return [{k: p.get(k) for k in EVIDENCE_POST_FIELDS} for p in picked]


def get_outages(area: str | None = None) -> list[dict]:
    outages = data.load_outages()
    return [o for o in outages if area is None or (o["area"] or "").lower() == area.lower()]


def get_plan_catalog() -> list[dict]:
    return fixtures.plan_catalog()


def _monthly_margin(plan: dict) -> float:
    """Margin per user normalised to a month (a 28-day plan renews 13 times a year)."""
    return (plan["price_sar"] - plan["cost_sar"]) * 365 / plan["validity_days"] / 12


def cost_of_option(plan_id: str, affected_customers: int) -> dict:
    """What moving the affected customers to plan_id costs.
    cost_per_user_sar: margin lost per customer per month versus the baseline (the cheapest
    <30-day plan, what they are on today); 0 when the new plan earns as much or more.
    This is the ONE source of the product action's cost: the product agent, finance and the
    decision card all use it."""
    catalog = fixtures.plan_catalog()
    plan = next(p for p in catalog if p["id"] == plan_id)
    base = min((p for p in catalog if p["validity_days"] < 30), key=lambda p: p["price_sar"], default=catalog[0])
    margin = plan["price_sar"] - plan["cost_sar"]
    return {"plan_id": plan_id, "margin_per_user_sar": margin, "total_margin_sar": margin * affected_customers,
            "baseline_plan_id": base["id"],
            "cost_per_user_sar": round(max(_monthly_margin(base) - _monthly_margin(plan), 0.0), 2)}


def find_affected_customers(problem_id: str, segment: str | None = None) -> dict:
    """All affected customers (contract definition for p_validity_28). Consent is applied when
    notifying: notify_customers only messages those who agreed to be contacted."""
    customers = data.affected_customers(problem_id, segment)
    return {"count": len(customers), "customer_ids": [c["customer_id"] for c in customers]}


def notify_customers(customer_ids: list[str], title_ar: str, body_ar: str, offer: dict) -> dict:
    """Store one notification per customer who agreed to be contacted (consent_contact):
    notifications table if Postgres is up, else nlp/output/notifications.jsonl.
    The phone push itself is the backend's job. Returns how many were notified."""
    payload = {"title_ar": title_ar, "body_ar": body_ar, "offer": offer}
    customer_ids = data.can_contact(customer_ids)
    if not customer_ids:
        return {"notified": 0}
    if _db_insert_notifications(customer_ids, payload):
        return {"notified": len(customer_ids)}
    NOTIFICATIONS.parent.mkdir(parents=True, exist_ok=True)
    sent_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(NOTIFICATIONS, "a", encoding="utf-8") as f:
        for cid in customer_ids:
            f.write(json.dumps({"customer_id": cid, "payload": payload, "sent_at": sent_at},
                               ensure_ascii=False) + "\n")
    return {"notified": len(customer_ids)}


def _db_insert_notifications(customer_ids: list[str], payload: dict) -> bool:
    if data._db_query("SELECT 1 AS ok") is None:
        return False
    try:
        import os

        import psycopg
        from psycopg.types.json import Jsonb
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as conn:
            conn.cursor().executemany("INSERT INTO notifications (customer_id, payload) VALUES (%s, %s)",
                                      [(cid, Jsonb(payload)) for cid in customer_ids])
        return True
    except Exception:
        return False


TOOLS = [get_problem, get_evidence, get_outages, get_plan_catalog,
         cost_of_option, find_affected_customers, notify_customers]
