# Fix G: fixes from test F (S1–S5)

Branch `main`, nothing committed, pushed or stashed. Final state: backend and frontend stopped, `infra.reset` → `RESET OK`.

**Contract flag (not edited):** FIX 1 adds one endpoint, `GET /customer/{customer_id}/notifications/latest`. It is additive.
Please add it to `docs/contract.md` §3 if you agree:

| method | path | returns |
| --- | --- | --- |
| GET | /customer/{customer_id}/notifications/latest | newest stored notification `{title_ar, body_ar, offer, id, sent_at}` (+ `problem_id` if present), or `null` |

## 1. Fixes

### FIX 1: phone WebSocket reconnect: **done**
| file | change |
| --- | --- |
| `frontend/src/api.js` | `subscribe()` gets an **opt-in** `reconnect: true`. After an unexpected close it reopens after 1 s, 2 s, 4 s, 8 s, then every 10 s, and resets to 1 s once it reconnects. `onReconnecting()` fires on each drop; `onOpen(again)` says whether this is a reconnect. Without the option, behaviour is unchanged. New `api.latestNotification(id)`. |
| `frontend/src/pages/Phone.jsx` | Connection state `offline` → `connected` / `reconnecting`, shown as "متصل" / "جارٍ إعادة الاتصال…" / "غير متصل". On the first connect it remembers the id of the newest stored notification. After each reconnect it fetches the latest one, and if it is newer, shows it with its `sent_at` time. That makes a push sent while offline appear. After each live push it updates that id, so nothing is shown twice. |
| `frontend/src/i18n/ar.json`, `en.json` | + `phone.reconnecting` (keys stay identical in both files). |
| `backend/repo.py` | + `latest_notification(customer_id)`: read-only `SELECT … FROM notifications ORDER BY sent_at DESC, id DESC LIMIT 1`, with the `nlp/output/notifications.jsonl` fallback when Postgres is down. |
| `backend/routes/live.py` | + `GET /customer/{customer_id}/notifications/latest`. Returns `null` (200, not 404) when there is none, so the browser logs no error. |

**Trace socket: deliberately not switched on.** `WS /runs/{id}/trace` replays every event from the start on each
connect, and runs live only in memory. A reconnect would duplicate the whole meeting in the Agents room, and after a
backend restart the run no longer exists (close 4404). `lib/runs.js` keeps its current behaviour. Making it safe needs a
`?from=<n>` offset on the backend: stretch.

### FIX 2: phone-width overflow: **done**
All new classes apply only below 640 px (`max-sm:` / `sm:`), so desktop is unchanged.
- `pages/Radar.jsx`: the suggestion row `ps-16` → `sm:ps-16`. The chips get `max-sm:whitespace-normal max-sm:text-start`, so they wrap on a phone instead of running off-screen.
- `pages/Landing.jsx`: the nav row gets `max-sm:px-4 max-sm:gap-3`. Below `sm`, the theme toggle is wrapped in `<span className="hidden sm:contents">`; `contents` adds no box on desktop.

Desktop check against test F's screenshots (1440×900):
- Welcome is pixel-identical in Arabic. In English, 52 px differ inside one 8×8 box: the animated live dot.
- On the Radar, everything above y=465, including the whole Ask section, is identical. Below that, only the new briefing text (FIX 4) and the pulsing spike rings differ.
- Computed styles at 1440 px: padding-inline-start 64 px, chips `nowrap`, theme toggle visible.

### FIX 3: Ask Munsit fallback: **done**
`agents/talk.py`: the canned English "The biggest problem is App problems…" was the `fallback` passed to
`llm_json` in `ask_munsit`. It is used on any cache miss in cache-only mode, and on any LLM failure. It is replaced by
`_not_prepared(question)`. If the question contains Arabic letters, the answer is in Arabic; otherwise it is in
English. The answer says honestly that this isn't one of the prepared demo questions, quotes the two cached questions
(`DEMO_QUESTIONS`, the same as the Radar chips), and returns `chart: null` and no `post_ids`. The fallback is not part
of the cache key, so the two cached answers still hit (checked: 0.9–1.0 s, with a chart).

### FIX 4: morning briefing: **done**
**Why the spike was missing:** it wasn't an old cache. `briefing()` only looked at the **last day** of data
(2026-12-06) and ranked problems by that day's post count. That day, `p_validity_28` had 8 posts against 231 for
customer service. The prompt never saw `level`, the spike, or the affected customers. That is also why the old titles
showed last-day counts ("231 posts") next to a `post_count` of 790.

**Fix** (`agents/talk.py`, same signature and return shape):
1. The prompt is now built from the current problems (`agents.data.load_problems()`). For each problem it gives level, post count, switch %, the spike's peak date for spike or rising problems, and affected customers.
2. Problems are ranked: spike first, then most affected customers, then posts. Item 1 must be the first problem, with its post count, peak date and affected customers.
3. Code guards check every number in a title against that problem's facts. The headline must also contain its `post_count`, and item 1 must be the headline. If a title fails, the rule-based title with the real numbers replaces it.

Result (served from `cache/agents_briefing/3782af574872a7224cc33035.json`, confirmed with `LLM_CACHE_ONLY=true`, no miss):
1. `p_validity_28`: "28-day validity complaints: 154 posts, peaking on December 3, with 1,374 customers affected" / "شكاوى صلاحية الباقة 28 يوم: 154 منشورًا وبلغت ذروتها في 3 ديسمبر، و1,374 عميلًا متأثرًا"
2. `p_customer_service`: 790 posts, peaking on December 1, 7.7% switch intent
3. `p_sim_esim`: 244 posts, 8.2% switch intent, the highest rate

Note: this took **2** LLM calls, not 1. The first output put "12 posts" (the peak-day count) in the headline instead of 154. I
removed the per-day count from the prompt, added the post-count guard, and regenerated. The first call's file
(`18fa7e1a…json`) is orphaned: no code reads it. Don't commit it; you can delete it.

### FIX 5: Arabic agents' messages: **skipped**
Per your updated instruction, the trace messages stay in English on purpose.

### Tests added
`tests/test_fix_g.py` (3 tests, no LLM, no DB writes):
- the latest-notification endpoint in files mode (newest wins, unknown customer → `null`);
- the Ask cache-miss answer in Arabic and English (no chart, both demo questions quoted);
- the briefing headline (`p_validity_28` with 154, 1,374, Dec 3).

## 2. Test results
| check | result |
| --- | --- |
| `pytest tests -q` | **19 passed** (16 old + 3 new) |
| `npm run build` | **OK** (only the known 856 kB chunk warning) |
| smoke (`infra/smoke_demo.py`, cache-only, after a reset) | **12/12 PASS**, 0 cache misses, 0 tracebacks, 27 trace events in 11 s, phone after 1.9 s, `/impact` notified 1182 |
| e2e (`infra/e2e_demo.py --steps screens,story,after,ask`, after a reset) | **all PASS**: screens **40/40** (was 36/40; Radar and Welcome at 390 px now have 0 px overflow), story **12/12** (agents 11.0 s, notification 2.0 s, 154 / 1,374 / 1,182 / -3.8% seen), after 8/8, ask 8/8 (the new question gets the honest fallback in 0.9–1.1 s, no chart) |
| overflow at 360 / 390 / 430 px (own Playwright check) | Radar and Welcome, AR and EN: **0 px** at all 12 sizes. At first, Welcome EN at 360 px was still 8 px too wide; fixed with `max-sm:px-4 max-sm:gap-3`. |
| **reconnect: kill and restart** (your test) | `/phone/c_0001` open → backend killed → "جارٍ إعادة الاتصال…" → backend restarted → "متصل" within 1.7–6.6 s → run + approve → notification after **0.1 s**, shown once. **PASS** (twice) |
| **reconnect: push sent while offline** | Phone behind a TCP proxy that was stopped (a real connection drop) → approval while it was offline → nothing shown (correct) → proxy restarted → the notification appears **3.0 s** later, exactly once, "متصل". **PASS** |

The e2e backend log has one `WinError 10054` Proactor traceback: test F's C10, raised when the browser closes a socket
on Windows. It doesn't happen on Linux. The only cache misses were the deliberate new Ask question.
Console errors during the kill test were only the browser's own `ERR_CONNECTION_REFUSED` while the backend was down.

Screenshots: `docs/reviews/screens-G/`. They include the e2e set, `overflow-*-{360,390,430}.png`,
`reconnect-*.png`, `kill-*.png`, and `e2e_results_screens_story_after_ask.json`. Test F's `docs/reviews/screens/` was not
touched. The extra test scripts are not in the repo.

## 3. Money and cache
- **LLM spend: 2 briefing calls on `claude-sonnet-5-5`, about $0.02** (≈1k input and ≈300 output tokens each). Everything else ran with `LLM_CACHE_ONLY=true`.
- Existing cache files: none deleted or edited.
- **Commit:** `cache/agents_briefing/3782af574872a7224cc33035.json` (the new briefing; without it the Radar shows the rule-based briefing, which is also correct).
- **Don't commit:** `cache/agents_briefing/18fa7e1a7f8727b36779f407.json` (orphaned first try). The old `8f8594b4…json` is now unused but kept.

## 4. WhatsApp message for Hassan

> هلا حسن 👋 عدّلت كم شي صغير في frontend/ بعد تست F، كلها تعديلات محدودة:
> ١) api.js: دالة subscribe صار فيها خيار reconnect (افتراضيًا مطفي) يعيد الاتصال تلقائيًا بعد ١ ثم ٢ ثم ٤ ثواني وأقصاها ١٠. وأضفت api.latestNotification.
> ٢) Phone.jsx: يعرض «متصل / جارٍ إعادة الاتصال…»، وبعد ما يرجع الاتصال يجيب آخر إشعار من الباك اند عشان ما يضيع إشعار انرسل وقت الانقطاع. جربناها بإطفاء الباك اند وتشغيله، وكانت تمام.
> ٣) Radar.jsx: اقتراحات الأسئلة تلتف على الجوال (sm:ps-16 و max-sm:whitespace-normal).
> ٤) Landing.jsx: زر الثيم مخفي تحت sm، والمسافات أصغر في الشريط العلوي على الجوال.
> ٥) مفتاح جديد phone.reconnecting في ar.json و en.json.
> الديسكتوب ما تغيّر (قارنته بكسل ببكسل مع صور تست F)، ولا فيه أي overflow على 360 و390 و430. وكل الـ e2e طلع PASS. ما فيه commit، راجعها وقل لي إذا تبي تغيّر شي 🙏
