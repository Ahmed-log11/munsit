# Test F: pre-deploy test of the merged frontend (main @ af70e72)

Branch `main`. Nothing committed, pushed or merged. **No LLM spending:** every backend ran with `LLM_CACHE_ONLY=true`
and a dummy `LLM_API_KEY`. `cache/` was not touched, and no rows were deleted from kept tables.
Backend: port 8000, `USE_MCP=true`, no `--reload`. Frontend: Vite dev server on 5173. Browser: Playwright Chromium 159, headless.
Final state: both servers stopped, `infra.reset` → `RESET OK`.

Note: when I started, a uvicorn on 8000 and a Vite on 5173 from an earlier session were still running. I stopped both
(process trees) to run with the required settings.

## 1. Verdict: **yes, after fixes**

The demo story works end to end in a real browser, in Arabic, on the first try:
- the agents' decision card is ready in **10.9 s**;
- the phone shows "طلبتوا وسوّينا" **2.0 s** after Approve;
- 154, 1,374, 1,182 and -3.8% each appear on the right screen;
- there are 0 console errors, 0 failed requests and 0 cache misses on the demo path.

There was **one blocker**, and it only affects the deployed site. Vercel has no SPA rewrite, so opening `/phone/c_0001` on the
real phone, or refreshing any page except `/`, would return a 404. It is fixed in this branch (`frontend/vercel.json`, §3)
but not yet tested on Vercel. Before going on stage I recommend **S1** (the phone socket never reconnects). It is not a
blocker, but on venue Wi-Fi it is the most likely way for the climax to fail.

## 2. Issues

| # | severity | screen | what happens | where | suggested fix |
| --- | --- | --- | --- | --- | --- |
| B1 | **BLOCKER** (fixed) | all, on Vercel | No SPA rewrite. A direct load or refresh of `/phone/c_0001`, `/problems/…`, `/decisions` etc. returns Vercel's 404. The demo opens `/phone/c_0001` directly on a real phone. | no `vercel.json` | **Fixed:** `frontend/vercel.json` rewrites everything to `/index.html`. Vercel's Root Directory must be `frontend`. |
| S1 | SHOULD FIX | Phone | The phone WebSocket has **no reconnect**. One Wi-Fi blip or proxy idle-close leaves it on "غير متصل" for good. The push only goes to sockets open at approval time (`live.push_notification`), so the notification is lost silently. Reloading the phone after approval shows nothing either. | `frontend/src/api.js:75-84` `subscribe`, `pages/Phone.jsx:22-30`; `backend/routes/live.py:24-39` | In Phone.jsx, on `onClose` set a 2 s timeout that re-subscribes (keep `alive`). Optional backend part: remember the last payload per customer and send it on connect. **Stage workaround:** check the phone shows "متصل" right before pressing Approve, and reload it if not. |
| S2 | SHOULD FIX | Radar, Welcome (phone 390 px) | Horizontal overflow: the Radar is **103 px** too wide (AR and EN) and Welcome 56–75 px. The page pans sideways on a phone. Desktop is fine. | `pages/Radar.jsx:38-41`: suggestion `Chip` is `whitespace-nowrap` inside `ps-16`; `pages/Landing.jsx:15-26`: nav holds logo + AR + theme + "Open Munsit" | Radar: give the suggestion chips `whitespace-normal text-start` and use `ps-0 sm:ps-16`. Landing: `hidden sm:flex` on the theme toggle (or shorten the button) below `sm`. |
| S3 | SHOULD FIX | Ask Munsit | A **new** question in cache-only mode answers in about 1 s without crashing (good), but always with the same canned **English** text, "The biggest problem is App problems: 2297 posts, 2.7% say they will switch.", plus a chart. Asked in Arabic about billing in Riyadh, it still answers that. It looks wrong if a judge types their own question. | `agents/talk.py:97-99` (fallback) | AI track: on a cache miss, answer in the question's language and say honestly that only the prepared questions work offline. Return no chart. On stage, use only the two suggestion chips. |
| S4 | SHOULD FIX (decide) | Radar | The cached morning briefing lists customer service, SIM/eSIM and billing. **It never mentions p_validity_28**, the problem the story is about. The numbers are last-day counts (e.g. "231 posts"), not the `post_count` shown next to them (790), which can confuse. | `agents/talk.py:107-126`, `cache/agents_briefing/` | AI track: either accept it ("the briefing is independent of the spike"), or force the spiking problem into item 1. That needs a re-warm (about $0.01). |
| S5 | SHOULD FIX (decide) | Agents room | In Arabic, the meeting text is English: routing reason, proposals and finance critiques. The card that follows is Arabic. | messages from `agents/graph.py`, shown as-is in `pages/Agents.jsx:150,162,177` | AI track: a cached Arabic translation of the trace messages, the same way chat E did the card. Otherwise present the Agents room in English. |
| C1 | COSMETIC | Ask | Chart labels are English in the Arabic UI ("SIM / eSIM", "Customer service", …). | backend `agents/stats.charts()` labels; `components/charts.jsx` `SpecChart` prints `String(v)` | Return `label_ar` / `label_en`, or map `problem_id` → name in the frontend. |
| C2 | COSMETIC | Ask, Persona, Decisions | Cited posts first show as a raw id (`x_2129…`) while `posts.js` `loadAll()` makes 18 requests. One Ask citation (`gp_d437462a…`) never resolves: it isn't in any problem's examples or newest 100. | `lib/posts.js` | Backend: return the cited posts' text with `/ask` and `/personas/ask`, or add `GET /posts?ids=`. |
| C3 | COSMETIC | Impact (before approval) | The simulated "after" projection and its shaded zone are already drawn before anything is approved. They are labelled as a projection, and the header shows 0 / "لم يُعتمد بعد". | `pages/Impact.jsx:66` | Pass `after={approved ? data.after : []}`. |
| C4 | COSMETIC | Phone (EN UI) | Phone.jsx sets `<html dir="rtl">`, but the parent LangProvider's effect runs later and sets it back to `ltr`. The phone container has `dir="rtl"`, so it still renders RTL correctly. | `pages/Phone.jsx:23-24` | Remove the two dead lines, or leave them. |
| C5 | COSMETIC | sidebar | `X-Data-Source` isn't exposed through CORS, so the browser can't read it and `status.source` is always `null`. Nothing displays it today. | `backend/main.py:51` | `expose_headers=["X-Data-Source"]` if a "postgres/files" badge is wanted. |
| C6 | COSMETIC | Agents room | Hardcoded English `routed:` / `used:` labels. Agent and tool ids in the live trace panel are English by design. | `pages/Agents.jsx:151,178` | i18n keys, or keep them as "code". |
| C7 | COSMETIC | Radar (phone) | Two problems are `spike` (p_validity_28 and p_customer_service, +110%). On a 390 px phone their labels overlap inside the radar. Desktop is fine. | `pages/Radar.jsx:83-88` | Hide the bubble labels below `sm` (the spike banners under the radar already list both). |
| C8 | COSMETIC | all | No fetch timeout. If the backend accepts a request and never answers, the spinner never ends. Every demo call answered in ≤ 1.1 s, so the risk is low. | `api.js:35-56` | `AbortSignal.timeout(20000)` in `request`. |
| C9 | COSMETIC | dev only | `StrictMode` runs effects twice in dev, so each Ask question sends **2** `/ask` requests. With `LLM_CACHE_ONLY=false` in dev, a new question would cost 2 LLM calls. The production build is not affected. | `main.jsx` | Nothing for the demo. |
| C10 | COSMETIC | backend log (Windows) | `ConnectionResetError [WinError 10054]` tracebacks from asyncio's Proactor when a browser closes a WebSocket abruptly. Harmless, and they won't appear on Railway (Linux). On Windows they would make the smoke test's "no tracebacks" check fail if a tab closes during a run. | Python asyncio | Ignore. |
| C11 | COSMETIC | build | One 856 kB JS chunk (Vite warning). | | Fine for the demo. |
| C12 | note | config | The repo-root `.env` has `VITE_API_URL`, but Vite only reads env files in `frontend/`, so locally the default `http://localhost:8000` is used. That is correct for local work. On Vercel, set it in the dashboard (deploy.md §4). | | none |
| C13 | note | Decisions | `/decisions` is fetched once and doesn't poll, so a card approved from Slack updates only after a reload. | `pages/Decisions.jsx:206` | Poll it like `stats`, or ignore it for the demo. |

The old fixture numbers (2140, 2,140, 2620, 2,620, 31%) appear **nowhere** in `frontend/` or `backend/` outside SVG paths.
`frontend/src/fixtures/problems.json` is **identical** to `nlp/output/problems.json`.

## 3. Blockers fixed

**B1: SPA deep links on Vercel.** One new file of 3 lines, in `frontend/` only, with no package changes:
```diff
+++ frontend/vercel.json (new)
+{
+  "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
+}
```
Vercel serves real files (`/assets/*.js`) before it applies rewrites, so only unknown paths reach `index.html`. `npm run build`
still passes. **Not tested on Vercel** (I have no account). After deploying, open `https://<vercel>/phone/c_0001`
directly; it must show the phone, not a 404. Vercel's **Root Directory** must be `frontend`.

No other code changed. `infra/e2e_demo.py` (new, see §4) is a test tool, not a fix.

## 4. Results

### Static checks
| check | result |
| --- | --- |
| `pytest tests -q` | **16 passed** (5.1 s) |
| `npm run build` | **OK**, 12.3 s. Only warning: one 856 kB chunk. No lint is configured (no eslint in package.json). |
| i18n `ar.json` vs `en.json` | 345 / 345 keys, 0 missing, 0 empty, placeholders identical. Every static `t("…")` key exists. Every dynamic key (`source.*`, `rootcause.*`, `segment*.*`, `agent.*`, `decision.status.*`, `agents.status.*`, …) covers every value the data and API produce. Only Latin-only Arabic values: `Google Play`, `App Store` (brand names, correct). |
| hardcoded English | only `routed:` / `used:` in Agents.jsx (C6). Plus English content that comes from the backend (S3, S5, C1). |
| hardcoded localhost | only the `VITE_API_URL` default in `api.js:5` |
| old fixture numbers | none |

### API wiring (live backend, every call in `api.js`, both WebSockets)
Every route exists. Every field the frontend reads is present in the real responses:
- `/problems`: `level`, `trend_pct`, `switch_intent_pct`, `post_count`, `name_*`.
- `/problems/{id}`: `sub_causes[]` with `cluster_id`, `level`, `switch_intent_pct`; `example_posts[]`; `segments`; `silent_customers` = 1374; 8 `daily_counts`.
- `/problems/{id}/posts`: `root_causes`, `switch_intent`, `source`, `operator`, `date`.
- `/stats`: `posts_total`, `posts_total_by_source`, `switch_pct` = 3.8, `decisions_waiting`.
- `/briefing`: 3 items with `title_ar` / `title_en` / `problem_id`.
- `/impact`: `before`, `after`, `approved_on`, `after_simulated`, `notified`.
- Card: `title_ar`, `reason_ar`, `finance_note_ar`, `actions[].action` / `action_en`, `est_kept`, `affected_customers`, `margin_impact_pct`, `evidence_post_ids`, `notified`.
- `/ask`: `answer`, `chart` {type, x, y, data}, `post_ids`. `/personas/ask`: `answer`, `post_ids`.
- Trace: `routed` matches `Routing to …:`; proposals end with `(x SAR/user)`.
- Phone: `title_ar`, `body_ar`, `offer.price_sar`, `offer.plan_id`.

Unknown ids return 404. CORS allows `http://localhost:5173`. **Mismatches: none**, except that `X-Data-Source` can't be read cross-origin (C5).
`pick(obj, "short")` on the Radar falls back to `name` (there is no `short_*` field). That is intended.

### Smoke (`infra/smoke_demo.py --base-url http://localhost:8000 --server-log …`)
**12/12 PASS, 0 cache misses, 0 tracebacks.**
- trace: 27 events in 11 s;
- affected 1374, margin -3.8;
- `تم إشعار 1,182 من 1,374 عميل متأثر (الموافقون على التواصل)`;
- phone after 1.9 s;
- `/impact` notified 1182, `approved_on` 2026-12-07.

### End to end (`infra/e2e_demo.py`)
**Screens, starting state** (40 = 10 screens × AR/EN × desktop 1440×900 / phone 390×844). Every cell: 0 console errors,
0 failed requests, 0 HTTP errors, no "undefined"/"NaN"/"null", no raw i18n keys, correct direction (RTL in Arabic, LTR in
English; the phone view is RTL in both). **36/40 PASS**; the 4 failures are the overflow in S2.

| screen | AR desktop | AR phone | EN desktop | EN phone |
| --- | --- | --- | --- | --- |
| `/` radar | PASS | **FAIL** overflow 103 px | PASS | **FAIL** overflow 103 px |
| `/problems/p_validity_28` | PASS | PASS | PASS | PASS |
| `/problems/p_validity_28/posts` | PASS | PASS | PASS | PASS |
| `/agents/p_validity_28` | PASS | PASS | PASS | PASS |
| `/persona/p_validity_28/student` | PASS | PASS | PASS | PASS |
| `/decisions` | PASS | PASS | PASS | PASS |
| `/phone/c_0001` | PASS | PASS | PASS (C4) | PASS (C4) |
| `/impact/p_validity_28` | PASS | PASS | PASS | PASS |
| `/ask` | PASS | PASS | PASS | PASS |
| `/welcome` | PASS | **FAIL** overflow 56 px | PASS | **FAIL** overflow 75 px |
| `/decisions` after approval | PASS | PASS | PASS | PASS |
| `/impact` after approval | PASS | PASS | PASS | PASS |

**Demo story** (Arabic, desktop, phone in a second page): **12/12 PASS**.

| # | step | result |
| --- | --- | --- |
| 1 | Radar shows "ارتفاع حاد: صلاحية الباقة ٢٨ يوم" | PASS |
| 2 | "افتح شجرة المشكلة" → problem tree, 154 posts, 1,374 affected | PASS |
| 3–4 | "أرسلها لوكلاء الإدارات" → meeting runs → "جهّز بطاقة القرار" enabled | PASS, **10.9 s** |
| 5 | decision card: 1,374 affected, -3.8% margin, ~19 kept, Arabic title, reason, finance note and actions | PASS |
| 6–8 | student persona, the 3 cached questions | PASS, all cached (not the fallback): 1.1 s / 0.2 s / 0.2 s |
| 9 | `/phone/c_0001` in a second page shows "متصل" | PASS |
| 10 | Approve → phone shows "طلبتوا وسوّينا", 75 ريال, "جدّد عليها بضغطة" | PASS, **2.0 s** |
| 11 | overlay "تم إشعار 1,182 من أصل 1,374 …" | PASS |
| 12 | "شاهد الأثر" → `/impact`: **1,182** customers, "Approved on 7 December 2026", projection −45% (simulated chip) | PASS |

Numbers seen during the story: 154 ✓, 1,374 ✓, 1,182 ✓, -3.8% ✓.

### Ask Munsit and the briefing (step 4)
- **Cached:** the 2 Radar suggestion chips, "What is the biggest problem and which operator has it most?" and
  "وش نسبة اللي يبون يحولون بسبب الشبكة؟" (2 files in `cache/agents_ask_munsit/`). Each answers in ~1 s, in its own language, with a bar chart and 2 citations.
- **Briefing:** 1 cached file. It shows 3 items on the Radar in AR and EN.
- **New question** "كم شكوى عن الفواتير في الرياض الأسبوع هذا؟": no crash and no hang, answered in 0.8 s, but with a canned English answer (S3).
- **Persona:** student × the 3 demo questions are cached. Other segments, or new questions, give the in-character fallback quote (`أنا كابتن توصيل، وزي ما قال واحد مثلي: «…»`).

**8/8 PASS** in the UI.

### Failure behaviour (step 5)
- **Backend stopped while the app was open:** the Radar shows the offline chip ("الخادم غير متصل: نعرض آخر مشكلات محفوظة") almost immediately and keeps the problems and spike banners. The phone switches to "غير متصل". Pressing "ابدأ الاجتماع" shows "حدث خطأ. تأكد أن الخادم يعمل."
- **Every screen loaded fresh with the backend down (AR and EN): 20/20 PASS.** No blank page and no endless spinner.
  - Radar and the problem tree render from the bundled fixture, with the offline chip.
  - Posts, Decisions, Impact and Ask show the error message plus the offline chip.
  - Agents and Persona render their empty state.
  - Phone shows "غير متصل". Welcome is static.

  The backend was then restarted, `infra.reset` → `RESET OK`, and restarted again.

### Timings
| what | time |
| --- | --- |
| agents run, from click to card ready (UI) | **10.9 s** (smoke: 11 s, 27 events) |
| Approve → phone notification | **2.0 s** UI / 1.9 s smoke |
| persona answers (cached) | 0.2–1.1 s |
| Ask answers | 0.8–1.1 s |
| MCP warm-up at startup | 4.8 s (in the background) |

## 5. Screenshot index (`docs/reviews/screens/`)
- `<screen>-<lang>-<size>.png`: 40 files, starting state. Screens: radar, problem, posts, agents, persona, decisions, phone, impact, ask, welcome. Languages: ar, en. Sizes: desktop, phone. Full-page captures, so the sticky sidebar stops at 900 px in tall desktop shots (a capture artifact, not a bug).
- `decisions-after-*`, `impact-after-*`: 8 files, after the story's approval.
- `story-1.png` … `story-12.png`: the demo story, numbered as in the table in §4. 9 and 10 are the phone page.
- `briefing-ar.png`, `briefing-en.png`. `ask-1-*` and `ask-2-*` are the two cached chips; `ask-3-*` is the new question.
- `offline-<screen>-<lang>.png`: 20 fresh loads with the backend down.
- `offline-live-radar-ar.png`, `offline-live-phone.png`, `offline-live-agents-start.png`: the backend stopped while the pages were open.
- `e2e_results_*.json`: machine-readable results of each run.
  - `e2e_results_story_after_ask.json` has an **outdated ask section**. My first Ask wait was racy; the corrected results are in `e2e_results_ask.json`.
  - The screen results are in `e2e_results_screens.json` (36/40).

**Re-running against the deployed site:**
```powershell
python -m infra.e2e_demo --frontend-url https://<vercel> --api-url https://<railway> --steps screens,story,after,ask
# the story approves for real: POST /admin/reset afterwards (deploy.md §5)
python -m infra.e2e_demo --frontend-url https://<vercel> --api-url https://<railway> --steps offline   # only with the backend stopped
```
New packages in `.venv` (nothing upgraded or downgraded): `playwright 1.65.3`, `greenlet 3.5.6`, `pyee`, plus Chromium headless shell 159.
`requirements.txt` is unchanged; the e2e script is a laptop tool.

## 6. For Hassan
1. **Vercel:** set the project's Root Directory to `frontend`, and review and keep `frontend/vercel.json` (B1). After deploying, open
   `/phone/c_0001` directly on a phone.
2. **S1 phone reconnect** in `Phone.jsx` / `api.js`: about 10 lines, the most valuable change before stage.
3. **S2 phone overflow** on the Radar suggestion chips and the Welcome nav.
4. C3 (hide the "after" line before approval), C4 (dead `dir` lines in Phone.jsx), C6 (`routed:` / `used:` labels).
5. For the AI track rather than Hassan:
   - S3, the canned English answer on Ask cache misses;
   - S4, the briefing doesn't feature the demo problem;
   - S5, the agent messages are English;
   - C1, the chart labels;
   - C2, return cited post texts from `/ask` and `/personas/ask`.
