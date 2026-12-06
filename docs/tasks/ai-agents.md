# Task brief: AI track — Agents + MCP

Owner: AI developer · Folders: `agents/`, `mcp_servers/` only · Branch: `ai`

## Goal
Replace the scripted stub in `agents/run.py` with a real multi-agent system that takes a problem,
routes it to department agents, has a finance critic check the cost, builds a decision card, and
pauses for human approval. The backend and frontend already call `run_agents()` and `resume()`;
as long as the signatures and the event format stay the same, everything else keeps working.

## Setup (15 min)
```powershell
git clone <repo-url>
cd munsit
git checkout -b ai
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install langgraph langchain-mcp-adapters mcp langchain-<your-llm-provider>
Copy-Item .env.example .env        # add LLM_API_KEY and LLM_MODEL
uvicorn backend.main:app --reload  # check http://localhost:8000/docs works
```

## Read first (20 min)
1. `CLAUDE.md` — project, rules, stack (Claude Code reads it automatically)
2. `docs/contract.md` — section 2 (functions, TraceEvent, decision card) is your contract
3. `agents/run.py`, `agents/tools/__init__.py`, `mcp_servers/insights.py` — the stubs you replace
4. `data/fixtures/p_validity_28.json` — the demo problem you build on

## Contract you must keep (do not change without telling the team)
```python
async def run_agents(problem_id: str, run_id: str | None = None) -> AsyncIterator[dict]   # yields TraceEvents
async def resume(run_id: str, decision: Literal["approve","modify","reject"], note: str | None = None) -> dict
```
- Every yielded event: `{"run_id","ts","agent","type","tool","message"}`
- `type` is one of: start, routed, tool_call, proposal, critique, revise, decision_card, waiting_approval, approved, rejected, notified
- The `decision_card` event also carries `"card": {...}` in the contract's decision card format
- The last event of `run_agents()` is `waiting_approval`
- `resume()` returns the updated card (`status`: approved / modified / rejected)

## Design
```
problem_id
   │
coordinator ──► picks departments (network, product, digital, marketing, care)
   │
   ├─► department agents in parallel, each with ONLY its own tools/MCP server
   │       network  → network server (get_outages)
   │       product  → plans server (get_plan_catalog, cost_of_option)
   │       digital  → insights server (get_problem, get_evidence)
   │       marketing→ customers server (find_affected_customers)
   │       care     → customers server (find_affected_customers)
   │
finance critic ──► checks cost/margin; can send a proposal back (max 2 revise rounds)
   │
coordinator ──► builds the decision card (with evidence_post_ids)
   │
interrupt() ──► waits for approve / modify / reject
   │
approved → notify_customers
```
- State (TypedDict): problem, departments, proposals, critiques, round, card, decision
- Stream with `graph.astream_events(...)` and map each event to a TraceEvent
- Checkpointer: `MemorySaver`, `thread_id = run_id`, so `resume()` continues the same run with `Command(resume=...)`
- Every LLM call goes through `common/llm_cache.cached()` (the demo must work offline)

## Checkpoints (show Ahmed at each one)
| # | Done when | How to show |
| --- | --- | --- |
| 1 | Coordinator + one department agent run on the fixture and print TraceEvents | Run a small script, paste the output |
| 2 | All 5 departments + finance critic produce a decision card in the contract format | Same script, card printed at the end |
| 3 | Graph pauses at `interrupt`; `resume()` continues it and returns the updated card | `/docs`: POST run → approve → card status "approved" |
| 4 | Agents call tools through the 4 MCP servers; `USE_MCP=false` still works | Run once with each setting |
| 5 | Frontend Agents page shows the live trace from the real graph | Open the page, press Run |

## Then (after checkpoint 5)
- `agents/talk.py`: `ask_persona()` with pgvector RAG over the segment's posts, answers cite post IDs
- `ask_munsit()` and `briefing()` — real LLM versions

## Rules
- Work only in `agents/` and `mcp_servers/`. Need a change elsewhere? Ask first.
- Small steps; review each piece before the next.
- Never commit `.env`. Commit on branch `ai`; merge into `main` with Ahmed every 2–3 hours.
- Fallbacks if time runs short: plain Python tools instead of MCP (`USE_MCP=false`);
  department agents one after another instead of parallel.

## First prompt for Claude Code
```
Read CLAUDE.md, docs/contract.md and docs/tasks/ai-agents.md. I own agents/ and mcp_servers/ only.
Goal: replace the scripted stub in agents/run.py with a real LangGraph graph, keeping run_agents()
and resume() signatures and the TraceEvent format exactly. Work on the fixture data.
Plan the steps first, then start with checkpoint 1 only: agents/graph.py state + coordinator
node + one department agent, and a small script that prints the TraceEvents.
```
