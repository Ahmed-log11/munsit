# Chat C: deploy preparation (Railway + Vercel)

Branch `feat/backend-db`. Nothing committed, pushed or deployed. No accounts created. No Postgres writes
except `infra/reset.py` / `/admin/reset` on the **local** DB (run state only), as the brief asks.
No LLM calls (every server ran `LLM_CACHE_ONLY=true` without `LLM_API_KEY`). `cache/` not modified.
Final state: local DB reset (`RESET OK`), ports 8001/8003/8004 free, temp venv and staged copy deleted,
test container and image removed.

## 1. Files changed
| file | change |
| --- | --- |
| `backend/main.py` | CORS origins from `CORS_ORIGINS` (comma-separated, trailing `/` stripped; default `http://localhost:5173`, `http://localhost:3000`). New `POST /admin/reset`: 404 when `ADMIN_TOKEN` is unset, 403 on a wrong/missing `X-Admin-Token` (constant-time compare). Runs `python -m infra.reset --yes-remote` as a subprocess (reset.py unchanged, same TRUNCATE list and checks), then clears `runs.RUNS`, `runs.CARDS_BY_ID`, `live.NOTIFIED`, `agents.run.RESUME_EVENTS`, replaces `agents.run.graph` with a fresh `MemorySaver` graph and restarts run ids at `r_1`. Returns `{ok, db_exit_code, db_output}`; 500 if reset.py exits non-zero. |
| `nlp/precompute_query_embeddings.py` (new) | Embeds the persona demo questions (imported from `agents/try_persona.DEMO_QUESTIONS`, plus optional CLI args) with `nlp.embed.embed` (bge-m3, L2-normalised, same as runtime). Writes `{"model","dim","items"}`; keeps existing items. |
| `nlp/output/query_embeddings.json` (new) | 3 questions × 1024 floats, 68 KB. |
| `.gitignore` | 2 exceptions: `!nlp/output/query_embeddings.json`, `!cache/`. |
| `requirements-deploy.txt` (new) | fastapi, uvicorn[standard], pydantic, psycopg[binary], **psycopg-pool**, python-dotenv, langgraph, langgraph-checkpoint, langchain-core, langchain-mcp-adapters, mcp, langchain-anthropic, anthropic, numpy, httpx, websockets. All pinned to the `.venv` versions. No torch / sentence-transformers / bertopic / transformers / pandas. |
| `Dockerfile` (new) | `python:3.11.6-slim-bookworm` (= `.venv` 3.11.6), non-root user, `LLM_CACHE_ONLY=true` default, `COPY --chown . .`, build-time guards (problems.json, query_embeddings.json, cache dirs present; `.env`, embeddings.npy absent; torch not importable; `import backend.main` works). CMD `exec uvicorn backend.main:app --host 0.0.0.0 --port $PORT --workers 1`. |
| `.dockerignore` (new) | `.env*`, `.venv`, `.git`, `frontend/`, `node_modules`, `designs/`, `data/raw/`, `data/*.csv`, `embeddings.npy`, `embedding_ids.csv`, clusters, logs, `notifications.jsonl`, `nlp/models/`, `docs/`, `tests/`, pycache. |
| `railway.json` (new) | Dockerfile builder, 1 replica, health check `/health`, restart on failure. |
| `docs/deploy.md` (new) | Audit (step 0) + checklist (step 5). |
| `docs/reviews/chat-C.md` | this report |

## 2. Decisions I made on my own
1. **The DB reset reuses `infra/reset.py` through a subprocess** (`python -m infra.reset --yes-remote`). I can't edit infra/, and the TRUNCATE is inside reset.py's `main()`. A subprocess reuses the SQL and all its checks (kept tables, 154 posts, `level`) without copying anything. `--yes-remote` is needed on Railway (non-localhost host); the admin token is the authorisation. I filter out reset.py's "restart the backend now" line from the response, because the endpoint clears memory itself.
2. **Memory reset = what a restart clears**, including `_run_ids` back to 1 (the next card is `d_r_1` again, as after a restart). I **keep** the phone/feed sockets (the demo phone stays connected) and the warm MCP sessions (that's the speed win: 11 s vs 14–23 s on a cold start). An in-flight run would break; don't reset mid-run.
3. **Wrong token → 403, no `ADMIN_TOKEN` → 404** (endpoint looks absent).
4. **`CORS_ORIGINS` replaces the defaults** when set (not merged), so production allows only Vercel unless you list localhost too.
5. **`cache/` goes in git** (un-ignored), not `railway up` only. Reasons in `docs/deploy.md` §0: the test with the `HEAD` cache failed (8 misses), GitHub deploys only see git, and `railway up` skips gitignored files.
6. **Load sequence extended** beyond `backend.db.load` + `nlp.save_labels_db`: these two don't write `problems` or `posts.problem_id` (only `nlp.build_problems` does, chat A §2.10), nor `posts.embedding` (`nlp.embed`). Without `build_problems` the 154 check fails and `/problems` falls back to files. `build_problems` rewrites the local `problems.json`, so the checklist backs it up and checks `git diff`.
7. **No API key on Railway.** The code reads `LLM_API_KEY`, not `ANTHROPIC_API_KEY` (which nothing reads). On a cache hit no key is needed; with no key a miss can't spend money. I listed both as "leave unset".
8. **`USE_MCP=true` recommended**, warm-up run + `/admin/reset` after each deploy. Fallback `USE_MCP=false`.
9. **numpy added to requirements-deploy** for the agents/ fix: it reuses the exact float32 math of `_embedding_rank`, so the ranking (and cache key) is bit-identical to the laptop. httpx + websockets are included so the smoke test can run inside the container.
10. **railway.json** instead of a Procfile (Dockerfile builder; CMD stays in the Dockerfile).
11. **Vercel WSS**: the frontend derives `wss://` from `VITE_API_URL`; there is no WS env var. Documented `VITE_WS_URL` as an optional frontend one-liner, not applied (frontend/ is off limits).
12. **Extra check, not in the brief**: I built the Docker image locally and ran it against the local DB, then deleted the container and image. Nothing pushed.
13. `exec` in the CMD so uvicorn is PID 1 and gets Railway's SIGTERM (stop took 1 s).

## 3. Checks run
**Audit (summary; full tables in `docs/deploy.md` §0)**: nothing heavy at startup. The only torch path is per request: `POST /personas/ask` → `agents/persona.py:127` → `nlp/embed.py` → torch + bge-m3, and only when `embeddings.npy` + `embedding_ids.csv` exist (excluded from the image). `LLM_CACHE_ONLY` miss → RuntimeError → caught → rule-based fallback, logged `Cache miss`. 31 cache files the demo needs were untracked.

**Step 1**: `python -m nlp.precompute_query_embeddings` → 3 questions, 1024 dims, file not ignored (`git check-ignore` matches the `!` rule).

**Step 2: admin reset (local, port 8001, main .venv, `LLM_CACHE_ONLY=true`)**
- no token → 403; wrong token → 403. CORS: `Origin: http://localhost:5173` allowed, other origins get no ACAO header.
- smoke 1: **12/12 PASS** (26 events, 23 s, margin −3.8, phone 1.9 s, notified 1182, 0 cache misses).
- before reset: `/decisions` had `d_r_1`, `/impact` notified 1182.
- `POST /admin/reset` → 200, `ok: true`, `RESET OK` (notifications 1182 → 0, kept tables unchanged, 154 / spike OK).
- after, **no restart**: `/decisions` `[]`, `/impact` notified 0 / approved_on null, `/stats` decisions_waiting 0, `reset --dry-run` all 0.
- smoke 2 on the same process: **12/12 PASS**, run id `r_1` again (so the MemorySaver really was replaced), 11 s (MCP warm).
- `pytest tests -q` → 16 passed.

**Step 4: boot test without torch** (temp venv in `%TEMP%` from requirements-deploy.txt; torch, sentence_transformers, bertopic, transformers, pandas all absent; served from a staged copy of the repo that mirrors the Docker context: no `.env`, no `embeddings.npy`; port 8003)
- `/health` ok; `/problems` 200, 9 problems, p_validity_28 154 / spike, `X-Data-Source: postgres`; CORS follows `CORS_ORIGINS`.
- smoke: **12/12 PASS**, 0 cache misses, 0 tracebacks.
- 3 persona questions: **200, all from the cache, via TF-IDF** (`d14f6ab1…`, `b3b1481a…`, `01a4766e…`); log `retrieval: tfidf`. No failure.
- agents/ fix (§5) monkeypatched in the same venv: all 3 prompts hash to the **laptop's embedding keys** (`9f9a6469…`, `5ca11ad5…`, `59f3ed72…`), answers from cache. Also verified on the laptop path (npy present): same 3 keys, and bge-m3 no longer loads for the demo questions.
- `/admin/reset` on this server: 200, `RESET OK`, `/decisions` `[]`, notified 0.
- **Git-HEAD cache test** (same server, `LLM_CACHE_DIR` = `git archive HEAD cache`): smoke **10/12 FAIL**, 8 cache misses (route, product, care ×2, marketing, finance ×2, card), margin −0.8, 20 events. This is why `cache/` must be committed.
- Stopped (tree kill), temp venv + staged copy deleted, `infra.reset` → `RESET OK`.

**Extra: Docker image** (`docker build` + `docker run -p 8004:8000`, DB via `host.docker.internal`)
- build OK, all guards pass; app 4.2 MB, image 529 MB (base + deps); runs as `munsit`, no `.env` in it.
- smoke **10/10 PASS** (no server-log checks remotely; `docker logs`: 0 misses, 0 tracebacks, MCP active).
- persona: 3/3 from cache (TF-IDF). `/admin/reset` 200 `RESET OK`. Memory 356 MiB (uvicorn 136 MB + 3 MCP servers ~315 MB).
- uvicorn is PID 1 after the `exec` fix; `docker stop` 1 s. Container and image removed.

## 4. What failed or was skipped
- **Git-HEAD cache: 8 misses** (above). Not a code failure: commit the 31 untracked cache files.
- Persona on the torch-free server: **did not fail**. It answers from the TF-IDF cache entries, which differ from the laptop's. The fix in §5 aligns them.
- **Not run against Railway/Vercel** (no accounts): the load steps, `nlp.build_problems` / `nlp.embed` against a remote DB, Railway's pgvector template name, `railway up` honouring `.gitignore` (stated from memory, check your CLI version), real `wss://` through Railway's proxy, CORS from a real Vercel origin.
- `nlp.build_problems` idempotency on `problems.json` not verified (it would write to Postgres). The checklist has a backup + `git diff` step.
- First attempt at the staged copy kept `data/raw` (robocopy ignores relative `/XD` paths); removed it by hand before starting the server.

## 5. Snippets agents/ needs
**a) `agents/persona.py`: persona retrieval without torch** (required for laptop-identical persona answers on Railway).
Add `import json` to the imports, add after `EMB_IDS = …`:
```python
QUERY_EMB = ROOT / "nlp" / "output" / "query_embeddings.json"   # python -m nlp.precompute_query_embeddings
_query_items: dict = {}
```
and replace `_embedding_rank` with:
```python
def _precomputed_query(question: str):
    """bge-m3 vector of a demo question from nlp/output/query_embeddings.json (no torch needed)."""
    if "items" not in _query_items:
        try:
            _query_items["items"] = json.loads(QUERY_EMB.read_text(encoding="utf-8")).get("items", {})
        except (OSError, ValueError):
            _query_items["items"] = {}
    return _query_items["items"].get(question.strip())


def _db_vectors(ids: list[str]) -> dict:
    """posts.embedding from Postgres (the deployed image has no embeddings.npy)."""
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        return {}
    import psycopg
    with psycopg.connect(dsn, connect_timeout=2) as conn:
        rows = conn.execute("SELECT id, embedding::real[] FROM posts "
                            "WHERE id = ANY(%s) AND embedding IS NOT NULL", (ids,)).fetchall()
    return dict(rows)


def _embedding_rank(posts: list[dict], question: str) -> list[tuple[float, dict]] | None:
    if os.getenv("PERSONA_RETRIEVAL", "").lower() == "tfidf":
        return None
    q_pre = _precomputed_query(question)
    have_npy = EMB_NPY.exists() and EMB_IDS.exists()
    if q_pre is None and not have_npy:
        return None  # deployed server + a new question: TF-IDF (never load bge-m3 there)
    try:
        import numpy as np

        if q_pre is not None:
            q = np.asarray(q_pre, dtype=np.float32)
        else:
            from nlp.embed import embed
            q = np.asarray(embed([question])[0], dtype=np.float32)
        q /= np.linalg.norm(q) or 1.0
        if have_npy:
            import csv
            with open(EMB_IDS, encoding="utf-8") as f:
                row = {r["id"]: i for i, r in enumerate(csv.DictReader(f))}
            mat = np.load(EMB_NPY)
            vecs = {p["id"]: mat[row[p["id"]]] for p in posts if p["id"] in row}
        else:
            vecs = {pid: np.asarray(v, dtype=np.float32)
                    for pid, v in _db_vectors([p["id"] for p in posts]).items()}
        ranked = [(float(vecs[p["id"]] @ q / (np.linalg.norm(vecs[p["id"]]) or 1.0)), p)
                  for p in posts if p["id"] in vecs]
        return ranked or None
    except Exception as exc:
        if "emb" not in _logged:
            _logged.add("emb")
            print(f"[agents.persona] embeddings unavailable ({type(exc).__name__}); using TF-IDF", file=sys.stderr)
        return None
```
Docstring line to update: *"Embeddings (bge-m3) when the question is in nlp/output/query_embeddings.json or nlp/output/embeddings.npy + sentence-transformers exist; post vectors from embeddings.npy, else posts.embedding in Postgres; otherwise TF-IDF."*
Requires on Railway: `posts.embedding` filled (`python -m nlp.embed` with the Railway URL, `docs/deploy.md` §2). Without it, `_db_vectors` returns `{}` → TF-IDF → still a cache hit. If you add a demo question, run `python -m nlp.precompute_query_embeddings "<question>"` **and** warm its cache on the laptop.
Tested as a monkeypatch: same 3 embedding keys on the torch-free venv (DB vectors) and on the laptop (npy).

**b) Optional, not agents/**: frontend `api.js`: `const WS = import.meta.env.VITE_WS_URL || API.replace(/^http/, "ws");`

No other agents/ change is needed: `/admin/reset` handles the run state from `backend/main.py`, and it keeps MCP warm (this replaces chat B §5a; chat B §5d warm-up is still useful after a cold start).

## 6. What to review first
1. **Commit the cache**: `git status --short cache` lists 31 untracked files (agents run, embedding persona answers, 17 problem names). Without them the Railway demo shows the rule-based card. Also commit `nlp/output/query_embeddings.json`.
2. `backend/main.py` `/admin/reset`: the subprocess call (`--yes-remote`) and `_reset_memory` (graph swap, run-id restart, what's kept).
3. `docs/deploy.md` §2: the load order, especially `nlp.build_problems` rewriting `problems.json` (backup + `git diff`).
4. §5a (persona fix) and whether you want laptop-identical persona answers on stage (else TF-IDF answers, also cached).
5. `USE_MCP=true` on Railway: +315 MB RAM; check your Railway plan's memory limit.
