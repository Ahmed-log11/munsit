# Task brief: AI track — tonight (Hassan)

Owner: Hassan · Folders: `agents/`, `mcp_servers/` · Branch: `ai` (start with `git pull origin main`)

## Goal for tonight
The agents and personas run on **real data with real Claude**, so that when Ahmed's
`build_problems()` lands, the full demo works end to end:
real problem → agents → decision card → approve → phone.

**You are never blocked by Ahmed.** Everything below works before `problems.json` exists:
- problem ids map to root causes: `p_validity_28` → `validity_plan`, `p_<root_cause>` → `<root_cause>`
- until `posts.problem_id` is filled, a problem's posts = relevant posts whose `root_causes` contains its root cause
- no Docker on your machine → every read has a CSV fallback (below)

## Data you need locally
```powershell
git pull origin main
python -m data.simulate.make_sim      # customers / recharges / outages (same seed = same files as Ahmed)
```
- `data/posts.csv` is in git; `nlp/output/labeled_posts.csv` you already have
- `.env`: `LLM_API_KEY`, `LLM_MODEL=claude-sonnet-5-5`, `LABEL_MODEL=claude-haiku-5-5`, `USE_MCP=true`

## Tasks, in order

### 1. `agents/data.py` — one data-access layer (30 min)
- `load_posts()`, `load_customers()`, `load_recharges()`, `load_outages()`, `load_problems()`
- Postgres if `DATABASE_URL` is reachable, else the CSVs (`nlp/output/labeled_posts.csv`,
  `data/*.csv`, `nlp/output/problems.json` → fixture). Cache in memory; log which source was used once.
- `posts_for_problem(problem_id)`: `problem_id` match if filled, else root-cause match (relevant only).
- `affected_customers(problem_id, segment=None)`: for `p_validity_28` = contract definition
  (28-day plan AND `data_runout_day <= 23` in ≥ 2 of 3 cycles), consent filter. Other problems: empty for now.

### 2. Tools on real data — `agents/tools/__init__.py` (45 min)
| Tool | Real behaviour |
| --- | --- |
| `get_problem` | from `load_problems()`; if the problem isn't there yet, build a minimal one from its posts (name, root_cause, post_count, switch_intent_pct, example_post_ids) |
| `get_evidence(problem_id, limit)` | real posts of the problem: relevant, text > 30 chars, mix of sources, newest first, prefer X and reviews |
| `get_outages(area)` | from outages |
| `find_affected_customers(problem_id, segment)` | `{"count", "customer_ids"}` from `affected_customers()` — expect 1,374 for `p_validity_28`, `c_0001` included |
| `notify_customers(...)` | append to `notifications` (DB) or `nlp/output/notifications.jsonl`; return `{"notified": n}` |
| `get_plan_catalog`, `cost_of_option` | unchanged |

Keep signatures. MCP servers wrap the same functions, so nothing changes there.

### 3. Real Claude run (45 min)
- `python -m agents.try_graph` with the key. **No `LLM call failed` lines allowed** in the console.
- Read every proposal: specific, uses the real quotes and numbers, the marketing message is natural
  Saudi Arabic starting with "طلبتوا وسوّينا", finance still pushes back once (care's first idea over budget).
- Card numbers must be consistent: affected 1,374, real post count, real switch %.
- Fix prompts only where the output is wrong. Run 3 times; keep the best run cached (pre-warm).

### 4. Personas — `agents/talk.py: ask_persona(problem_id, segment, question)` (1–1.5 h)
- **Profile** (who they are) from simulated data: the segment's share of affected customers, typical
  plan, average `data_runout_day`, top areas. Labels in posts rarely say "student" (29 posts), so the
  profile never comes from post segments.
- **Voice** (what they say) from the problem's real posts: retrieve the 8–12 most relevant to the
  question — embeddings if `nlp/output/embeddings.npy` exists (Ahmed is producing it), else TF-IDF.
- Answer in first person, Saudi dialect, 2–4 sentences, only from the retrieved posts + profile;
  return `{"answer", "post_ids"}` with the posts actually used. If the posts don't cover the question,
  say so in character instead of inventing.
- Pre-warm 3 demo questions for the student on `p_validity_28`, e.g.
  "لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟", "متى يخلص نتك عادة؟", "وش أكثر شي يزعجك؟"

### 5. Stretch, only if 1–4 are done
- `ask_munsit(question)` and `briefing()` on real data (answer + chart spec / 3 items with problem ids).

## Checkpoints (show Ahmed)
| # | Done when |
| --- | --- |
| 1 | `find_affected_customers("p_validity_28")` returns 1,374 with `c_0001`; `get_evidence` returns real quotes |
| 2 | `try_graph` on real Claude: 0 fallbacks, sensible proposals, card with real numbers |
| 3 | Through the backend (Ahmed's machine): run → trace → approve → phone notification |
| 4 | Student persona answers the 3 demo questions with real post ids |

## Rules
- Only `agents/` and `mcp_servers/`. Need something elsewhere (contract, backend)? Tell Ahmed.
- Every LLM call through `common/llm_cache.cached()`; commit the cache files you want for the demo.
- Line endings: `git config core.autocrlf true` once, so commits don't rewrite whole files.
- Push to `ai`; Ahmed merges.

## First prompt for Claude Code
```
Read CLAUDE.md, docs/contract.md and docs/tasks/ai-tonight.md. I own agents/ and mcp_servers/.
Work through tasks 1-4 in order. Start with task 1 (agents/data.py with the CSV fallback,
since I have no Docker) and task 2 (tools on real data), then show me checkpoint 1.
Keep every tool signature exactly. Small steps; I run the commands. Don't commit.
```
