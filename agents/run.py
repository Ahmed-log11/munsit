"""run_agents / resume — the contract (docs/contract.md section 2), backed by the LangGraph graph
in agents/graph.py.

- run_agents() streams the graph with astream_events and yields the TraceEvents the nodes emit.
  The run pauses at interrupt() after the decision card, so the last event is waiting_approval.
- resume() continues the same run (MemorySaver, thread_id = run_id) with Command(resume=...)
  and returns the updated card. Events emitted after approval (approved / rejected / notified)
  are kept in resume_events(run_id).

AGENT_TRACE_DELAY (seconds, default 0.4) paces the trace for the live demo, because cached
LLM answers make the whole run finish in a blink.
"""
import asyncio
import itertools
import os
from typing import AsyncIterator, Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from agents.graph import build_graph

_run_ids = itertools.count(1)
graph = build_graph(checkpointer=MemorySaver())
RESUME_EVENTS: dict[str, list[dict]] = {}


def new_run_id() -> str:
    return f"r_{next(_run_ids)}"


def _config(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 50}


async def _trace(graph_input, run_id: str) -> AsyncIterator[dict]:
    delay = float(os.getenv("AGENT_TRACE_DELAY", "0.4"))
    async for ev in graph.astream_events(graph_input, _config(run_id), version="v2"):
        if ev["event"] == "on_custom_event" and ev["name"] == "trace":
            if delay:
                await asyncio.sleep(delay)
            yield ev["data"]


async def run_agents(problem_id: str, run_id: str | None = None) -> AsyncIterator[dict]:
    run_id = run_id or new_run_id()
    async for event in _trace({"run_id": run_id, "problem_id": problem_id}, run_id):
        yield event


async def resume(run_id: str, decision: Literal["approve", "modify", "reject"], note: str | None = None) -> dict:
    snapshot = await graph.aget_state(_config(run_id))
    if "approval" not in (snapshot.next or ()):
        card = (snapshot.values or {}).get("card")
        if card and card["status"] != "waiting":
            return card  # already decided (double click, Slack retry): no second decision
        raise KeyError(f"Run {run_id} is not waiting for approval")
    events = RESUME_EVENTS.setdefault(run_id, [])
    async for event in _trace(Command(resume={"decision": decision, "note": note}), run_id):
        events.append(event)
    return (await graph.aget_state(_config(run_id))).values["card"]


def resume_events(run_id: str) -> list[dict]:
    return RESUME_EVENTS.get(run_id, [])
