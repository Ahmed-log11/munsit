"""run_agents / resume.  STUB: replays a scripted trace so the backend and UI can be built now.

Plan (agents/graph.py): LangGraph orchestrator-workers — coordinator routes -> 5 department
agents in parallel (each with its own MCP server) -> finance critic (up to 2 revise rounds)
-> decision card -> interrupt() for approval. Stream with astream_events.
"""
import asyncio
import itertools
from datetime import datetime, timezone
from typing import AsyncIterator, Literal

from agents.tools import get_evidence, get_problem

_run_ids = itertools.count(1)
CARDS: dict[str, dict] = {}  # run_id -> decision card (replace with the decisions table)


def _event(run_id: str, agent: str, type_: str, message: str, tool: str | None = None, **extra) -> dict:
    return {"run_id": run_id, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "agent": agent, "type": type_, "tool": tool, "message": message, **extra}


def new_run_id() -> str:
    return f"r_{next(_run_ids)}"


async def run_agents(problem_id: str, run_id: str | None = None) -> AsyncIterator[dict]:
    # TODO(AI): replace the script below with graph.astream_events(...)
    run_id = run_id or new_run_id()
    problem = get_problem(problem_id)
    evidence = [p["id"] for p in get_evidence(problem_id)]
    script = [
        ("coordinator", "start", f"Received problem: {problem.get('name_en')}", None),
        ("coordinator", "routed", "Routing to product, marketing, care", None),
        ("product", "tool_call", "Checking plans catalog", "get_plan_catalog"),
        ("product", "proposal", "Full-month (30-day) 15GB bundle at 75 SAR", None),
        ("marketing", "proposal", "Message students: 'طلبتوا وسوّينا'", None),
        ("care", "proposal", "Proactive SMS to silent customers whose data runs out early", None),
        ("finance", "tool_call", "Costing the option", "cost_of_option"),
        ("finance", "critique", "Margin drops 2%; acceptable if churn falls by 1 point", None),
    ]
    for agent, type_, message, tool in script:
        await asyncio.sleep(0.6)
        yield _event(run_id, agent, type_, message, tool)

    card = {
        "id": f"d_{run_id}", "problem_id": problem_id, "department": "product",
        "title": "Full-month validity bundle",
        "actions": [
            {"department": "product", "action": "Launch a 30-day 15GB bundle at 75 SAR", "cost_per_user": 3.5},
            {"department": "marketing", "action": "Notify affected students and drivers", "cost_per_user": 0.1},
        ],
        "affected_customers": 2620, "est_kept": 0, "margin_impact_pct": -2.0,
        "reason": "Top complaint, rising 24%, 31% mention switching",
        "finance_note": "Margin -2%, offset if churn drops by 1 point",
        "evidence_post_ids": evidence, "status": "waiting",
    }
    CARDS[run_id] = card
    yield _event(run_id, "coordinator", "decision_card", "Decision card ready", card=card)
    yield _event(run_id, "coordinator", "waiting_approval", "Waiting for manager approval")


async def resume(run_id: str, decision: Literal["approve", "modify", "reject"], note: str | None = None) -> dict:
    # TODO(AI): resume the LangGraph thread with Command(resume=...)
    card = CARDS[run_id]
    card["status"] = {"approve": "approved", "modify": "modified", "reject": "rejected"}[decision]
    if note:
        card["note"] = note
    return card
