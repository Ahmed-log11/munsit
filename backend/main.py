"""Munsit API (Platform track).  Run from the repo root:  uvicorn backend.main:app --reload"""
import asyncio
import hmac
import itertools
import os
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.routes import live, problems, runs, slack, talk

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://localhost:3000"]


def _cors_origins() -> list[str]:
    """CORS_ORIGINS="https://munsit.vercel.app,http://localhost:5173" (comma-separated)."""
    raw = os.getenv("CORS_ORIGINS", "")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return origins or DEFAULT_CORS_ORIGINS


async def _warm_mcp() -> None:
    """Start the agents' MCP servers now instead of on the first run (~5 s pause on stage).
    Logs and carries on if anything fails: the agents then fall back to the plain Python tools."""
    t0 = time.monotonic()
    try:
        from agents.toolbox import warm_up
        result = await warm_up()
        print(f"[startup] MCP warm-up {'done' if all(v == 'ok' for v in result.values()) else 'FAILED'} "
              f"in {time.monotonic() - t0:.1f}s: {result}", file=sys.stderr, flush=True)
    except Exception as exc:  # noqa: BLE001 - never break the app over a warm-up
        print(f"[startup] MCP warm-up failed ({type(exc).__name__}: {exc}); continuing", file=sys.stderr, flush=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Background task on uvicorn's loop (MCP sessions are per event loop): startup doesn't wait for it
    task = asyncio.create_task(_warm_mcp()) if os.getenv("USE_MCP", "true").lower() == "true" else None
    yield
    if task and not task.done():
        task.cancel()


app = FastAPI(title="Munsit API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=_cors_origins(), allow_methods=["*"], allow_headers=["*"])

app.include_router(problems.router)
app.include_router(runs.router)
app.include_router(talk.router)
app.include_router(live.router)
app.include_router(slack.router)


@app.get("/health")
def health():
    return {"ok": True}


# ---------- POST /admin/reset: demo reset without a restart ----------

def _reset_db() -> subprocess.CompletedProcess:
    """Runs infra/reset.py unchanged (same TRUNCATE list and checks). --yes-remote because on
    Railway the DB host is not localhost; the admin token is what authorises the reset here."""
    return subprocess.run(
        [sys.executable, "-m", "infra.reset", "--yes-remote"], cwd=ROOT, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=60,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def _reset_memory() -> None:
    """Same in-memory state a backend restart clears. Live sockets (phone view, feed) and the
    warm MCP server sessions are kept on purpose. Don't call it while an agent run is streaming."""
    import agents.run as agent_run
    from langgraph.checkpoint.memory import MemorySaver

    from agents.graph import build_graph

    runs.RUNS.clear()
    runs.CARDS_BY_ID.clear()
    live.NOTIFIED.clear()
    agent_run.RESUME_EVENTS.clear()
    agent_run.graph = build_graph(checkpointer=MemorySaver())  # run.py reads the module global
    agent_run._run_ids = itertools.count(1)                    # next run is r_1, as after a restart


@app.post("/admin/reset")
async def admin_reset(x_admin_token: str | None = Header(default=None)):
    expected = os.getenv("ADMIN_TOKEN")
    if not expected:
        raise HTTPException(404, "Not Found")  # disabled unless ADMIN_TOKEN is set
    if not hmac.compare_digest((x_admin_token or "").encode(), expected.encode()):
        raise HTTPException(403, "forbidden")
    db = await asyncio.to_thread(_reset_db)
    _reset_memory()
    ok = db.returncode == 0
    lines = [ln for ln in (db.stdout + db.stderr).strip().splitlines()
             if not ln.startswith("REMINDER: restart")]  # memory is cleared here, no restart needed
    body = {"ok": ok, "db_exit_code": db.returncode, "db_output": lines[-20:]}
    if not ok:
        raise HTTPException(500, body)
    return body
