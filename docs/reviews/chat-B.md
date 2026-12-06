# Chat B: demo reset and end-to-end smoke test

Branch `feat/backend-db`. Nothing committed. Only `infra/` and this report were edited.
Both rehearsal cycles (reset → restart → smoke) passed **12/12** with **zero LLM cache misses**.
The system is left in the demo starting state: backend stopped, port 8001 free, run tables empty.

## 0. Where the run state lives (Step 0 findings)

| state | where | cleared by |
| --- | --- | --- |
| `runs`, `trace_events`, `decisions` | Postgres tables. **Nothing writes them today**: always 0 rows | `reset.py` (for the future) |
| `notifications` | Postgres, written by `agents/tools.notify_customers` (via MCP `customers` server). Fallback file `nlp/output/notifications.jsonl` when the DB is down (doesn't exist now) | `reset.py` (table). File: see §2.4 |
| LangGraph checkpointer | `MemorySaver()` in `agents/run.py:24`. In memory, **no** Postgres checkpoint tables | backend restart |
| `RESUME_EVENTS`, `_run_ids` counter | `agents/run.py` (memory) | backend restart |
| `RUNS`, `CARDS_BY_ID` | `backend/routes/runs.py` (memory) | backend restart |
| `PHONES`, `FEED_SUBSCRIBERS`, `NOTIFIED` | `backend/routes/live.py` (memory; `NOTIFIED` is no longer read by anyone) | backend restart |
| `agents.data._cache` / `_db_state`, `backend.repo` lru_caches | data caches (posts, problems), not run state | not cleared (no need) |
| MCP servers | stdio child processes of uvicorn (`mcp_servers.insights/customers/plans`) | die with the backend if the tree is killed |
| LLM cache | `cache/<namespace>/*.json` (`common/llm_cache.py`, `LLM_CACHE_DIR`) | **never** touched |

## 1. Files changed

| file | change |
| --- | --- |
| `infra/reset.py` (new) | `python -m infra.reset [--dry-run] [--yes-remote]`. Reads `DATABASE_URL` (.env). Refuses (exit 2) if the host isn't localhost/127.0.0.1/::1 unless `--yes-remote`. One `TRUNCATE runs, trace_events, decisions, notifications [+ checkpoints, checkpoint_blobs, checkpoint_writes if they exist] RESTART IDENTITY` (atomic, no CASCADE, `lock_timeout 5s`). Prints before/final counts, verifies the kept tables (posts, problems, customers, recharges, outages) have identical counts before and after, checks `posts.problem_id='p_validity_28'` = 154 and `problems.p_validity_28` post_count 154 + has `level`. Warns if `notifications.jsonl` exists. Prints the restart reminder. Exit 0 = OK, 1 = a check failed. |
| `infra/smoke_demo.py` (new) | `python -m infra.smoke_demo --base-url URL [--server-log FILE]`. httpx + websockets, `http→ws`/`https→wss`. Steps 1–7 from the brief, prints the trace compactly, PASS/FAIL table, exit 0/1. Timeouts: trace 180 s, post-approve events 60 s, phone 30 s. Margin tolerance ±0.15. `--server-log` scans the backend log written during the run for `Cache miss` / `LLM call failed` (the agents fall back to rule-based answers **silently**, so the trace alone can't show a miss) and for tracebacks. |
| `infra/README.md` | Rewritten: the rehearsal cycle (stop → reset → start → smoke) and both scripts. |
| `docs/reviews/chat-B.md` | this report |

Nothing installed: `httpx 0.29.0`, `websockets 17.4`, `psycopg 3.3.9` were already in the .venv.

## 2. Decisions I made on my own
1. **TRUNCATE … RESTART IDENTITY** instead of `DELETE`: atomic across the 4 tables and resets `notifications.id` to 1, so every rehearsal starts identical. No `CASCADE`, so it can never reach a kept table.
2. **Checkpoint tables are detected, not assumed**: LangGraph uses `MemorySaver`, so none exist. If someone switches to `PostgresSaver`, reset clears `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` but **not** `checkpoint_migrations` (clearing that makes the saver re-run its migrations).
3. **"Local" hosts** = `localhost`, `127.0.0.1`, `::1`, or a socket. Anything else (Railway, docker service names) needs `--yes-remote`.
4. **`nlp/output/notifications.jsonl` is not deleted**, only reported. It's the files-mode fallback for notifications, it's in `nlp/` (not my folder), and it doesn't exist today. If the demo might run without Postgres, delete it by hand before going on stage (or see §5e).
5. **The 154 check** uses `posts.problem_id` (what the endpoints count) **and** `problems.json->post_count`. Both 154.
6. **The smoke test keeps the trace socket open** after `waiting_approval` and reads `approved`/`notified` on the same socket, matching `runs.py` (socket stays open until the decision streams).
7. **The card is taken from the `decision_card` trace event** (`event.card`), not from `GET /decisions`, to test what the frontend sees on the socket.
8. **Phone check** = first non-ping message within 30 s of the approve POST, with a non-empty `title_ar`.
9. **Cache-miss detection through the server log** (`--server-log`). Without it the smoke test can't see misses, so I started uvicorn with stdout/stderr redirected to a file. For Railway, check the Railway logs for `Cache miss` instead.
10. Kill the backend with `taskkill /T /F` on the **tree**: uvicorn spawns 3 MCP stdio servers (6 processes on Windows because of the venv launcher). Checked 0 leftovers after each stop.

## 3. Results

### Reset runs (Step 1)
`--dry-run` (before anything): would delete runs 0, trace_events 0, decisions 0, **notifications 1182** (left from chat A's run); nothing changed; posts 7370, problems 9, customers 5000, recharges 15000, outages 8; `p_validity_28` 154 / spike → OK.

Remote guard: `DATABASE_URL=postgresql://u:p@db.example.railway.app:5432/x` → `Refusing: … Pass --yes-remote` exit 2.

Real run 1:
```
Run state now (rows that will be deleted):
  runs 0 | trace_events 0 | decisions 0 | notifications 1182
Final counts (run state):
  runs 0 | trace_events 0 | decisions 0 | notifications 0
Kept tables (untouched):
  posts 7370 | problems 9 | customers 5000 | recharges 15000 | outages 8
Check: posts with problem_id=p_validity_28: 154 (expected 154) -> OK
Check: problems.p_validity_28 post_count=154 level=spike -> OK
RESET OK   (exit 0)
```
Real run 2 (idempotency): same output with every run-state count already 0 → `RESET OK` exit 0.
Reset between the cycles and the final reset: each deleted 1182 notifications (from the smoke approval), same final counts, `RESET OK`.

### Smoke test, cycle 1 (reset → start → smoke): 12/12 PASS, exit 0
```
check                                     result  detail
1 /problems has p_validity_28 with level  PASS    status=200 level=spike post_count=154 source=postgres
2 phone socket open                       PASS
3 trace reaches waiting_approval          PASS    run_id=r_1 events=26 in 15s
4a affected_customers == 1374             PASS    got 1374
4b margin_impact_pct ~ -3.8               PASS    got -3.8
4c no fixture numbers (2140, 2620)        PASS
5a approve returns status approved        PASS    http=200 status=approved
5b trace has approved + notified events   PASS    Notified 1182 customers
6 c_0001 gets notification within 30s     PASS    after 1.9s: طلبتوا وسوّينا | باقة شهر كامل ٣٠ يوم، ١٥ جيجا بـ ٧٥ ريال | {plan_id: prepaid_30_15gb, price_sar: 75}
7 /impact notified == 1182                PASS    got 1182 approved_on=2026-12-06 source=postgres
LLM cache: no misses in server log        PASS
server log: no tracebacks                 PASS
```
Card: `d_r_1` "Fix 28-day plan early cutoffs", dept product, affected 1374, est_kept 19, margin -3.8.
Trace (26 events before approval): coordinator start → get_problem → get_evidence → routed to product, digital, marketing, care → 4 proposals → finance critiques care twice (care revises 1 GB → 0.5 GB → 0.25 GB) → "Margin -3.8% (1347 SAR/month for 1374 customers). Keeping ~19 of 54…" → decision_card → waiting_approval. After approve: approved → find_affected_customers → notify_customers → "Notified 1182 customers".

### Smoke test, cycle 2 (stop → reset → start → smoke): 12/12 PASS, exit 0
Identical table and identical trace (same card id `d_r_1`, same numbers, 26 events in 15 s, phone after 1.9 s). Before the smoke I confirmed the restarted backend's starting state: `GET /decisions` → `[]`, `/impact` notified 0 / approved_on null, `/stats` decisions_waiting 0.

**Cache misses: none in either cycle.** Server logs only had `[backend.repo] data source: postgres` and `[agents.data] … Postgres` lines.

## 4. What failed or was skipped
- No failures.
- **Not tested against Railway**: there's no Railway URL yet. The scripts only differ by URL scheme (`https→wss`) and `--yes-remote`; that path is untested.
- Not tested: the files-mode fallback (Postgres down) for the demo path, and `USE_MCP=false`. Both cycles ran with `.env`'s `USE_MCP=true`.
- Observed, not a failure: a **~5 s pause** between `get_problem` and `get_evidence` on the first run after a restart (MCP servers starting). See §5d.

## 5. Changes needed outside `infra/` (not made)

**a) Optional `POST /admin/reset` so a restart isn't needed** (`backend/routes/runs.py` or a new `backend/routes/admin.py`). Restarting is enough today, so this is a convenience for Railway, where a restart is slower:
```python
# backend/routes/admin.py
import itertools
import os

from fastapi import APIRouter, Header, HTTPException
from langgraph.checkpoint.memory import MemorySaver

import agents.run as agent_run
from agents.graph import build_graph
from backend.routes import live, runs

router = APIRouter()


@router.post("/admin/reset")
def admin_reset(x_admin_token: str | None = Header(default=None)):
    if x_admin_token != os.getenv("ADMIN_TOKEN") or not x_admin_token:
        raise HTTPException(403, "forbidden")
    runs.RUNS.clear()
    runs.CARDS_BY_ID.clear()
    live.NOTIFIED.clear()
    agent_run.RESUME_EVENTS.clear()
    agent_run.graph = build_graph(checkpointer=MemorySaver())   # run.py reads the module global
    agent_run._run_ids = itertools.count(1)
    return {"ok": True}
```
plus `app.include_router(admin.router)` in `backend/main.py`. Run `infra/reset.py` first (DB), then call this. Open trace sockets of old runs would get a `KeyError` on `RUNS[run_id]`; reload the frontend after a reset.

**b) Run ids restart at `r_1` after every restart** (`agents/run.py:23`), so the decision id is always `d_r_1`. Fine with the in-memory cards, but once cards go to the `decisions` table (chat A §5d) a second rehearsal would upsert over the first card, and a browser tab still holding `r_1` would attach to the new run. Suggested:
```python
# agents/run.py
import time
_run_ids = itertools.count(1)
_boot = time.strftime("%H%M%S")

def new_run_id() -> str:
    return f"r_{_boot}_{next(_run_ids)}"
```
(check the frontend doesn't assume `r_<n>`).

**c) `runs` and `trace_events` are never written.** The tables stay empty; that's OK for the demo (everything streams from memory). If you want history or a restart-safe trace, `_drive` in `backend/routes/runs.py` would insert each event. Not needed for the demo.

**d) Warm up the MCP servers at startup** to remove the ~5 s pause on the first run (stage risk: it looks frozen). Running the demo once and then resetting doesn't work, because the restart that clears the card also kills the warm servers. So a startup hook in `backend/main.py` (signature checked: `agents/toolbox.py:55 async def call_tool(agent, tool, **kwargs)`; workers are per event loop, and the hook runs on uvicorn's loop):
```python
@app.on_event("startup")
async def warm_mcp():
    from agents.toolbox import call_tool
    try:  # one cheap call per MCP server: insights, plans, customers
        await call_tool("coordinator", "get_problem", problem_id="p_validity_28")
        await call_tool("finance", "get_plan_catalog")
        await call_tool("finance", "find_affected_customers", problem_id="p_validity_28")
    except Exception as exc:
        print(f"[startup] MCP warm-up failed: {exc}")
```
Not tested. Note that `call_tool` turns MCP off for the whole process after one failure (`_disable_mcp`), so a failed warm-up means the demo runs on plain Python tools, which still works. Fallback: `USE_MCP=false` on stage.

**e) `notifications.jsonl` in files mode**: if the demo ever runs without Postgres, the file grows per approval and `reset.py` won't clear it. Either let me delete it in `reset.py` (one line, needs your OK because it's in `nlp/output/`), or delete it by hand.

**f) `approved_on` is the UTC date** (`backend/repo.py:367`). The smoke approval at 00:28 Riyadh time on 7 Dec showed `approved_on=2026-12-06`; a late-evening rehearsal or a demo after 03:00 local is fine, but the impact chart starts a day early around midnight. Fix:
```python
r = _query("SELECT count(DISTINCT customer_id) AS n, "
           "max(sent_at AT TIME ZONE 'Asia/Riyadh') AS last FROM notifications ...
```

**g) The phone notification text is hard-coded** in `backend/routes/live.py:notify_demo_customer`, and `runs.approve` reads the notified count with a regex on the `notified` message. Both match today (same plan, 75 SAR, 1182), but they'll silently diverge if the agents pick another plan. Already a TODO(Platform); low priority for the demo.

## 6. What to review first
1. `infra/reset.py`: the TRUNCATE list (`RUN_TABLES` + detected `CHECKPOINT_TABLES`) and the localhost guard. That's the only code that deletes anything.
2. §5d (MCP warm-up): the 5 s pause on the first run is the only thing on stage that looks wrong.
3. §5b (run ids): only matters once decisions are persisted, but it's cheap to do now.
4. The rehearsal cycle in `infra/README.md`: remember the smoke test does a real approval, so **reset + restart again after the smoke test** before the live demo.
5. §5f (UTC `approved_on`) if you rehearse around midnight.
