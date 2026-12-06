# AI track — tonight's report (agents + personas on real data)

Author: Hassan · Brief: `docs/tasks/ai-tonight.md` · Branch: `ai` · Date: 2026-12-06

**Status:** tasks 1–4 done, task 5 (stretch) done. Checkpoints 1, 2 and 4 pass on real data with
real Claude. Checkpoint 3 (through the backend) needs to be run on Ahmed's machine (steps below).
Everything replays from the committed cache: **0 "LLM call failed" lines**, no API key needed for the demo.

---

## 1. Ahmed: what to run (checkpoint 3)

```powershell
git pull origin ai
pip install -r requirements.txt
python -m data.simulate.make_sim               # if data/customers.csv etc. are missing
docker compose up -d
python -m backend.db.load
python -m nlp.save_labels_db                   # needs nlp\output\labeled_posts.csv (Hassan sends it)
$env:LLM_CACHE_ONLY="true"                     # replay the cached demo, never call the API
$env:PERSONA_RETRIEVAL="tfidf"                 # same persona answers as cached (see section 6)
uvicorn backend.main:app
```

Then in http://localhost:8000/docs:
1. `POST /problems/p_validity_28/run` -> `{"run_id": "r_1"}`
2. Watch the trace on the frontend **Agents** page (or the `WS /runs/r_1/trace`)
3. `GET /decisions` -> card `d_r_1`, status `waiting`
4. `POST /decisions/d_r_1/approve` with `{"decision": "approve"}` -> status `approved`
5. Phone view for `c_0001` receives "طلبتوا وسوّينا"

Expected: the same 32-event trace as section 3, card numbers as in section 3, 1,182 rows in the
`notifications` table. Tested by Hassan on a real Postgres loaded in shuffled order, with MCP on:
identical trace, 0 cache misses, 1,182 notifications written.

Quick checks without the backend (no Docker needed):
```powershell
python -m agents.check_data        # checkpoint 1
python -m agents.try_graph         # checkpoint 2 (run -> card -> approve -> notify)
python -m agents.try_persona       # checkpoint 4
```

---

## 2. Checkpoint 1 — tools on real data ✅

`python -m agents.check_data`

| Check | Result |
| --- | --- |
| `find_affected_customers("p_validity_28")` | **1,374**, `c_0001` included |
| by segment | student 733 · driver 392 · visitor 168 · family 43 · other 38 |
| `get_problem("p_validity_28")` | built from real posts: 154 posts, 3.9% switch intent |
| `get_evidence` | real quotes, mixed sources, e.g. `x_2129451613186039881`: «اشتراك 28 يوم، وقبل نهايته بساعتين يفصلون النت!» |
| `get_outages()` | 8 outages |
| `notify_customers` | notifies the 1,182 affected customers with consent |

All tool signatures are unchanged, so the MCP servers did not change.

---

## 3. Checkpoint 2 — real Claude run ✅

`python -m agents.try_graph` (real Claude Sonnet 5.5, cached)

**Trace (32 events):**
```
coordinator  start            Received problem p_validity_28
coordinator  routed           Routing to product, digital, marketing, care
product      proposal         Move 28-day prepaid customers to the 30-day 15GB full-month plan (75 SAR)
digital      proposal         In-app expiry countdown + push reminders + one-tap renewal (0.25 SAR/user)
marketing    proposal         Announce the fix by SMS to the 733 affected students first (0.05 SAR/user)
care         proposal         Credit 1GB compensation data (2.52 SAR/user)
finance      critique         Care: 9.7% of the 26.07 SAR margin, nearly double the 5% package cap
care         revise -> proposal  500MB credit (1.26 SAR/user)
finance      critique         Care: package 1.56 SAR, still over the 1.30 SAR cap
care         revise -> proposal  200MB goodwill credit, valid 24h (0.5 SAR/user)
finance      critique         Margin -3.1% (1,099 SAR/month for 1,374 customers) ...
coordinator  decision_card    Decision card ready
coordinator  waiting_approval Waiting for manager approval
--- after approve ---
coordinator  approved / notify_customers / notified   Notified 1182 customers
```

**Decision card:**

| Field | Value |
| --- | --- |
| Title | Fix 28-day plan expiry |
| product | Move 28-day prepaid customers to the 30-day 15GB plan (75 SAR) — 0.0 SAR/user |
| digital | In-app expiry countdown, reminders 3 days / 1 day / 3 hours, one-tap renewal — 0.25 |
| marketing | Announce by SMS, the 733 affected students (53%) first — 0.05 |
| care | 200MB goodwill credit, valid 24h, automatic — 0.5 |
| affected_customers | **1,374** |
| est_kept | 19 (of the 54 who mention switching; assumes 35% stay) |
| margin_impact_pct | **-3.1%** |
| reason | Across 154 posts, 3.9% threaten to switch operator and 53% of affected customers are students … |
| evidence_post_ids | x_2129451613186039881, x_2129454056284225793, as_14866093234, yt_UgxbK7_e9aHkxfSDiiN4AaABAg, gp_3f7add2e-d77a-46d5-a89e-540a352d887c |

**Marketing message (message_ar):** «طلبتوا وسوّينا! صارت باقتكم شهر كامل بدل ٢٨ يوم، وتكمل معكم نت لين آخر يوم.»

---

## 4. Checkpoint 4 — student persona ✅

`python -m agents.try_persona`

**Profile (from the simulated operator data, never from post labels):** 733 affected students
(53% of affected), 87% on Prepaid 10GB (28 days, 65 SAR), data runs out on day 21.7 on average,
78% of cycles run out by day 23, top areas Riyadh 36% · Jeddah 19% · Dammam 13%.

**Q1: لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟**
> أكيد يا أخي، لو الباقة شهر كامل بنفس السعر أبقى معكم وأحسبها لصالحي. الحين أدفع 13 مرة بالسنة بدل 12، وأنا طالب والباقة تنتهي علي قبل ما تخلص الـ28 يوم. بس لازم تكون فعلاً شهر كامل مو 29 يوم وتزيدون السعر.

post_ids: `gp_a46dd661-76be-46bf-acda-ed302a8c1ed3`, `yt_UgygC0CVjjLkQHpnZUV4AaABAg`, `gp_fc8d32c6-906a-4ed9-b12b-9c9ede5bc16a`

**Q2: متى يخلص نتك عادة؟**
> والله عادةً يخلص نتي حول اليوم 21 أو 22 من الـ28 يوم، يعني قبل نهاية الباقة بأسبوع تقريباً. وأغلب دوراتي، يعني تقريباً ٧٨٪، تخلص قبل اليوم 23. أنا على باقة مسبقة الدفع 10 جيجا بـ65 ريال، وأضطر أنتظر باقي الشهر بدون نت.

post_ids: `yt_UgybgbT85G7d8QmWVyN4AaABAg`, `gp_dce23b19-c40e-428f-a75e-99ec15794751`

**Q3: وش أكثر شي يزعجك؟**
> والله أكثر شي يزعجني إن الباقة ٢٨ يوم ويحسبونها شهر، وأنا نتي يخلص تقريباً يوم ٢١ أو ٢٢ وأقعد آخر الشهر بدون نت. وأنا طالب على باقة ١٠ جيجا بـ٦٥ ريال، وسعر التجديد غالي علينا. ياليت يسوون باقات أطول وبيانات بس بدون مكالمات وبسعر مناسب.

post_ids: `x_2128199559310614888`, `x_2128438386083991775`, `yt_UgyfBKnblCF6LgCa-wV4AaABAg`, `as_9674183439`

Out-of-scope question ("الفايبر في البيت") -> answers «والله ما عندي فكرة عن الفايبر…» instead of inventing.

---

## 5. Task 5 (stretch) — ask_munsit and briefing ✅

- `ask_munsit(question)`: Claude writes the answer and picks a chart id; **the chart data is computed
  from the labeled posts, never written by the LLM**. Two demo questions are cached.
- `briefing()`: 3 items from the last day of data: customer service, SIM/eSIM, billing (with problem ids).
  Validity is not in the top 3 because the briefing follows the real volumes.

---

## 6. What we changed (all inside `agents/`)

| File | Change |
| --- | --- |
| `agents/data.py` (new) | one data layer: Postgres if reachable, else CSVs; logs the source once; `posts_for_problem`, `affected_customers` (contract definition) |
| `agents/tools/__init__.py` | all tools on real data, signatures unchanged |
| `agents/graph.py` | prompts: clear job per department (no overlap), real unit costs, package margin rule, prompts skip missing fields |
| `agents/llm.py` | max_tokens 1024 -> 2048 (product answer was cut off); JSON parser tolerates fences / text after the JSON |
| `agents/talk.py` | real `ask_persona`, `ask_munsit`, `briefing` |
| `agents/persona.py` (new) | persona profile (simulated data) + retrieval (embeddings if present, else TF-IDF in pure Python) |
| `agents/stats.py` (new) | numbers and charts for ask_munsit / briefing |
| `agents/check_data.py`, `agents/try_persona.py` (new) | checkpoint scripts |
| `cache/agents_*` (17 files) | pre-warmed demo answers (graph, 3 persona questions, 2 ask_munsit questions, briefing) |

## 7. Decisions / assumptions Ahmed should confirm

1. **Affected = 1,374, notified = 1,182.** `find_affected_customers` returns all affected (contract
   definition). Consent is applied when notifying: only the 1,182 with `consent_contact = true`.
2. **The fixture problem is never used.** Its numbers are invented (2,140 posts, 31% switch). Until
   `problems.json` exists, a problem is built from its real posts (by root cause). The fixture row in
   the `problems` table is ignored.
3. **New finance rule:** the whole package may cost at most **5% of the monthly margin** per user
   (`MAX_MARGIN_IMPACT_PCT` in `agents/graph.py`), on top of 3 SAR per action. This rule is what makes
   finance push back on care. Change the constant if you want a different limit.
4. **Unit costs given to the agents** (assumptions): 1GB = 2.52 SAR (cheapest cost per GB in the plan
   catalog), SMS/push 0.05 SAR, agent call 3 SAR, app change 0.1–0.3 SAR/user/month.
5. **Segment split on the problem** comes from the simulated affected customers (students 53%), because
   post labels rarely state a segment (29 of 7,370 posts).
6. **Data is sorted by id** in both Postgres and CSV paths, so prompts (and cache keys) are identical on
   every machine.
7. **No trend claims:** X was collected only for the last week, so week-over-week counts look like growth
   for every problem. The prompts tell Claude not to claim trends from them.

## 8. Known issues / to test

- **Ahmed's `problems.json`:** when `build_problems()` writes it, `get_problem` uses it, the prompts
  change and the cached answers no longer match. After it lands, run once with the API key:
  `python -m agents.try_graph` and `python -m agents.try_persona` (re-warms the cache), then commit `cache/agents_*`.
- **Embeddings:** persona retrieval uses `nlp/output/embeddings.npy` when it exists. That path is not
  tested yet. With `PERSONA_RETRIEVAL=tfidf` the cached answers replay exactly.
- **Windows + `uvicorn --reload`:** if MCP cannot start subprocesses, the run prints "MCP failed" and
  continues with the plain Python tools (not an LLM failure). `USE_MCP=false` avoids it.
- Finance pushes back **twice** on care (brief asked for once); within the 2-round limit.
- `est_kept` is small (19) because real switch intent is 3.9%: honest, but small on a slide.
- Not tested on native Windows Python (tested on Linux and through the backend flow with Postgres).

## 9. Still open from the labeling report

- Demo story: validity has 154 posts (3.5% of relevant) vs app 2,297. Keep validity with real numbers?
- `devices` label (phones / installments, ~128 posts) or leave in `other`?
