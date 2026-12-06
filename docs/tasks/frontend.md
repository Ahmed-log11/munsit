# Task brief: Frontend — designer's Figma screens → working React app

Owner: Hassan · Folder: `frontend/` only · Branch: `frontend` (start with `git pull origin main`)

## Goal
Turn the designer's Figma screens into the working demo app, wired to the real backend, so the
judges see one smooth story in 3–5 minutes:

**Spike alert (Home) → open the problem and its tree (Problem) → agents debate, finance pushes back
(Agents) → ask the student persona (Persona) → approve (Decision) → the phone gets "طلبتوا وسوّينا" (Phone).**

## What already exists (don't rebuild)
- `frontend/`: React + Vite + Tailwind v4, RTL (`index.html` is `lang="ar" dir="rtl"`), React Router,
  one page per screen in `src/pages/`, a placeholder layout.
- `src/api.js`: every endpoint as a function + `subscribe(path, onMessage)` for WebSockets.
- `src/pages/Agents.jsx` and `src/pages/Phone.jsx` are already wired to their WebSockets: keep that
  logic, replace only the look.
- The backend runs locally and serves real data (agents, personas, decisions). Ahmed is switching the
  problem/stats endpoints from the fixture to Postgres tonight; the response shapes stay the same.

## Setup
```powershell
git pull origin main
git checkout -b frontend
cd frontend
npm install
Copy-Item ..\.env.example ..\.env   # if not done; VITE_API_URL=http://localhost:8000
npm run dev                          # http://localhost:5173
```
Backend in another terminal, from the repo root (no Docker needed: it falls back to the CSV files):
```powershell
$env:LLM_CACHE_ONLY="true"   # replay the cached demo answers, no API calls
uvicorn backend.main:app      # no --reload (MCP + Windows)
```

## How to work with Figma (Figma MCP in Claude Code)
1. In Figma, select a screen's frame → right click → **Copy link to selection**.
2. Give Claude Code that link for ONE screen at a time (order below).
3. First screen only: extract the design tokens (colors, fonts, spacing, radius) into the Tailwind
   theme in `src/index.css`; use an Arabic font (from the design, else IBM Plex Sans Arabic). Every
   later screen reuses these tokens and the shared components.
4. If Figma MCP hits a limit: ask the designer for a PNG export of the frame and use the image instead.

**The Figma file is the reference for the look. The data always comes from the API.** Figma has
placeholder text and numbers (e.g. 2,140 posts, 31%): never copy them into the code.

## Screens, in build order
| # | Screen | Route | Data | Must show |
| --- | --- | --- | --- | --- |
| 1 | Home | `/home` | `api.problems()`, `api.stats()` | problems list sorted by post_count; `level` badge (normal / rising / spike); spike alert on top for any problem with level = spike; totals from stats |
| 2 | Problem | `/problems/:id` | `api.problem(id)` | name, post_count, switch_intent_pct, level, the problem tree (`sub_causes` with counts and levels), daily chart (`daily_counts`, any length: 8 days for p_validity_28, 30 for others), real quotes (`example_posts` with source), segments + silent_customers when present, button "Run agents" → `/agents/:id` |
| 3 | Agents | `/agents/:id` | `api.startRun(id)` + `subscribe('/runs/{run_id}/trace')` | live trace: who speaks (coordinator, product, digital, marketing, care, finance), type (routed, tool_call, proposal, critique, revise, decision_card, waiting_approval, approved, notified). Make finance `critique` and `revise` stand out: that is the "agents debating" moment. When `decision_card` arrives, show it / link to Decision. The socket stays open after approval and streams `approved` → `notified` |
| 4 | Persona | `/persona/:id` | `api.askPersona(problem_id, segment, question)` → `{answer, post_ids}` | chat with the "student" persona; show the cited posts under each answer; 3 suggested questions as chips (the cached demo ones, below) |
| 5 | Decision | `/decision` | `api.decisions()`, `api.approve(id, decision, note)` | the card: title, reason, actions per department with cost, affected_customers, est_kept, margin_impact_pct, finance_note, evidence posts; buttons Approve / Modify / Reject → shows the new status |
| 6 | Phone | `/phone/c_0001` | `subscribe('/customer/c_0001/notifications')` → `{title_ar, body_ar, offer}` | a phone frame, Arabic; the notification card "طلبتوا وسوّينا", the new bundle, a one-tap renewal button. Open it on a real phone on the same Wi-Fi: `http://<laptop-ip>:5173/phone/c_0001` |
| 7 (if time) | Impact | `/impact/:id` | `api.impact(id)` | before/after chart, customers notified |
| — (if time) | Ask Munsit + briefing on Home | | `api.ask(question)`, `api.briefing()` | a question box that answers with a chart; 3 briefing items |

Cut (slides only, don't build): Landing page, live map, Slack, "invite real customers".

Persona demo questions (cached, return instantly):
- لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟
- متى يخلص نتك عادة؟
- وش أكثر شي يزعجك؟

## Data contract reminders (`docs/contract.md` is the source of truth)
- Problem ids: `p_validity_28` (the demo problem), others `p_<root_cause>` (9 problems).
- `level`: `normal` | `rising` | `spike`, on problems and sub-causes. `trend_pct`, `silent_customers` can be `null`: render "—", never "null" or "NaN".
- Arabic text everywhere; numbers can stay Western digits unless the design uses Arabic digits.
- Real demo numbers to expect: p_validity_28 = 154 posts, 3.9% switch intent, spike on Dec 3,
  1,374 affected / silent customers, 53% students; card: 4 actions, margin -3.8%, ~19 kept;
  1,182 customers notified (with consent).

## Fallback data (so screens never break on stage)
`src/api.js` falls back to `src/fixtures/` when the backend is down, but those fixtures are the OLD
fake numbers. Replace them: copy the real `nlp/output/problems.json` to `src/fixtures/problems.json`
and use it for `/problems`, `/problems/{id}` and `/stats` fallbacks. Delete `p_validity_28.json` from
`src/fixtures/` afterwards.

## Checkpoints (show Ahmed)
| # | Done when |
| --- | --- |
| 1 | Tokens + Home: real problems from the backend, p_validity_28 shows the spike badge |
| 2 | Problem page: real tree, real quotes, the 8-day chart |
| 3 | Agents page: run p_validity_28 and watch the live trace, finance pushback visible |
| 4 | Decision + Phone: approve on the laptop → the real phone shows "طلبتوا وسوّينا" |
| 5 | Persona: the 3 questions answer instantly with cited posts |
| 6 | Full story clicks through once without touching the terminal |

## Rules
- Only `frontend/`. Need a backend change or a new field? Tell Ahmed; don't edit `backend/` or the contract.
- One screen at a time, reviewed before the next.
- Follow the designer's file. Where it's silent: modern and clean, not over-designed, not a template dashboard.
- `git config core.autocrlf true` once. Push to `frontend`; Ahmed merges.

## First prompt for Claude Code
```
Read CLAUDE.md, docs/contract.md and docs/tasks/frontend.md. I own frontend/ only.
Step 1: from this Figma file, extract the design tokens into the Tailwind theme (Arabic font, RTL):
<Figma file link>
Step 2: implement the Home frame as src/pages/Home.jsx: <Home frame link>
Every number and name comes from src/api.js, never from the Figma placeholder text.
Shared parts (cards, level badges, charts) go in src/components/. Keep App.jsx routes.
Give me the commands to run, show me checkpoint 1, then wait for the next frame. Don't commit.
```
