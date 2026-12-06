# Chat A — dashboard endpoints on real data

Branch `feat/backend-db`. Nothing committed. DB only read (no INSERT/UPDATE/DELETE/DROP/TRUNCATE).

## 1. Files changed

| file | change |
| --- | --- |
| `backend/repo.py` (new) | Read-only data layer. One `psycopg_pool.ConnectionPool` from `DATABASE_URL` (`connect_timeout=2`, pool `timeout=2`). Functions: `list_problems`, `get_problem`, `get_posts(problem_id, limit)`, `get_posts_by_ids`, `get_stats`, `get_impact`, plus `source()`. Never selects `embedding`. Decimal → float, date/datetime → ISO. If the DB is unreachable, it falls back to `nlp/output/problems.json` + `nlp/output/labeled_posts.csv` (+ `nlp/output/notifications.jsonl`), never `data/fixtures/`. After a failure it skips the DB for 15 s and rebuilds the pool, so requests stay fast and it recovers when Docker comes back. Logs the data source once per change. |
| `backend/routes/problems.py` | Rewritten on top of `repo`. No more `common.fixtures`, `nlp.build_problems.load_problems` or `live.NOTIFIED`. Every response (404s too) carries `X-Data-Source: postgres\|files`. |
| `tests/test_problems_api.py` (new) | 16 pytest tests (TestClient), see §3. |
| `docs/reviews/chat-A.md` | this report |
| `requirements.txt` (follow-up 1) | added `psycopg-pool==3.3.3` (under Backend, after `psycopg[binary]`) and a `# Tests` section with `pytest==9.2.0`. No other line touched. |
| `backend/db/load.py` (follow-up 2) | removed `load_problem()` and its call in `main()`: load.py no longer writes the `problems` table, so the old fixture (post_count 2140, no `level`) can't overwrite the real `p_validity_28`. Dropped the now-unused `import json`. Docstring updated. `problems` stays in the read-only row-count printout. Not run. |

`backend/main.py` is unchanged: the router was already wired.

### Response shapes (additive only)
- `GET /problems`: contract summary fields + **`level`**. Order unchanged: `p_validity_28` first, then by `post_count` desc.
- `GET /problems/{id}`: full problem + `example_posts` `[{id, source, operator, text, rating, date, root_causes, switch_intent}]` in `example_post_ids` order. 404 if the id is unknown.
- `GET /problems/{id}/posts?limit=20`: posts where `posts.problem_id = id`, newest first (`date DESC, id`). Default 20 (was 50), capped at 100, `limit<1` → 422. 404 if the id is unknown. Every posts column except `embedding`.
- `GET /stats`: `posts` (relevant = 4,386), `open_problems`, `switch_pct`, `decisions_waiting` + **`posts_total`** (7,370), **`posts_by_source`** (relevant), **`posts_total_by_source`** (all collected).
- `GET /impact/{id}`: `before` (real `daily_counts`), `after` (simulated), `notified` + **`after_simulated: true`**, **`approved_on`** (ISO date or null), **`after_starts`**.

## 2. Decisions I made on my own
1. **No Hassan report exists.** Not in `docs/` on this branch, `origin/hasan` (only agent code), `origin/ai` or `main`. Following your instruction I added no speculative extra fields. Only `level` and `posts_by_source` were required by you anyway, and the frontend brief (`docs/tasks/frontend.md` §Final report) also expects them. The other two "expected" requests in that brief are **not done**: a one-line problem summary (no data source for it) and the post count behind each persona (easy to add later, see §5).
2. **`decisions_waiting`**: the `decisions` table is empty. `runs.py` keeps cards only in memory (`CARDS_BY_ID`, marked TODO(Platform)). Counting only the table would show 0 during the demo, so it's the **union of the table ids (status `waiting`) and the in-memory waiting cards**, with no double count.
3. **`notified`**: notification payloads have **no `problem_id`** (`agents/tools.notify_customers` writes `{title_ar, body_ar, offer}`). So rows with `payload.problem_id` are counted for that problem, and **legacy rows without it are counted for `p_validity_28`**, the only problem that notifies today. I count **distinct `customer_id`**, so a second approval run doesn't double the number (1,182 now). In files mode it reads `nlp/output/notifications.jsonl` the same way, or returns 0 when the file is missing.
4. **Approval date** = date of the latest notification for the problem (`approved_on`). `after` starts the day after it. If nothing was approved yet, it starts the day after the last `before` date and `approved_on` is null. The projection is 14 days: the mean of the last 7 `before` days, easing to ~45% of that mean over a week. No randomness, so the output is deterministic.
5. **`switch_pct`** = % of relevant posts with switch intent (3.8%). It used to be `problems[0].switch_intent_pct`, the demo problem's 3.9%, which is a per-problem figure and not an overall one.
6. **`posts_by_source`** counts relevant posts, so it sums to `posts`. I added `posts_total_by_source` for "listening to" chips that want everything collected.
7. **Files mode `problem_id`**: the CSV has no `problem_id` (contract says so). I mirror `nlp/build_problems._primary_problem` (same `PRIMARY_ORDER`) inside `repo.py` instead of importing nlp, which pulls pandas. Verified: the per-problem counts match `posts.problem_id` in Postgres exactly (2046/408/365/342/312/275/266/218/154).
8. **Fixture-row guard**: `backend/db/load.py` used to upsert `data/fixtures/p_validity_28.json` (post_count 2140, no `level`) under id `p_validity_28`. Follow-up 2 removed that. I kept the guard in `repo` anyway: any DB problem row without `level` is replaced by the real `problems.json` entry, which protects an old DB volume or a stale branch. A test covers this case.
9. Default `limit` for `/problems/{id}/posts` changed 50 → 20, per the task.
10. **Follow-up 2, correction to the brief**: `nlp.save_labels_db` does **not** write the `problems` table; it only writes post labels. The only writer is **`python -m nlp.build_problems`** (`_write_db`). It upserts the same list it writes to `nlp/output/problems.json` and resets/sets `posts.problem_id`. So "problems only from problems.json" holds, but the command is `build_problems`. The load.py docstring says so. Nothing loads an existing `problems.json` into the DB without rebuilding; see §5g.
11. `load.py` still upserts the sample posts from `data/fixtures/posts_sample.csv` (`gp_1001`, `x_2001`, …). That wasn't in scope. They aren't in the DB today (7,370 rows, none of the 12 sample ids). A rerun of load.py would insert them with `is_relevant` NULL. So `/stats` `posts_total` and `posts_total_by_source` now count **labeled rows only** (`is_relevant IS NOT NULL`), which matches the files mode (labeled_posts.csv). The 7,370 can't drift to 7,382. The other endpoints already only see labeled or problem-linked posts.

## 3. Tests and checks run
- After the follow-ups (requirements.txt, load.py, labeled-only `posts_total`): `python -m pytest tests -q` → **16 passed** (4.3 s), plus `python -c "import backend.db.load"` imports cleanly. load.py was not run.
- `python -m pytest tests -q` → **16 passed** (~5 s). Each endpoint test runs twice: once against Postgres, and once with `repo._query` monkeypatched to raise, where the header must be `files`. Checks: p_validity_28 post_count 154, silent_customers 1374, level spike, switch 3.9; 9 problems and the order; example posts in id order with exact keys; posts newest first, `problem_id` matches, no `embedding`, limit cap 100; stats 4,386 / 7,370 / sums by source; impact before == daily_counts, deterministic, `after_simulated`; 404s; no "2140"/"2620" in any serialized response. Two extra tests: a **real dead DSN** (port 5999) falls back to files in < 6 s, and the next request in < 1.5 s; and the fixture-row guard. Decisions/notifications only checked as ints ≥ 0.
- Live: `uvicorn backend.main:app --port 8000` (no reload) + `Invoke-RestMethod` / `Invoke-WebRequest`:
  - `/problems` source=postgres, 9 problems, p_validity_28 154 / 3.9 / spike, p_customer_service also spike
  - `/problems/p_validity_28` 154, 3.9, spike, silent 1374, 6/6 example posts, 8 daily counts with the peak 12 on 2026-12-03
  - `/problems/p_validity_28/posts` 20 rows, 2026-12-06 → 2026-12-03; limit=1000 → 100
  - `/stats` posts 4386, posts_total 7370, open_problems 9, switch_pct 3.8, decisions_waiting 0
  - `/impact/p_validity_28` notified **1182**, approved_on 2026-12-06, after starts 2026-12-07, before 8, after 14
  - unknown id → 404; "2140"/"2620" absent. Server log printed `[backend.repo] data source: postgres` once. Server stopped; port 8000 free.
- Installed into `.venv` (new packages only, nothing upgraded or downgraded; checked with `--dry-run` first): **pytest 9.2.0, pluggy 1.7.0, iniconfig 2.3.1, psycopg-pool 3.3.3**.

## 4. What failed or was skipped
- No failures. Initial run: 15/15. The fixture guard was added after the live check, so the live check ran on the code before it (normal path unchanged), and 16/16 pass after it.
- I didn't restart the Docker DB to test recovery live (that would disturb the shared DB). The recovery path (pool dropped after a failure, retried after 15 s) is covered only by reading the code.
- Hassan's extra fields: skipped, no report (see §2.1).
- ~~`requirements.txt` not updated~~ → **done** in follow-up 1.

## 5. Changes needed outside my folder
**a) `requirements.txt`** — ✅ **DONE** (follow-up 1): `psycopg-pool==3.3.3`, `pytest==9.2.0`.

**b) `agents/tools/__init__.py` — put `problem_id` in the notification payload**, so `/impact` doesn't have to guess for other problems. `notify_customers` doesn't know the problem today. Suggested signature (additive, default keeps current callers working):
```python
def notify_customers(customer_ids: list[str], title_ar: str, body_ar: str, offer: dict,
                     problem_id: str | None = None) -> dict:
    payload = {"title_ar": title_ar, "body_ar": body_ar, "offer": offer}
    if problem_id:
        payload["problem_id"] = problem_id
```
and pass `problem_id` where the graph calls it. The backend already reads `payload->>'problem_id'`.

**c) `backend/db/load.py`** — ✅ **DONE** (follow-up 2): the fixture problem is no longer written. Still open, optional: drop the sample fixture posts (`rows += [_post_row(p) for p in fixtures.posts()]`). They're harmless (unlabeled), see §2.11.

**d) `backend/routes/runs.py` (follow-up)**: write decision cards to the `decisions` table (`INSERT ... ON CONFLICT (id) DO UPDATE SET json, status`), so `decisions_waiting` survives a backend restart. Not done here because this task only reads the DB.

**e) `docs/contract.md` §3 additions** (proposal; I did not edit the file):
```
| GET | /problems | list of problems (summary fields + `level`) |
| GET | /problems/{id} | full problem + `example_posts` [{id, source, operator, text, rating, date, root_causes, switch_intent}] in example_post_ids order; 404 if unknown |
| GET | /problems/{id}/posts?limit= | labeled posts of the problem (posts.problem_id), newest first; default 20, max 100 |
| GET | /impact/{problem_id} | {"before", "after", "notified", "after_simulated": true, "approved_on": date|null, "after_starts": date} — after is a simulated projection; notified = distinct customers notified for the problem |
| GET | /stats | {"posts" (relevant), "open_problems", "switch_pct" (% of relevant posts with switch intent), "decisions_waiting", "posts_total", "posts_by_source" (relevant), "posts_total_by_source"} |
```
and a note under the table: *Every dashboard response carries `X-Data-Source: postgres|files`.* §4: *`notifications.payload` carries `problem_id`.*

**f) Optional for the frontend brief's persona chips**: `segment_post_counts` on `GET /problems/{id}` (relevant posts of the problem per `segment`). Not added, because there's no frontend request for it yet.

**g) Optional, `nlp/` (AI track)**: a small `python -m nlp.save_problems_db` that only upserts the existing `nlp/output/problems.json` (+ `posts.problem_id`) without rebuilding. It would help after a DB reset on demo day, because `build_problems` may need LLM naming (cached) and pandas. Today the only way to refill the `problems` table is to rerun `build_problems`.

## 6. What to review first
1. `notified` attribution (§2.3): rows without `problem_id` count as `p_validity_28`, and the count is distinct customers. Decide if you agree, and whether to land 5b.
2. `decisions_waiting` = table ∪ in-memory cards (§2.2).
3. `switch_pct` is now the overall 3.8% instead of the demo problem's 3.9% (§2.5). The sidebar/radar number changes.
4. `backend/repo.py` `_query` / `_mark_down` / `_pool`: the fail-fast and recovery logic.
5. The fixture-row guard in `_all_problems`. `load.py` no longer writes problems; note the `save_labels_db` → `build_problems` correction (§2.10).
