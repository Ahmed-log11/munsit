# Deploy: backend + Postgres on Railway, frontend on Vercel

The deployed backend never loads torch or bge-m3 and runs with `LLM_CACHE_ONLY=true`. Every LLM
answer comes from `cache/`, so the deploy costs nothing in LLM calls and works on venue Wi-Fi.
Files: `Dockerfile`, `.dockerignore`, `requirements-deploy.txt`, `railway.json`.

## 0. Audit (2026-12-07)

### torch / sentence-transformers / bertopic / bge-m3 reachable from `backend.main`
| where | what | when | on the deployed server |
| --- | --- | --- | --- |
| startup (`import backend.main` → routes → `agents` → graph, tools, toolbox, persona, talk) | none | — | `import backend.main` passes with no torch, sentence-transformers, bertopic, transformers or pandas installed (Docker build step + temp-venv test) |
| `agents/persona.py:127` `from nlp.embed import embed` → `nlp/embed.py:31-32` `import torch`, `from sentence_transformers import SentenceTransformer` (bge-m3) | question embedding for persona retrieval | **per request**: `POST /personas/ask`, only if `nlp/output/embeddings.npy` **and** `embedding_ids.csv` exist and `PERSONA_RETRIEVAL != tfidf` | never reached: `.dockerignore` drops both files, so persona uses TF-IDF. Even if reached, `nlp/__init__.py` imports pandas (not installed), so the ImportError is caught → TF-IDF |
| `agents/persona.py:125` `import numpy` | same condition as above | per request | same as above (numpy is installed for the agents/ fix in §6 of `docs/reviews/chat-C.md`) |
| `nlp/cluster.py` (bertopic), `nlp/classify.py`, `nlp/build_problems.py` (pandas) | — | never imported by the backend | not in the request path |

### How `LLM_CACHE_ONLY` works
`common/llm_cache.cached(namespace, prompt, call)`: key = `cache/<namespace>/<sha256(prompt)[:24]>.json`.
- Hit → returns the file. No API key needed.
- Miss with `LLM_CACHE_ONLY=true` → `RuntimeError("Cache miss in cache-only mode …")`. `agents/llm.llm_json`
  catches it, logs `[agents.llm] <ns>: LLM call failed (RuntimeError: Cache miss …)` and returns the
  **rule-based fallback** (the run never crashes; nothing is written).
- The model name is **not** in the key; the prompt is. Prompts contain data read from Postgres (posts,
  customers, recharges), so Railway's DB must hold **exactly** the same data as the laptop (an exact copy
  of the local DB, §2). Any difference = new prompt = cache miss = fallback answer on stage.
- Watch the Railway logs for `Cache miss`; the smoke test can't see it remotely.

### How personas embed the question
`ask_persona` → `persona.retrieve` → `_embedding_rank`: embeds the question **at request time** with
bge-m3 (`nlp.embed.embed`, L2-normalised) and ranks the problem's posts by cosine against
`nlp/output/embeddings.npy`. Without the npy file (the deployed image) it uses TF-IDF.
The top-10 posts go into the prompt, so **the retrieval method changes the cache key**:
| question | TF-IDF key (tracked in git) | embeddings key (laptop) |
| --- | --- | --- |
| لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟ | `d14f6ab1…` | `9f9a6469…` |
| متى يخلص نتك عادة؟ | `b3b1481a…` | `5ca11ad5…` |
| وش أكثر شي يزعجك؟ | `01a4766e…` | `59f3ed72…` |

Both sets are cached, so the deployed server answers all 3 from the cache today, **with the TF-IDF answers**
(different from the laptop's). **Update (chat D):** the agents/ fix from `docs/reviews/chat-C.md` §5 is
applied: the server uses `nlp/output/query_embeddings.json` + `posts.embedding` from Postgres and returns
the laptop's (embeddings) answers without torch. It never loads bge-m3 with `LLM_CACHE_ONLY=true`.

### How `USE_MCP` works, and the recommendation for Railway
`agents/toolbox.call_tool`: `USE_MCP=true` (default) starts the FastMCP servers `insights`, `plans`,
`customers` (and `network` if used) as **stdio child processes** (`python -m mcp_servers.<name>`) on the
first call to each, keeps one session per server open, and calls tools through them. If any MCP call
fails, it switches to the plain functions in `agents/tools` for the rest of the process (`_disable_mcp`).
`USE_MCP=false` calls the plain functions directly.

Measured: the first agents run after a start takes 14–23 s (MCP servers starting), later runs ~11 s.
The 3 MCP processes add ~315 MB RAM (container total 356 MiB vs ~140 MB without).

**Recommendation: `USE_MCP=true` on Railway**, because MCP is part of the architecture story and the
fallback is automatic. **Update (chat D):** the backend now starts and initialises the MCP servers at
startup (FastAPI lifespan, in the background; log line `[startup] MCP warm-up done in …s`), so the first
run after a restart has no 5 s pause and no warm-up run is needed. If the warm-up fails it is logged and
the app starts anyway.
Tradeoff: +315 MB RAM. If the Railway plan is
memory-tight or the pause shows up in rehearsal, set `USE_MCP=false` (same results, no MCP processes).

### Environment variables the code reads
| var | read in | Railway value |
| --- | --- | --- |
| `DATABASE_URL` | `backend/repo.py`, `agents/data.py`, `agents/tools` (notify), `infra/reset.py`, loaders | `${{Postgres.DATABASE_URL}}` (reference variable) |
| `LLM_CACHE_ONLY` | `common/llm_cache.py` | `true` (also the Dockerfile default) |
| `LLM_CACHE_DIR` | `common/llm_cache.py` | unset (= `/app/cache`) |
| `USE_MCP` | `agents/toolbox.py` | `true` (see above) |
| `CORS_ORIGINS` | `backend/main.py` (new) | `https://<project>.vercel.app` (comma-separated, exact origins; default `http://localhost:5173,http://localhost:3000`) |
| `ADMIN_TOKEN` | `backend/main.py` (new) | long random string; unset = `/admin/reset` returns 404 |
| `PORT` | Dockerfile CMD | set by Railway |
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | `agents/llm.py` | **leave unset**: cache-only never calls the API, and no key = no spending even if the flag is lost |
| `ANTHROPIC_API_KEY` | **not read by our code** (the key is `LLM_API_KEY`) | leave unset |
| `PERSONA_RETRIEVAL` | `agents/persona.py` | unset (`tfidf` forces TF-IDF) |
| `AGENT_TRACE_DELAY` | `agents/run.py` | unset (0.4 s pacing between trace events) |
| `LABEL_MODEL`, `CLASSIFY_MODEL` | `nlp/` only | — |
| `X_BEARER_TOKEN`, `YOUTUBE_API_KEY` | `data/collectors/` only | — |
| `SLACK_BOT_TOKEN`, `SLACK_CHANNEL` | in `.env.example`, not read by any code yet | — |
| `VITE_API_URL` | `frontend/src/api.js` | Vercel (§4) |

### What is gitignored, and how runtime files reach Railway
| path | before | now | needed on Railway |
| --- | --- | --- | --- |
| `cache/` | ignored, but 400 files were force-added; **31 newer files untracked** (the demo's current agents/persona/problem-name entries) | un-ignored (`!cache/`) | **yes** |
| `nlp/output/problems.json` | tracked (exception) | same | yes (files fallback; the DB has the same content) |
| `nlp/output/query_embeddings.json` | ignored | un-ignored | yes (agents/ fix) |
| `nlp/output/labeled_posts.csv` | tracked | same | files fallback only |
| `nlp/output/embeddings.npy`, `embedding_ids.csv` | tracked | same | **no** (`.dockerignore`) |
| `data/*.csv`, `data/raw/` | ignored | same | no: the server reads Postgres, loaded from the laptop |

**Decision: commit `cache/` and `query_embeddings.json` to git** (the `.gitignore` exceptions are in place;
you still have to `git add` and commit). Why:
1. Proven risk: a server with only the cache at `HEAD` missed **8** entries in one agents run and showed
   the rule-based card (margin −0.8 % instead of −3.8 %, 20 trace events instead of 26).
2. It works for both deploy paths. A GitHub-linked Railway service only sees git. `railway up` uploads the
   folder but skips `.gitignore`d files (Railway CLI behaviour; verify with your CLI version), so an
   ignored `cache/` would be missing there too.
3. It's 2 MB of JSON with no secrets, and every laptop gets the same cache.

Before deploying, check `git status --short cache nlp/output` → nothing untracked.

## 1. Railway Postgres with pgvector
1. In the Railway project: **New → Template → search "pgvector"** and deploy the Postgres + pgvector
   template (the plain Postgres template may not ship the extension). Use **Postgres 16 or newer**: the
   dump comes from the local `pgvector/pgvector:pg16` container, and `pg_restore` into an older server can fail.
2. Copy the service's **`DATABASE_PUBLIC_URL`** (host like `xxx.proxy.rlwy.net:<port>`). The laptop needs
   this one; the backend service uses the internal `DATABASE_URL` reference.
3. **The `vector` extension must exist on Railway before the restore** (the `embedding vector(1024)`
   column and the HNSW index need it). Everything below runs through the local DB container, so its
   `psql` / `pg_restore` (Postgres 16) are used and nothing has to be installed on the laptop:
```powershell
$env:RAILWAY_DB = "postgresql://postgres:<password>@<host>.proxy.rlwy.net:<port>/railway"   # DATABASE_PUBLIC_URL
docker exec munsit-db-1 psql $env:RAILWAY_DB -c "CREATE EXTENSION IF NOT EXISTS vector"
```
   If this fails with "extension not available", the service isn't the pgvector image.
   Do **not** run `backend/db/schema.sql` on Railway: the restore creates the schema itself, and
   existing tables would make it fail.

## 2. Copy the local DB to Railway (exact copy)
Cached LLM answers only hit when the prompts are byte-identical, and the prompts are built from the DB.
So Railway gets an **exact copy of the local DB** (posts with labels, `problem_id` and embeddings,
problems, customers, recharges, outages), not a rebuild. Local container `munsit-db-1`, user `munsit`,
database `munsit` (from `docker-compose.yml`). PowerShell, from the repo root:
```powershell
# 0. Start from the demo state: run state empty (otherwise rehearsal notifications get copied too)
python -m infra.reset                                     # must end with RESET OK

# 1. Dump the local DB inside the container (custom format)
docker exec munsit-db-1 pg_dump -U munsit -d munsit -Fc -f /tmp/munsit.dump

# 2. Restore into Railway through the same container (no owner / grants: Railway's user differs)
docker exec munsit-db-1 pg_restore --no-owner --no-acl -d $env:RAILWAY_DB /tmp/munsit.dump
docker exec munsit-db-1 rm /tmp/munsit.dump
```
Tested 2026-12-07 against a fresh `pgvector/pgvector:pg16` container (stand-in for Railway): 38 MB dump,
restore exit 0 in ~14 s, every check below identical, HNSW index restored.
The restore expects an **empty** database. To redo it, add `--clean --if-exists` to `pg_restore`: that
drops and recreates the tables **on Railway** (never point it at the local URL).

### Check the copy
```powershell
$q = "SELECT (SELECT count(*) FROM posts WHERE problem_id='p_validity_28') AS p28, (SELECT count(*) FROM problems) AS problems, (SELECT count(*) FROM posts WHERE embedding IS NOT NULL) AS embeddings, (SELECT count(*) FROM posts) AS posts, (SELECT count(*) FROM notifications) AS notifications"
"local:   " + (docker exec munsit-db-1 psql -U munsit -d munsit -Atc $q)
"railway: " + (docker exec munsit-db-1 psql $env:RAILWAY_DB -Atc $q)
```
Expected: both lines equal, `154|9|7370|7370|0` today: **p_validity_28 has 154 posts, 9 problems, the
embedding count matches local**, notifications 0. Stronger check (the data the prompts are built from):
```powershell
$h = "SELECT md5((SELECT string_agg(json::text, '|' ORDER BY id) FROM problems) || (SELECT string_agg(id || coalesce(problem_id,'') || text, '|' ORDER BY id) FROM posts) || (SELECT string_agg(customer_id || segment || plan || consent_contact::text, '|' ORDER BY customer_id) FROM customers) || (SELECT count(*)::text FROM recharges))"
"local:   " + (docker exec munsit-db-1 psql -U munsit -d munsit -Atc $h)
"railway: " + (docker exec munsit-db-1 psql $env:RAILWAY_DB -Atc $h)
```
The two hashes must be equal. Then `python -m infra.reset --dry-run --yes-remote` with
`$env:DATABASE_URL = $env:RAILWAY_DB` (154 / spike checks, run state 0), and
`Remove-Item Env:DATABASE_URL; Remove-Item Env:RAILWAY_DB` to go back to the local DB.

### Fallback: rebuild the data from files (only if the dump/restore can't be used)
The old way. Slower, and any difference from the laptop's data changes prompts (cache misses):
```powershell
$env:DATABASE_URL = "postgresql://postgres:<password>@<host>.proxy.rlwy.net:<port>/railway"
$env:LLM_CACHE_ONLY = "true"                 # build_problems names problems through the cache only
python -c "import os,psycopg; c=psycopg.connect(os.environ['DATABASE_URL'], autocommit=True); c.execute('CREATE EXTENSION IF NOT EXISTS vector'); c.execute(open('backend/db/schema.sql',encoding='utf-8').read()); print('schema ok')"

python -m backend.db.load                    # posts, customers, recharges, outages
python -m nlp.save_labels_db                 # LLM labels on posts
Copy-Item nlp\output\problems.json $env:TEMP\problems.backup.json
python -m nlp.build_problems                 # problems table + posts.problem_id (load.py/save_labels_db don't write them)
git diff --stat nlp/output/problems.json     # must print nothing; if it changed, restore the backup
python -m nlp.embed                          # fills posts.embedding from embeddings.npy (needed for persona retrieval)
python -m infra.reset --dry-run --yes-remote # checks: p_validity_28 = 154 posts, level spike; run state 0

Remove-Item Env:DATABASE_URL; Remove-Item Env:LLM_CACHE_ONLY   # back to the local DB
```
`nlp.save_labels_db` writes only labels; the `problems` table and `posts.problem_id` come only from
`nlp.build_problems` (chat A §2.10), and `posts.embedding` only from `nlp.embed`. Run the same checks as above.

## 3. Railway backend service
1. **New → GitHub repo** (or `railway up` from the repo root). `railway.json` selects the Dockerfile,
   1 replica, health check `/health`.
2. Variables:
   - `DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (use your Postgres service's name)
   - `LLM_CACHE_ONLY` = `true`
   - `USE_MCP` = `true` (or `false`, see §0)
   - `CORS_ORIGINS` = `https://<project>.vercel.app` (add every origin that opens the app; Vercel
     preview URLs are different origins)
   - `ADMIN_TOKEN` = random, e.g. `-join ((48..57)+(97..122) | Get-Random -Count 32 | ForEach-Object {[char]$_})`
   - do **not** set `LLM_API_KEY` / `ANTHROPIC_API_KEY`
3. **Settings → Networking → Generate Domain** → `https://<railway-url>`.
4. Keep **1 replica and 1 worker**: runs, decision cards and the LangGraph MemorySaver live in process memory.

## 4. Vercel (frontend)
- `VITE_API_URL` = `https://<railway-url>` (no trailing slash). `frontend/src/api.js` derives the
  WebSocket URL from it (`https` → `wss`), so traces, `/feed` and the phone socket use `wss://<railway-url>`.
- `VITE_WS_URL` = `wss://<railway-url>`: **not read by the frontend yet**. Optional one-liner for the
  frontend task: `const WS = import.meta.env.VITE_WS_URL || API.replace(/^http/, "ws");`
- `VITE_*` values are baked in at build time: **redeploy** after changing them.
- `api.js` falls back to a copy of the real `problems.json` and shows an "offline" chip when the API is unreachable. If you see "offline" on Vercel, the API URL or CORS is wrong.

## 5. Post-deploy test
```powershell
python infra/smoke_demo.py --base-url https://<railway-url>     # 10/10 expected (no --server-log remotely)
```
Then check the Railway logs: there must be no `Cache miss` and no `Traceback`. The smoke test makes a real
approval (1,182 notifications), so reset afterwards:
```powershell
$env:MUNSIT_ADMIN_TOKEN = "<ADMIN_TOKEN>"
Invoke-RestMethod -Method Post -Uri "https://<railway-url>/admin/reset" -Headers @{ "X-Admin-Token" = $env:MUNSIT_ADMIN_TOKEN }
# or
curl.exe -X POST -H "X-Admin-Token: $env:MUNSIT_ADMIN_TOKEN" https://<railway-url>/admin/reset
```
Expected: `ok: True`, `db_output` ends with `RESET OK`. Then `GET /decisions` → `[]` and
`GET /impact/p_validity_28` → `notified: 0`.
`/admin/reset` = `infra/reset.py` on the DB (same TRUNCATE and checks) + clears runs, decision cards,
resume events and the MemorySaver and restarts run ids at `r_1`. Live sockets (phone, feed) and warm MCP
servers stay. Don't call it while an agents run is streaming. Reload open browser tabs afterwards.

## 6. Before going on stage
- After **every** rehearsal: `POST /admin/reset` (preferred: no restart, MCP stays warm), **or**
  `python -m infra.reset --yes-remote` with the Railway `DATABASE_URL` **plus** a restart of the Railway service.
- After a deploy/restart with `USE_MCP=true`: check the log for `[startup] MCP warm-up done` (no warm-up run needed any more).
- Final check: `GET /decisions` → `[]`, `/impact/p_validity_28` `notified` 0, `/stats` `decisions_waiting` 0,
  Railway logs free of `Cache miss`.
- Fallbacks: `USE_MCP=false` (no MCP processes); the laptop with `uvicorn backend.main:app` + local Docker DB.
