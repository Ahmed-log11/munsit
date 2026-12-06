"""POST /problems/{id}/run, WS /runs/{run_id}/trace, GET /decisions, POST /decisions/{id}/approve"""
import asyncio
import re

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from agents import resume, run_agents
from agents.run import new_run_id, resume_events

router = APIRouter()

RUNS: dict[str, dict] = {}          # run_id -> {"problem_id", "events": [...], "done": bool, "closed": bool}
CARDS_BY_ID: dict[str, dict] = {}   # decision id -> card (TODO(Platform): decisions table)


async def _drive(run_id: str, problem_id: str):
    async for event in run_agents(problem_id, run_id=run_id):
        RUNS[run_id]["events"].append(event)
        if event["type"] == "decision_card":
            card = event["card"]
            card["run_id"] = run_id
            CARDS_BY_ID[card["id"]] = card
    RUNS[run_id]["done"] = True


@router.post("/problems/{problem_id}/run")
async def start_run(problem_id: str):
    run_id = new_run_id()
    RUNS[run_id] = {"problem_id": problem_id, "events": [], "done": False, "closed": False}
    asyncio.create_task(_drive(run_id, problem_id))
    return {"run_id": run_id}


@router.websocket("/runs/{run_id}/trace")
async def trace(ws: WebSocket, run_id: str):
    await ws.accept()
    if run_id not in RUNS:
        await ws.close(code=4404)
        return
    # Stays open after waiting_approval: the manager's decision (approved / notified / rejected)
    # streams on the same socket. Closes once the decision is fully streamed.
    sent = 0
    try:
        while True:
            run = RUNS[run_id]
            events = run["events"] + resume_events(run_id)
            for event in events[sent:]:
                await ws.send_json(event)
            sent = len(events)
            if run["closed"] and sent == len(run["events"]) + len(resume_events(run_id)):
                break
            await asyncio.sleep(0.2)
    except WebSocketDisconnect:
        return
    await ws.close()


@router.get("/decisions")
def decisions(department: str | None = None):
    cards = list(CARDS_BY_ID.values())
    return [c for c in cards if department is None or c["department"] == department]


class Approval(BaseModel):
    decision: str  # approve | modify | reject
    note: str | None = None


@router.post("/decisions/{decision_id}/approve")
async def approve(decision_id: str, body: Approval):
    card = CARDS_BY_ID.get(decision_id)
    if not card:
        raise HTTPException(404, "decision not found")
    already_decided = card["status"] != "waiting"
    updated = await resume(card["run_id"], body.decision, body.note)
    CARDS_BY_ID[decision_id].update(updated)
    RUNS.get(card["run_id"], {})["closed"] = True
    # The agents' notify_customers tool may run inside an MCP server process, which cannot reach
    # this process's WebSockets, so the backend delivers the push to the phone view.
    if updated["status"] == "approved" and not already_decided:
        from backend.routes.live import notify_demo_customer
        # Use the agents' own count (only customers with consent are notified), not all affected.
        notified = updated.get("affected_customers", 0)
        for event in resume_events(card["run_id"]):
            match = re.search(r"\d[\d,]*", event["message"]) if event["type"] == "notified" else None
            if match:
                notified = int(match.group().replace(",", ""))
        await notify_demo_customer(card["problem_id"], notified)
    return CARDS_BY_ID[decision_id]
