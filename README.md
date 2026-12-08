
<img width="323" height="141" alt="image" src="https://github.com/user-attachments/assets/66f81d86-191b-4246-ba44-f9b01b6cc695" />

# Munsit · منصت

**Hear every customer. Fix what makes them leave.**

Munsit is a multi-agent AI system for telecom customer loyalty. It listens to what customers **say**
(app reviews, YouTube comments, X posts, in Saudi dialect) and what they **do** (recharge and usage
behavior), finds the real problems behind them, sends each problem to AI department agents that
propose fixes, lets a finance agent check the cost and a human approve, then tells the affected
customers **"طلبتوا وسوّينا"** (you asked, we did it) and measures the impact.

Telethon 2026 · Track 3: Strengthening Customer Loyalty.

## Live demo

| | Link |
| --- | --- |
| Landing page | https://munsit-tawny.vercel.app/ |
| Dashboard (Pain radar) | https://munsit-tawny.vercel.app/radar |
| Customer phone | https://munsit-tawny.vercel.app/phone/c_0001 |
| API (Swagger docs) | https://munsit-production-60d28f48.up.railway.app/docs |

The deployed demo runs entirely from a cache of recorded AI answers (`LLM_CACHE_ONLY=true`), so it
costs nothing to use and behaves the same on any network. Questions outside the demo get a polite
"not in the demo" answer.

**Demo path:** Radar (spike) → Problem tree → Agents room → Persona → Decisions (approve) → Phone →
Impact. Open the phone link in a second window before you approve.

## The story in numbers

- **7,370** real customer posts from Google Play, App Store, YouTube and X; **4,386** are relevant complaints.
- They group into **9 problems**. One of them, **"28-day validity / data expires early"**, spiked on
  **3 December** (12 posts in a day versus about 3 normally).
- **154 customers complained, but 1,374 are affected**, most of them silently (students 53%, delivery drivers 29%).
- The agents propose a full-month bundle; finance pushes back on a costly part; the final plan has a
  margin impact of **−3.8%**.
- After approval, the **1,182** affected customers who agreed to be contacted get the message.

## How it works

| Step | What happens | Built with |
| --- | --- | --- |
| 1. Listen | Collect reviews, comments and posts; simulate customer usage | Python collectors, X API, YouTube Data API |
| 2. Understand | Label each post (9 root causes, intent to switch, sentiment, segment); embed; cluster into problems and sub-causes; detect spikes; count silent affected customers | Claude (labeling, naming), bge-m3 embeddings, BERTopic + KMeans, rolling z-score |
| 3. Propose | A coordinator routes the problem to department agents that propose fixes using tools on real data; a finance critic enforces a 5% margin cap and forces revisions | LangGraph, 4 MCP tool servers (FastMCP), Claude |
| 4. Decide | Test an option with AI personas (student, driver, visitor) that answer from real posts and cite them; a human approves, modifies or rejects | RAG over pgvector, LangGraph interrupt |
| 5. Close the loop | Notify the affected customers who consented; measure complaints before and after | FastAPI WebSockets, Postgres |

```mermaid
flowchart LR
    A[Posts: Google Play, App Store,<br/>YouTube, X] --> B[LLM labeling<br/>9 root causes]
    S[Simulated customers<br/>and recharges] --> E
    B --> C[bge-m3 embeddings<br/>+ BERTopic clusters]
    C --> D[Problems, sub-causes,<br/>spikes]
    D --> E[(Postgres + pgvector)]
    E --> F[LangGraph agents<br/>+ MCP tools]
    F --> G[Finance critic]
    G --> H[Decision card]
    H -->|human approves| I[Notify customers]
    E --> P[Personas: RAG<br/>with cited posts]
    E --> API[FastAPI + WebSockets]
    F --> API
    P --> API
    I --> API
    API --> UI[React dashboard<br/>+ customer phone]
```

## Screens

| Screen | Route | What it shows |
| --- | --- | --- |
| Landing | `/` | What Munsit is, the five steps, the teams it serves |
| Pain radar | `/radar` | All problems as a live radar, the spike alert, top problems, the morning briefing |
| Problem tree | `/problems/:id` | Sub-causes, daily posts with the spike, who is affected, real quotes |
| Posts | `/problems/:id/posts` | The real posts behind a problem |
| Agents room | `/agents/:id` | The live agents meeting: routing, proposals, finance pushback, the decision card |
| Persona | `/persona/:id/:segment` | Interview an AI customer persona; answers cite real post IDs |
| Decisions | `/decisions` | Decision cards to approve, modify or reject |
| Phone | `/phone/:customerId` | The customer's phone receiving "طلبتوا وسوّينا" live |
| Impact | `/impact/:id` | Complaints before (real) and after (simulated, labeled), customers notified |
| Ask Munsit | `/ask` | Ask a question about the data in plain language |

Every screen works in Arabic (RTL) and English, light and dark, on desktop and phone.

## Tech stack

| Layer | Technology |
| --- | --- |
| Data | Python collectors (`google-play-scraper`, Apple RSS, YouTube Data API, X API v2), simulated customers (seed 42) |
| NLP | Claude Sonnet / Haiku for labeling, bge-m3 (sentence-transformers) embeddings, BERTopic + KMeans, z-score spike detection |
| Agents | LangGraph (orchestrator-workers, interrupt for approval, live event stream), FastMCP servers via langchain-mcp-adapters, Claude Sonnet |
| Personas | Retrieval over pgvector embeddings + Claude, answers must cite post IDs |
| Backend | FastAPI, WebSockets, Postgres 16+ with pgvector, Docker |
| Frontend | React, Vite, Tailwind v4, IBM Plex Sans / Arabic, AR/EN i18n |
| Reliability | Every LLM call goes through `common/llm_cache.cached()`; cache-only mode for the demo |
| Deploy | Backend + Postgres (pgvector) on Railway, frontend on Vercel |

## Repository

| Folder | What |
| --- | --- |
| `data/collectors/` | Google Play, App Store, YouTube and X collectors |
| `data/simulate/` | Simulated customers, recharges and outages |
| `nlp/` | LLM labeling, embeddings, clustering, problem tree, spikes |
| `agents/` | LangGraph graph, tools, personas, Ask Munsit, briefing |
| `mcp_servers/` | FastMCP servers: insights, plans, customers, network |
| `backend/` | FastAPI app, WebSockets, Postgres schema and loader |
| `frontend/` | React app, built from the Figma design |
| `common/` | LLM cache |
| `cache/` | Recorded LLM answers used by the demo |
| `infra/` | Demo reset, smoke test, end-to-end browser test |
| `tests/` | Backend tests (pytest) |
| `docs/` | [`contract.md`](docs/contract.md) (API, file formats, DB tables), [`deploy.md`](docs/deploy.md), work reports in `docs/reviews/` |

## Run locally

Requirements: Python 3.11+, Node 20+, Docker.

```bash
cp .env.example .env                      # fill in LLM_API_KEY only if you want new AI calls
docker compose up -d                      # Postgres + pgvector

python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# backend, using the recorded AI answers
LLM_CACHE_ONLY=true uvicorn backend.main:app --port 8000    # http://localhost:8000/docs

# frontend
cd frontend && npm install && npm run dev                   # http://localhost:5173
```

The database needs the collected and simulated data. The raw collected posts are not in the repo;
the labeled posts and the problems are in `nlp/output/`. To rebuild everything from scratch (needs
API keys for X, YouTube and the LLM):

```bash
# collect posts with data/collectors/*, then:
python -m data.build_posts                # data/posts.csv
python -m data.simulate.make_sim          # customers, recharges, outages
python -m backend.db.load                 # load into Postgres
python -m nlp.label_llm                   # LLM labels (cached)
python -m nlp.save_labels_db
python -m nlp.embed                       # bge-m3 embeddings
python -m nlp.build_problems              # problems, sub-causes, spikes
```

Without the database, the backend serves the problems from `nlp/output/` and the frontend shows an
"offline" chip; the agents, personas and notifications need the database.

### Demo tools

```bash
python -m infra.reset                                   # back to the demo starting state (then restart the backend)
python -m infra.smoke_demo --base-url http://localhost:8000
python infra/e2e_demo.py --frontend-url http://localhost:5173 --api-url http://localhost:8000
pytest
```

On the deployed backend, `POST /admin/reset` (header `X-Admin-Token`) resets the demo without a
restart. See [`docs/deploy.md`](docs/deploy.md).

## Limitations and future work

| Limitation | Future work |
| --- | --- |
| Customer usage, segments and consent are simulated | Connect to the operator's CRM and usage data |
| Posts were collected once, X only for the last 7 days | Continuous collection and live replay |
| Labels come from an LLM, without a measured accuracy table | Fine-tune an Arabic model (MARBERT) on the labels and report accuracy |
| The "after" side of the impact is simulated | Measure real complaints and churn after each decision |
| Personas are AI, built from public posts | Invite real customers who consented to confirm the decision |
| The demo answers only recorded questions | Run with live AI calls in production |

## Team

- **Ahmed Alluqmani**: AI Engineer
- **Hassan Alsuwaiq**: Product developer
- **Lina Alshahwan**: UI/UX Designer
