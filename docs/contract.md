# Munsit — Contract (source of truth)

Change this file only by agreement. Frontend, backend, NLP and agents all build against it.

## Changelog
- 2026-12-06: added `is_relevant` and `operator` to labeled posts; `x_api` source; functions
  `classify`, `embed`, `build_problems`, `ask_munsit`, `briefing`; endpoints `POST /ask`,
  `GET /briefing`, `WS /feed`, `POST /slack/actions`.

## 1. Data files (data/ and nlp/ outputs)

### posts — data/reviews.csv, data/x.csv, data/youtube.csv
| field | type | notes |
| --- | --- | --- |
| id | string | unique, prefixed by source: "gp_123", "as_123", "yt_123", "x_123" |
| source | string | google_play, app_store, youtube, x_api, x_sim |
| operator | string or null | operator name; null if unknown before labeling |
| text | string | Arabic text |
| rating | int or null | 1–5 for app reviews |
| date | ISO date | "2026-11-20" |
| area | string or null | city/region if known (for the live map) |

### labeled posts — nlp/output/labeled_posts.csv
posts fields plus:
| field | type | notes |
| --- | --- | --- |
| is_relevant | bool | about a telecom service? irrelevant posts are dropped before clustering |
| operator | string | which operator (filled by labeling) |
| root_causes | list[string] | from the label set below |
| switch_intent | bool | |
| sentiment | string | negative, neutral, positive |
| segment | string or null | student, driver, visitor, family, other |
| problem_id | string | cluster it belongs to |

Label set (root_causes): coverage, speed, pricing, validity_plan, app, customer_service, billing, sim_esim, other

### simulated — data/customers.csv, data/recharges.csv, data/outages.csv
- customers: customer_id, segment, plan, area, consent_contact (bool)
- recharges: customer_id, date, amount, data_runout_day
- outages: id, area, start, end, affected_customers

### problems — nlp/output/problems.json
```json
[{
  "id": "p_validity_28",
  "name_ar": "صلاحية الباقة ٢٨ يوم",
  "name_en": "28-day validity / data expires early",
  "root_cause": "validity_plan",
  "post_count": 2140,
  "trend_pct": 24.0,
  "switch_intent_pct": 31.0,
  "spike": false,
  "daily_counts": [{"date": "2026-11-01", "count": 52}],
  "sub_causes": [{"name_en": "28 days, not a month", "name_ar": "...", "post_count": 1020}],
  "segments": {"student": 0.42, "driver": 0.21, "visitor": 0.11},
  "example_post_ids": ["gp_12345", "x_88"],
  "silent_customers": 480
}]
```

## 2. Python functions

### nlp/
```python
def classify(texts: list[str]) -> list[dict]   # each: is_relevant, operator, root_causes, switch_intent, sentiment, segment
def embed(texts: list[str]) -> list[list[float]]   # 1024-dim (bge-m3)
def build_problems() -> list[dict]   # writes nlp/output/problems.json, returns it
```

### agents/
```python
async def run_agents(problem_id: str) -> AsyncIterator[TraceEvent]   # streams events, last event carries the decision card
async def resume(run_id: str, decision: Literal["approve","modify","reject"], note: str | None = None) -> dict
async def ask_persona(problem_id: str, segment: str, question: str) -> {"answer": str, "post_ids": list[str]}
async def ask_munsit(question: str) -> {"answer": str, "chart": {"type", "x", "y", "data"} | None, "post_ids": list[str]}
async def briefing() -> list[{"title_ar": str, "title_en": str, "problem_id": str}]   # 3 items
```

TraceEvent:
```json
{"run_id": "r_1", "ts": "2026-12-06T19:02:12Z", "agent": "product", "type": "tool_call", "tool": "get_plan_catalog", "message": "Checking plans catalog"}
```
type: start, routed, tool_call, proposal, critique, revise, decision_card, waiting_approval, approved, rejected, notified

Decision card:
```json
{
  "id": "d_1", "problem_id": "p_validity_28", "department": "product",
  "title": "Full-month validity bundle",
  "actions": [{"department": "product", "action": "...", "cost_per_user": 3.5}],
  "affected_customers": 2620, "est_kept": 0, "margin_impact_pct": -2.0,
  "reason": "...", "finance_note": "...", "evidence_post_ids": ["..."],
  "status": "waiting"
}
```

Tools (pure functions in agents/tools/, wrapped by MCP servers in mcp_servers/):
get_problem, get_evidence, get_outages, get_plan_catalog, cost_of_option, find_affected_customers, notify_customers

MCP servers: insights (get_problem, get_evidence), network (get_outages), plans (get_plan_catalog, cost_of_option), customers (find_affected_customers, notify_customers). `USE_MCP=false` → agents call the functions directly.

## 3. API (backend/)

| method | path | returns |
| --- | --- | --- |
| GET | /problems | list of problems (summary fields) |
| GET | /problems/{id} | full problem + example posts |
| GET | /problems/{id}/posts?limit= | labeled posts |
| POST | /problems/{id}/run | {"run_id"} |
| WS | /runs/{run_id}/trace | TraceEvent stream |
| GET | /decisions?department= | decision cards |
| POST | /decisions/{id}/approve | body {"decision","note"} → updated card |
| POST | /personas/ask | body {"problem_id","segment","question"} → {"answer","post_ids"} |
| POST | /ask | body {"question"} → {"answer","chart","post_ids"} |
| GET | /briefing | 3 briefing items |
| GET | /impact/{problem_id} | {"before": [...], "after": [...], "notified": int} |
| GET | /stats | {"posts","open_problems","switch_pct","decisions_waiting"} |
| WS | /feed | new post: {"id","text","source","area","root_causes"} |
| WS | /customer/{customer_id}/notifications | {"title_ar","body_ar","offer"} |
| POST | /slack/actions | Slack button payload → calls resume() |

## 4. Database (Postgres + pgvector)
posts(id, source, operator, text, rating, date, area, is_relevant bool, root_causes text[], switch_intent bool, sentiment, segment, problem_id, embedding vector(1024))
problems(id, json jsonb)
runs(run_id, problem_id, status, created_at)
trace_events(run_id, ts, agent, type, tool, message)
decisions(id, json jsonb, status)
customers, recharges, outages (as the CSVs)
notifications(id, customer_id, payload jsonb, sent_at)
