# Munsit · منصت — instructions for Claude

Team project for Telethon 2026 (AI × Telecom hackathon, Track 3: Strengthening Customer Loyalty).
Two build days, then slides and a live demo. Prefer the simplest thing that works for a live demo.

## What Munsit is
A multi-agent AI system that listens to what Saudi telecom customers say (X, YouTube, app reviews,
in Saudi dialect) and do (prepaid usage), classifies complaints by root cause and intent to switch,
clusters them into problems, detects spikes, and routes each problem to department agents
(network, product, digital, marketing, care) that propose actions. A finance critic checks cost.
A human approves. Affected customers receive "طلبتوا وسوّينا", and impact is measured.
Managers can interview AI personas built from real customer voices.

Demo story: "28-day validity / data expires early" → spike → problem tree → agents propose a
full-month bundle → manager asks the "student" persona → approves → customers get the
notification on their phone.

## Operators we collect for
stc, Mobily, Zain, Virgin Mobile (core). Lebara and Salam if time allows.

## Source of truth
`docs/contract.md` defines every file format, function signature, endpoint and table.
Never change it silently: if a change is needed, stop and say so.

## Repo layout and owners
- `data/` collectors + simulated data — Platform track
- `backend/` FastAPI, WebSockets, Postgres + pgvector — Platform track
- `integrations/` Slack — Platform track; `infra/` replay, reset — Platform track
- `nlp/` labeling, classifier, embeddings, clusters, spikes — AI track
- `agents/` LangGraph agents, tools, personas — AI track; `mcp_servers/` FastMCP — AI track
- `frontend/` React + Vite + Tailwind, from the designer's screens — designer
- `common/` LLM cache, fixture loader — shared

Every public function exists as a stub with its contract signature, returning fixture data from
`data/fixtures/`. Replace the inside; keep the signature. `TODO(AI)` / `TODO(Platform)` mark the work.

## Stack
Python, FastAPI, Postgres + pgvector, WebSockets, Docker. LLM labeling via API → fine-tuned
MARBERT (UBC-NLP/MARBERT); bge-m3 embeddings + BERTopic; rolling z-score for spikes.
LangGraph (orchestrator-workers, interrupt for approval, astream_events for the live trace);
tools as plain Python in `agents/tools`, wrapped by FastMCP servers via langchain-mcp-adapters
(`USE_MCP=false` falls back). Personas: RAG over labeled posts, answers cite post IDs.

## How to work with us
- Build step by step in small chunks we can review; never the whole thing at once.
- Say which file each piece of code goes in. Stay inside the folders of the task you were given.
- Never commit, push or open pull requests.
- Every LLM call goes through `common/llm_cache.cached()` so the demo works on slow venue Wi-Fi.
- Always offer the fallback when something risks the deadline (LLM labels everything instead of
  fine-tuning; plain Python tools instead of MCP; simulated top-up instead of live X).
- Mark stretch goals as stretch.
- Answer in the language of the question (Arabic or English).

## Environment
Windows + PowerShell: no `&&`, no `source`. Activate with `.venv\Scripts\Activate.ps1`.
Run Python modules from the repo root: `python -m backend.db.load`, `uvicorn backend.main:app --reload`.
