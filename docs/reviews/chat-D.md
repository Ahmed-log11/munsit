# Chat D: card in Arabic, one product cost, notify wording, personas without bge-m3, MCP warm-up, Riyadh dates, DB copy for Railway

Branch `feat/backend-db`. Nothing committed, pushed or merged. LLM spend: **$0.0046** (1 call).
Final state: backend stopped (port 8002 free, 0 MCP processes left), `infra.reset` → `RESET OK`,
no `nlp/output/notifications.jsonl`, the throwaway restore-test container and the dump file deleted.

## 1. Files changed

| file | change |
| --- | --- |
| `agents/tools/__init__.py` | `cost_of_option` also returns `cost_per_user_sar` (margin lost per customer per month vs the cheapest <30-day plan, never below 0) and `baseline_plan_id`. Moved the math here from `finance()` (same formula, same rounding), plus the helper `_monthly_margin`. Signature unchanged; the MCP `plans` server picks it up automatically. |
| `agents/graph.py` | **FIX 2**: the product agent calls `cost_of_option` (it already has the `plans` server) right after its LLM answer and uses `cost_per_user_sar` in its proposal. `finance()` uses the same field instead of its own math. **FIX 1**: `DEPARTMENT_AR` labels; `arabic_actions()` translates the non-Arabic card actions in **one new cached call** (namespace `agents_card_ar`); the English original is kept in `action_en`; `department_ar` on every action and on the card. **FIX 3**: `notify_message_ar()` → `"تم إشعار 1,182 من 1,374 عميل متأثر (الموافقون على التواصل)"`. Notified = `notify_customers` result (consent applied there), total = `find_affected_customers` count. Used as the `notified` event message (plus `notified` / `affected_customers` fields) and stored on the card (`notified`, `notify_message_ar`). The `notify_customers` tool-call message no longer says all 1,374 agreed to be contacted. |
| `agents/persona.py` | **FIX 4** (chat C §5, adjusted): question vector from `nlp/output/query_embeddings.json` (exact match after `strip()`). Post vectors from **Postgres first** (`posts.embedding`, cached per process), then `embeddings.npy`. bge-m3 (`nlp.embed`) is imported lazily, only for a question not in the JSON, and **never with `LLM_CACHE_ONLY=true`** (that case uses TF-IDF and then the existing in-character fallback answer). Docstring updated. |
| `agents/toolbox.py` | `warm_up()`: one cheap call per MCP server the demo uses (`insights` get_problem, `plans` get_plan_catalog, `customers` find_affected_customers) on the current event loop. Never raises; returns `{server: "ok" or error}`. |
| `backend/main.py` | **FIX 5**: FastAPI `lifespan` starts `_warm_mcp()` as a **background task** when `USE_MCP=true`. Startup doesn't wait for it, and a failure only logs `[startup] MCP warm-up FAILED …`. Logs `[startup] MCP warm-up done in 4.9s: {...}`. Cancelled on shutdown if still running. |
| `backend/repo.py` | **FIX 6**: `approved_on` = Asia/Riyadh date. DB: `(max(sent_at) AT TIME ZONE 'Asia/Riyadh')::date`. Files mode: `_riyadh_date()` (zoneinfo, falls back to fixed UTC+3 if there's no tz database). `after_starts` follows automatically. |
| `docs/deploy.md` | **FIX 7**: §1/§2 rewritten. Create the `vector` extension on Railway first, then `pg_dump -Fc` inside `munsit-db-1` (user/db `munsit`) and `pg_restore --no-owner --no-acl` into `$env:RAILWAY_DB` through the same container. Checks: counts (154 / 9 / embeddings = local / notifications 0) plus an md5 of the prompt-relevant data. The old load steps are kept as "Fallback: rebuild from files". Stale notes in §0/§6 updated (persona fix applied, no warm-up run needed). |
| `cache/agents_card_ar/a8587ce63662ef9eb92ff9e4.json` | **new**, the Arabic actions of the demo card (see §7) |
| `docs/reviews/chat-D.md` | this report |

## 2. Decisions I made on my own
1. **Arabic actions through a separate cached call, not a prompt change.** Changing the department prompts to ask for Arabic would change every department, finance and card cache key (about 11 calls) and could shift finance's numbers (margin -3.8, est_kept 19). The new call only adds a key; every existing key is still hit. If it misses or returns something unusable, the card keeps the original text (no crash). The marketing action is already Arabic, so it's skipped.
2. **`department` stays the English id** (`product`…). `GET /decisions?department=` filters on it, and the contract shows it that way. The Arabic label is the new `department_ar`. The frontend is still placeholders, so nothing breaks.
3. Only the **actions** are Arabic, as asked. The card `title`, `reason` and `finance_note`, and the trace `proposal`/`critique` messages are still English (cached LLM text). See §6 if you want them in Arabic too.
4. **The product agent prices its proposal itself** with `cost_of_option` (affected count = `problem.silent_customers`). The trace now shows `0.0 SAR/user` instead of the LLM's guess of 1.8. Finance still calls `cost_of_option` too, so the "finance checks cost" step stays visible and gets the same number. One extra trace event (27 instead of 26).
5. **Notify**: the message starts with the notified count on purpose. `backend/routes/runs.py` reads the first number of the `notified` message for the phone push (`1,182` → 1182, checked).
6. **"Graceful answer" on a cache-only miss** = the existing in-character fallback (`أنا طالب، وزي ما قال واحد مثلي: «…»` + a real post id). bge-m3 is not loaded, so there's no 20–60 s stall and no memory spike (an OOM risk on Railway). Tested: 200, no torch.
7. **The warm-up is not awaited** in the lifespan. Startup and `/health` stay fast (4.7 s), and a first run that starts during the warm-up reuses the same starting sessions (one worker per server per loop). A failed warm-up doesn't disable MCP itself: the first real call fails the same way and `call_tool` falls back to plain functions, as before. The `network` server isn't warmed (the demo problem doesn't route to network).
8. Only `approved_on` (and `after_starts`) changed to Riyadh. Trace `ts` and `sent_at` are full timestamps with a UTC offset, not dates, so I left them.
9. **deploy.md**: the restore assumes an empty Railway DB (don't run `schema.sql` first, or the restore fails on existing tables). It says to run `infra.reset` before the dump, so rehearsal notifications aren't copied. For a redo it mentions `--clean --if-exists` (drops tables on **Railway only**, clearly marked).
10. **Contract (flagged, `docs/contract.md` NOT edited)**, additive only: card `department_ar`, `notified`, `notify_message_ar`; `actions[].department_ar`, `actions[].action_en`, and `actions[].action` is now Arabic; `notified` TraceEvent extras `notified`, `affected_customers`; `cost_of_option` returns `cost_per_user_sar`, `baseline_plan_id`. Please add these when you next update the contract.

## 3. Checks run

**Cache keys** (cache-only run of the whole graph + 3 personas, before vs after the change, with every key logged):
all 11 agent keys and all 3 persona keys are identical; the only new key is `agents_card_ar/a8587ce6…`. Re-warmed with the API:
**1 call, 339 input + 389 output tokens = $0.0046** (Sonnet 5.5, $2 / $10 per MTok). No other cache file was written or changed.

**Smoke test** (reset → `uvicorn backend.main:app --port 8002`, `LLM_CACHE_ONLY=true`, `USE_MCP=true`, no reload → smoke):

| check | before (old code) | after |
| --- | --- | --- |
| 1 /problems p_validity_28 level | PASS spike, 154 | PASS spike, 154 |
| 2 phone socket | PASS | PASS |
| 3 trace → waiting_approval | PASS 26 events in **17 s** | PASS 27 events in **11 s** |
| 4a affected 1374 / 4b margin -3.8 / 4c no fixtures | PASS | PASS |
| 5a approve | PASS | PASS |
| 5b notified event | PASS `Notified 1182 customers` | PASS `تم إشعار 1,182 من 1,374 عميل متأثر (الموافقون على التواصل)` |
| 6 phone c_0001 | PASS 1.9 s | PASS 1.9 s |
| 7 /impact notified 1182 | PASS, `approved_on=2026-12-06` (UTC, wrong) | PASS, `approved_on=2026-12-07` (Riyadh, right; `after_starts` 2026-12-08) |
| cache misses / tracebacks | 0 / 0 | **0 / 0** |
| **total** | 12/12 | **12/12** |

Card after the change (`GET /decisions`): status approved, `department_ar` المنتجات والباقات; actions
المنتجات والباقات 0.0 · القنوات الرقمية 0.25 · التسويق 0.1 · خدمة العملاء 0.63, all action texts in Arabic with the
numbers kept (30 يوم، 15 جيجا، 75 ريال؛ 3 أيام…؛ 0.25 جيجا). Product cost is 0.0 in the trace, on the card and in
finance's prompt. `notify_message_ar` and `notified` 1182 on the card match the trace event.

**MCP timing (first run after a fresh restart)**:
- before: `get_problem` 22:21:25 → `get_evidence` 22:21:30 = **5 s pause**; run 17 s.
- after: `[startup] MCP warm-up done in 4.9s` (background; `/health` OK at 4.7 s); `get_problem`, `get_evidence`, `routed` all at 22:26:21 = **0 s pause**; run 11 s (≈ 27 × 0.4 s `AGENT_TRACE_DELAY` pacing).
- Failure simulated in-process (`_call_mcp` raising): log `MCP warm-up FAILED …`, startup + `/health` in 0.08 s.

**Personas** (3 demo questions via `POST /personas/ask` on the running server): all 3 **identical** to the
pre-change answers (text and post ids); server log `retrieval: embeddings`, **0 cache misses**. Proof bge-m3
never loaded: **0 torch / c10 / sentence-transformers DLLs** in the uvicorn process (`Get-Process … .Modules`),
working set 144 MB; in-process runs: `torch`/`sentence_transformers` absent from `sys.modules`.
Extra: DB unreachable → `embeddings.npy` fallback, same post ids. Unknown question with cache-only → no bge-m3,
fallback answer, 200.

**Other**: `pytest tests -q` → 16 passed. `_riyadh_date('2026-12-06T22:30:00+00:00')` → 2026-12-07.
**DB copy (FIX 7)** tested against a throwaway `pgvector/pgvector:pg16` container as a stand-in for Railway:
dump 38 MB, restore exit 0 in 13.8 s, local = restored `154|9|7370|7370|0`, md5 equal, HNSW index present.
Container and dump deleted. The project DB was only read (`pg_dump`).

## 4. What failed or was skipped
- Nothing failed.
- **Not tested on Railway itself** (no account): Railway's pgvector version, reaching its proxy URL from inside the container, and memory with MCP. The restore commands were tested only on the local stand-in.
- `USE_MCP=false` was tested in-process only (the cache-key runs used plain tools), not as a server with the smoke test.
- My first "before" start showed `/health` after 272 s. That was my PowerShell probe on `localhost` (IPv6 timeouts), not the app (`import backend.main` takes 3.3 s). Fixed the probe; the timings above aren't affected.

## 5. Message for Hassan
> Hi Hassan, small changes in `agents/` for the demo, all verified (smoke 12/12, 0 cache misses):
> 1. `tools/__init__.py`: `cost_of_option` now also returns `cost_per_user_sar`. It's the old finance math moved into the tool, so the product agent and finance both use the same number. The product agent calls it after its LLM answer, so the trace no longer shows 1.8 while the card shows 0.0.
> 2. `graph.py`: card actions are in Arabic through one extra cached LLM call (`card_ar`; English kept in `action_en`), plus `department_ar` labels. `department` is still the id. The notify message is now `تم إشعار 1,182 من 1,374 عميل متأثر (الموافقون على التواصل)`, built from the tool results, on both the trace event and the card.
> 3. `persona.py`: the chat C fix. Demo-question vectors come from `query_embeddings.json` and post vectors from Postgres; bge-m3 loads only for new questions and never in cache-only mode. Same 3 answers as before, without torch.
> 4. `toolbox.py`: `warm_up()`, called at backend startup, so the first run has no 5 s MCP pause.
> None of the existing prompts changed. Please review `arabic_actions()` and `_embedding_rank()` first.

## 6. What to review first
1. **Commit the new cache file** `cache/agents_card_ar/a8587ce63662ef9eb92ff9e4.json`. It's the only new file in `cache/`. Without it, Railway shows the card actions in English and the log shows a cache miss. If you add or change a demo question or a card action, re-warm `card_ar` (~$0.005 per card).
2. `agents/graph.py` `arabic_actions()` and the card shape (§2.1–2.3, contract flag §2.10). Decide whether title, reason and finance_note should be Arabic too (one more cached call, about $0.01).
3. `backend/main.py` lifespan + `agents/toolbox.warm_up()`: background, never blocks, failure only logged.
4. `docs/deploy.md` §1–§2: the restore must go into an **empty** Railway DB, after `infra.reset`; check the md5 line.
5. `agents/persona.py` `_embedding_rank()`: the order is Postgres vectors → npy → TF-IDF, and there's no bge-m3 in cache-only mode.
