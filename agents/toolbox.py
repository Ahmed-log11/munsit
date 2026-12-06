"""Tool access for the agents: each agent may only use the tools of its own MCP server(s).

    result = await call_tool("product", "get_plan_catalog")

USE_MCP=true  -> call the tool through its FastMCP server (mcp_servers/<server>.py) with
                 langchain-mcp-adapters (stdio). If MCP fails (e.g. a Windows event-loop issue),
                 it falls back to the plain function once and says so on stderr.
USE_MCP=false -> call the plain Python function in agents/tools directly (demo fallback).
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from agents import tools

ROOT = Path(__file__).resolve().parent.parent

# MCP server -> the tools it exposes (must match mcp_servers/*.py)
SERVERS = {
    "insights": ["get_problem", "get_evidence"],
    "network": ["get_outages"],
    "plans": ["get_plan_catalog", "cost_of_option"],
    "customers": ["find_affected_customers", "notify_customers"],
}

# agent -> the servers it may use
AGENT_SERVERS = {
    "coordinator": ["insights", "customers"],  # customers: notify after approval
    "network": ["network"],
    "product": ["plans"],
    "digital": ["insights"],
    "marketing": ["customers"],
    "care": ["customers"],
    "finance": ["plans", "customers"],
}

_mcp_client = None
_workers: dict = {}     # (event loop id, server) -> _ServerWorker
_mcp_broken = False
MCP_TIMEOUT = 30        # seconds; the first call per server includes starting it

def use_mcp() -> bool:
    return os.getenv("USE_MCP", "true").lower() == "true" and not _mcp_broken


def server_for(agent: str, tool: str) -> str:
    for server in AGENT_SERVERS.get(agent, []):
        if tool in SERVERS[server]:
            return server
    raise PermissionError(f"Agent '{agent}' has no access to tool '{tool}'")


async def call_tool(agent: str, tool: str, **kwargs):
    server = server_for(agent, tool)
    if use_mcp():
        try:
            return await _call_mcp(server, tool, kwargs)
        except Exception as exc:  # keep the demo alive
            _disable_mcp(exc)
    return getattr(tools, tool)(**kwargs)


# ---------- MCP ----------

def _client():
    global _mcp_client
    if _mcp_client is None:
        from langchain_mcp_adapters.client import MultiServerMCPClient
        env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
        _mcp_client = MultiServerMCPClient({
            name: {"command": sys.executable, "args": ["-m", f"mcp_servers.{name}"],
                   "transport": "stdio", "cwd": str(ROOT), "env": env}
            for name in SERVERS
        })
    return _mcp_client


class _ServerWorker:
    """Keeps ONE session open to an MCP server for the life of the event loop (starting a server
    per call costs ~3 s). The session lives in its own task, so it opens and closes cleanly."""

    def __init__(self, server: str):
        self.server = server
        self.queue: asyncio.Queue = asyncio.Queue()
        self.ready = asyncio.Event()
        self.error: Exception | None = None
        self.task = asyncio.create_task(self._run())

    async def _run(self):
        from langchain_mcp_adapters.tools import load_mcp_tools
        try:
            async with _client().session(self.server) as session:
                tools_by_name = {t.name: t for t in await load_mcp_tools(session)}
                self.ready.set()
                while True:
                    tool, kwargs, fut = await self.queue.get()
                    try:
                        fut.set_result(await tools_by_name[tool].ainvoke(kwargs))
                    except Exception as exc:
                        if not fut.done():
                            fut.set_exception(exc)
        except Exception as exc:
            self.error = exc
            self.ready.set()

    async def call(self, tool: str, kwargs: dict):
        await self.ready.wait()
        if self.error:
            raise self.error
        fut = asyncio.get_running_loop().create_future()
        await self.queue.put((tool, kwargs, fut))
        return await fut


async def _call_mcp(server: str, tool: str, kwargs: dict):
    key = (id(asyncio.get_running_loop()), server)
    if key not in _workers:
        _workers[key] = _ServerWorker(server)
    raw = await asyncio.wait_for(_workers[key].call(tool, kwargs), MCP_TIMEOUT)
    return _parse(raw)


# One cheap call per server the demo run uses; it also makes the server process load its data.
WARM_UP_CALLS = {
    "insights": ("get_problem", {"problem_id": "p_validity_28"}),
    "plans": ("get_plan_catalog", {}),
    "customers": ("find_affected_customers", {"problem_id": "p_validity_28"}),
}


async def warm_up() -> dict:
    """Start the MCP servers and open their sessions now (backend startup), so the first agents run
    doesn't pause ~5 s. Run it on the event loop that serves requests: sessions are per loop.
    Never raises; returns {server: "ok" | error}. A failed server is not disabled here: the first real
    call will fail the same way and call_tool falls back to the plain functions, as before."""
    if not use_mcp():
        return {}

    async def one(server: str, tool: str, kwargs: dict) -> str:
        try:
            await _call_mcp(server, tool, kwargs)
            return "ok"
        except Exception as exc:  # noqa: BLE001 - report, never block startup
            return f"{type(exc).__name__}: {exc}"

    results = await asyncio.gather(*(one(s, t, kw) for s, (t, kw) in WARM_UP_CALLS.items()))
    return dict(zip(WARM_UP_CALLS, results))


def _parse(raw):
    """MCP tool results arrive as text / content blocks: turn them back into Python values."""
    if isinstance(raw, tuple):  # (content, artifact)
        raw = raw[0]
    if isinstance(raw, list):
        texts = [b.get("text", "") if isinstance(b, dict) else getattr(b, "text", str(b)) for b in raw]
        values = [_loads(t) for t in texts]
        return values[0] if len(values) == 1 else values
    return _loads(raw) if isinstance(raw, str) else raw


def _loads(text: str):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


def _disable_mcp(exc: Exception) -> None:
    global _mcp_broken
    _mcp_broken = True
    print(f"[agents.toolbox] MCP failed ({type(exc).__name__}: {exc}); "
          f"using plain Python tools for the rest of this process", file=sys.stderr)
