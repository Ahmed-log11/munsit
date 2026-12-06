# Munsit · منصت

Multi-agent AI system that listens to telecom customers (X, YouTube, app reviews), finds the real
problems, routes them to department agents, and closes the loop with "طلبتوا وسوّينا".
Telethon 2026, Track 3: Strengthening Customer Loyalty.

**Source of truth:** [`docs/contract.md`](docs/contract.md). Change it only after telling the team.

## Structure and owners

| Folder | Track | What |
| --- | --- | --- |
| `data/collectors/` | Platform | X, YouTube, Google Play, App Store collectors |
| `data/simulate/` | Platform | customers, recharges, outages |
| `data/fixtures/` | Shared | demo problem `p_validity_28` + sample posts (stubs read these) |
| `backend/` | Platform | FastAPI, WebSockets, Postgres schema and loader |
| `integrations/` | Platform | Slack approval |
| `infra/` | Platform | spike replay, demo reset |
| `nlp/` | AI | labeling, classifier, embeddings, clusters, problem tree, spikes |
| `agents/` | AI | LangGraph agents, tools, personas, Ask Munsit, briefing |
| `mcp_servers/` | AI | FastMCP servers wrapping `agents/tools` |
| `frontend/` | Screens | React + Vite + Tailwind, from the designer's screens |
| `common/` | Shared | LLM cache, fixture loader |
| `designs/` | Design | designer's exports |

Every public function already exists as a **stub** with its contract signature, returning
fixture data. Replace the inside of a stub; never change its signature without updating the contract.
Search for `TODO(AI)` and `TODO(Platform)` to find the work.

## Run

```bash
cp .env.example .env
docker compose up -d                      # Postgres + pgvector, schema applied on first run

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m backend.db.load                 # load fixtures into Postgres
uvicorn backend.main:app --reload         # http://localhost:8000/docs

cd frontend && npm install && npm run dev # http://localhost:5173
```

The backend runs without the database (stubs read fixtures), and the frontend runs without the
backend (`src/api.js` falls back to fixtures).

## Rules

- Each person edits only their track's folders. Shared files (`backend/main.py`,
  `docker-compose.yml`, `docs/contract.md`) change only after a message to the team.
- One branch per track (`ai`, `platform`, `frontend`), merged into `main` every 2–3 hours.
- Every LLM call goes through `common/llm_cache.cached()`. At the venue set `LLM_CACHE_ONLY=true`.
- Never commit `.env`.
