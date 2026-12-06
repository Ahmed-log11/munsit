"""Agent tools as pure functions (AI track). MCP servers in mcp_servers/ wrap these same functions.
All read the fixtures for now; switch to Postgres once Platform loads real data.
"""
from common import fixtures
from nlp.build_problems import load_problems


def get_problem(problem_id: str) -> dict:
    return next((p for p in load_problems() if p["id"] == problem_id), {})


def get_evidence(problem_id: str, limit: int = 5) -> list[dict]:
    ids = set(get_problem(problem_id).get("example_post_ids", []))
    return [p for p in fixtures.posts() if p["id"] in ids][:limit]


def get_outages(area: str | None = None) -> list[dict]:
    return []  # TODO(AI): read outages table


def get_plan_catalog() -> list[dict]:
    return fixtures.plan_catalog()


def cost_of_option(plan_id: str, affected_customers: int) -> dict:
    plan = next(p for p in fixtures.plan_catalog() if p["id"] == plan_id)
    margin = plan["price_sar"] - plan["cost_sar"]
    return {"plan_id": plan_id, "margin_per_user_sar": margin, "total_margin_sar": margin * affected_customers}


def find_affected_customers(problem_id: str, segment: str | None = None) -> dict:
    return {"count": 2620, "customer_ids": ["c_001", "c_002", "c_003"]}  # TODO(AI): query recharges


def notify_customers(customer_ids: list[str], title_ar: str, body_ar: str, offer: dict) -> dict:
    return {"notified": len(customer_ids)}  # TODO(Platform): write notifications + push WS


TOOLS = [get_problem, get_evidence, get_outages, get_plan_catalog,
         cost_of_option, find_affected_customers, notify_customers]
