# Task brief: Frontend — the full Munsit app from the Figma design

Owner: Hassan · Folder: `frontend/` only · Branch: `frontend` (start with `git pull origin main`)
Figma: https://www.figma.com/design/D4gFy0ZrNuX6eMKvhVN7JK/Munsit (pages: **Brand & Design System**, **Screens**; ignore **old ver**)

## Goal
Build the whole app from the Figma file in one pass, as **real product, not a mockup**: every number,
name, quote and status comes from the backend. Ahmed reviews everything at the end.

Demo story it must carry (3–5 minutes):
**Pain radar spike → Problem tree → Agents room (finance pushes back) → Persona interview → Decision →
customer's phone gets "طلبتوا وسوّينا" → Impact.**

## Non-negotiable rules
1. **Real data only.** The Figma screens are full of placeholder content (2,140 posts, 31%, 660 kept,
   "Weak coverage, north Riyadh", 14 problems, 12,720 posts, Google Maps 240, "X, simulated 2,100"…).
   Never copy a number, problem name, quote or count from Figma into code. If the backend has no data
   for an element, **hide the element** (or show an honest empty state). No hard-coded demo content,
   no buttons that do nothing.
2. **Bilingual, both directions.** Arabic (RTL) and English (LTR) with the language toggle in the
   sidebar. Create the translation files yourself: `src/i18n/en.json` and `src/i18n/ar.json` (same
   keys), plus a tiny `useT()` hook / context (no heavy i18n library needed). Every UI string goes
   through it, nothing hard-coded in JSX. English from the Figma text; Arabic written naturally
   (clear Modern Standard Arabic with a Saudi business tone, not word-for-word translation).
   Remember the chosen language in localStorage (wrapped in try/catch).
   Data text (posts, persona answers, agent messages) is shown as it comes, with `dir="auto"`.
   Switching language flips `<html dir>` and `lang`; layout uses logical Tailwind classes
   (`ms-/me-`, `ps-/pe-`, `start-/end-`, `text-start`), never `left/right`.
3. **Responsive.** Designed at 1440px; must work well from 1280 down to 1024 (laptop / projector),
   usable on tablet, and the Customer phone screen at 360–430px (it will be opened on a real phone).
   Sidebar collapses below 1024. Use fluid type (`clamp()`) based on the Figma type scale.
4. **Design fidelity from tokens, not pixels.** Extract the design tokens once and use them everywhere.
5. Only `frontend/`. Need a backend field? Write it in the request list at the end of your report;
   never edit `backend/`, `nlp/`, `agents/` or `docs/contract.md`.

## Stack (already set up — keep it)
React + Vite + **Tailwind CSS v4** (`@import "tailwindcss"` + `@theme` in `src/index.css`), React
Router, `src/api.js` (all endpoints + `subscribe()` for WebSockets). Agents and Phone pages already
have working WebSocket logic: keep it, restyle it. Add only small, common libraries if needed
(e.g. a chart library like Recharts); no UI kits.

## Design system (from the "Brand & Design System" page)
Tokens found in the file (use these names as CSS variables in `@theme`):
- Colors: `--accent #6a3de0`, `--accent-deep #43209a`, `--tint #f6f3ff`, `--tint-2 #ede7ff`,
  `--tint-border #dcd0ff`, `--ink #19152b`, `--ink-2 #3f3a56`, `--ink-3 #625c7a`, `--bg #f8f7fb`,
  `--surface #fff`, `--line #e6e3ef`, `--line-strong #d3cfe0`, `--band #2c1566`, `--band-deep #170b38`,
  `--voice #f2a33a` (listening dot), `--spike #c92a3e`, `--spike-bg #fff0f1`, `--spike-ink #b42335`,
  `--fixed-ink #17804a`, chart `--chart-300/400/500`.
- Radius 8 / 12 / 16 / 20 / 28 / pill. Spacing 4 / 8 / 12 / 16 / 24 / 32 / 40 / 64.
- Type: IBM Plex Sans (Latin) + IBM Plex Sans Arabic. Scale: H1 32/40 bold, H3 18/26, Lead 18/28,
  Body 15/24, Small 14/22, Label 13/18, Caption 12/16.
- Theme toggle (light / dark): pull the dark values from the design system page with Figma MCP. If
  the file has no dark values, ship light only and hide the toggle.
Get the exact values with Figma MCP (`get_variable_defs`) rather than trusting this list blindly.

## Screens → data (build order = demo order)
| # | Figma frame | Route | Backend | Notes |
| --- | --- | --- | --- | --- |
| 0 | Sidebar (shared) | layout | `api.stats()`, `api.decisions()` | nav counts are real (problems count, decisions waiting); "Listening · N sources" from stats |
| 2 | **Pain radar** | `/` | `api.problems()`, `api.stats()`, `api.briefing()`, `api.ask()` | radar: one bubble per problem, distance from centre = switch_intent_pct, size = post_count, red ring when `level = spike`; Top problems list sorted by post_count with level badge; spike banner for the spiking problem → Problem page; Morning briefing from `/briefing`; Ask box → screen 9; "Listening to" chips with real counts per source (needs backend field, see requests) |
| 3 | **Problem tree** | `/problems/:id` | `api.problem(id)` | header chips: post_count, trend (hide if null), switch %, level; tree from `sub_causes` (name, count, level); chart from `daily_counts` (any length: 8 days for p_validity_28) with a dashed average; "What customers say" = `example_posts` with source; "Who is affected" = `segments` + `silent_customers` (hide when empty / null); "See all posts" → screen 10; "Send to department agents" → Agents room |
| 10 | Customer posts | `/problems/:id/posts` | `api.posts(id, limit)` | list with source, date, operator, sentiment |
| 4 | **Agents room** | `/agents/:id` | `api.startRun(id)` + `subscribe('/runs/{run_id}/trace')` | everything is derived from the live trace events: participant chips status (routed / proposed / revising / reviewed / not needed), one message card per `proposal` / `critique` / `revise` (finance cards highlighted: this is the "agents debate" moment), the dark live-trace panel, "Where the meeting stands" built from proposals + finance critiques; "Build decision card" enabled when `decision_card` arrives → Decision |
| 5 / 5b–5d | **Persona interview** (student, driver, visitor) | `/persona/:id/:segment` | `api.askPersona(problem_id, segment, question)` → `{answer, post_ids}` | chat; show the cited posts under each answer; suggested-question chips (the cached demo ones below); hide "Reaction summary" and "talk to real customers" (no backend) |
| 6 / 6b | **Decision inbox** | `/decisions` | `api.decisions()`, `api.approve(id, decision, note)` | card: title, reason, actions per department with cost, affected_customers, est_kept, margin_impact_pct, finance_note, evidence posts; Approve / Modify (overlay, sends note) / Reject (overlay) → overlay "Approved" → link to phone + impact; hide the Slack/Teams panel and "Likely to stay · persona test" |
| 8 | **Customer phone** | `/phone/:customerId` (`c_0001`) | `subscribe('/customer/{id}/notifications')` | Arabic, mobile-first, the "طلبتوا وسوّينا" card with the offer and one-tap renewal |
| 7 | **Impact** | `/impact/:id` | `api.impact(id)` | before (real) vs after; the "after" curve is a simulation: label it clearly ("projected / simulated"); customers notified (real) |
| 9 | Ask Munsit · answer | `/ask?q=` | `api.ask(question)` → `{answer, chart, post_ids}` | render `chart` (type, x, y, data) and the cited posts |
| 1 | Landing page | `/welcome` | none (static) | build last, only if everything above is done |
| — | Overlays: filters (sources, plan, period, problem) | | | only if they really filter data the API returns; otherwise hide the filter buttons |

Persona demo questions (cached, instant):
- لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟
- متى يخلص نتك عادة؟
- وش أكثر شي يزعجك؟

Real numbers to expect (sanity check, never hard-code): 9 problems; p_validity_28 = 154 posts,
3.9% switch, level spike (Dec 3), 1,374 silent/affected customers, students 53%; decision card:
4 actions, margin −3.8%, ~19 kept; 1,182 notified.

## Fallback when the backend is down
`src/api.js` falls back to `src/fixtures/`, which still holds OLD fake numbers. Replace them with a
copy of the real `nlp/output/problems.json` (used for `/problems`, `/problems/{id}`, `/stats`), and
delete `src/fixtures/p_validity_28.json`.

## How to work
1. Read `CLAUDE.md`, `docs/contract.md`, this file. Use Figma MCP on each frame (`get_design_context`,
   `get_screenshot`) and the design system page.
2. Order: tokens + fonts + i18n + theme → layout (sidebar, responsive shell) → shared components
   (button, chip, level badge, card, avatar, chart, overlay) → screens in the table order.
3. Run the backend locally while building (no Docker needed, it reads the CSVs):
   `$env:LLM_CACHE_ONLY="true"; uvicorn backend.main:app` (no `--reload`), frontend `npm run dev`.
4. Before finishing, click through the full demo story in both languages and at 1280 and 1024 widths.

## Final report (one message, for Ahmed's review)
- screens done / partly done / hidden, with the reason for anything hidden
- screenshots or a short list of what each screen shows from real data
- **backend requests**: fields the design needs that the API doesn't return yet. Expected ones:
  `level` in `GET /problems`; per-source post counts in `GET /stats`; a one-line problem summary
  (the dark "In one line" banner); post count behind each persona
- the translation keys, and any Arabic wording you weren't sure about
- anything you assumed

## Rules
- One branch `frontend`; push it, Ahmed merges. `git config core.autocrlf true` once.
- Don't commit `.env`.
