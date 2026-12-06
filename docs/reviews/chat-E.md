# Chat E: Arabic card title / reason / finance note, contract update

Branch `feat/backend-db`. Nothing committed, pushed or merged. LLM spend: **≈ $0.008** (1 call).
Final state: backend stopped (nothing listening on 8002, no uvicorn or MCP processes left), `infra.reset` → `RESET OK`,
no `nlp/output/notifications.jsonl`.

## 1. Files changed

| file | change |
| --- | --- |
| `agents/graph.py` | **TASK 1**: `CARD_TEXT_AR_SYSTEM` + `arabic_card_text(card)`: one new cached call (namespace `card_text_ar` → `cache/agents_card_text_ar/`) translates `title`, `reason`, `finance_note` together. `decide()` adds `title_ar`, `reason_ar`, `finance_note_ar` to the card; the English fields are unchanged. Guard: a field is used only if it is Arabic **and** has exactly the same set of numbers as the English (`card_numbers()`: Eastern → Western digits, thousands commas dropped). Otherwise that `_ar` field gets the English text and one line is logged. A cache miss or LLM failure gives the English text, never a crash. `import sys` added. No department, finance, card or card_ar prompt changed. |
| `docs/contract.md` | **TASK 2**: additive only (62 lines added, 0 removed). "Changelog 2026-12-07" at the top; TraceEvent extras (`notified`, `affected_customers`, `card`); card field table (`*_ar`, `department_ar`, `action_en`, `notified`, `notify_message_ar`); `cost_of_option` returns; §3 `X-Data-Source` note + response-field table (chat A, with `switch_pct`'s new meaning flagged); §4 optional `notifications.payload.problem_id`. |
| `cache/agents_card_text_ar/0e898dd677c1edde540ceeb8.json` | **new**: Arabic title / reason / finance note of the demo card |
| `docs/reviews/chat-E.md` | this report |

## 2. Decisions I made on my own
1. **A new namespace, not a change to `card_ar`.** Adding the header to the existing `card_ar` prompt would change its key and need a re-warm of the actions too. With a separate call every existing key is still hit (checked: the warm-up wrote exactly one file).
2. **Number check = same set of numbers**, sign ignored (Arabic may put the minus after the number). For the demo card all three fields pass: title {28}; reason 9 numbers; finance note 15 numbers, all equal.
3. **Fallback is the English text** in the `_ar` field (not `null`), so the frontend can always show `*_ar` without a null check.
4. The translation is part of `decide()`, so the `decision_card` trace event and `/decisions` carry it. The warm-up run took 12 s for it; the cache-only run is back to 11 s.
5. **Contract, `notifications.payload.problem_id`**: chat A §5b was **not** implemented (`notify_customers` still writes `{title_ar, body_ar, offer}`). The contract marks it as optional and says so, rather than claiming it exists.
6. In the contract I put the 2026-12-07 changelog as its own section above the old `## Changelog`, so Hassan sees it first. Nothing in the old one was touched.

## 3. Checks run

1. `python -m infra.reset` → `RESET OK` (0 runs / trace / decisions / notifications; 154 + spike checks OK).
2. **Warm-up**: backend on 8002, `LLM_CACHE_ONLY=false`, `USE_MCP=true`, no reload → smoke 12/12; cache diff before/after = **1 new file** (`agents_card_text_ar/0e898dd6…`), no other file written. Server stopped, reset.
3. **Real run**: backend on 8002, `LLM_CACHE_ONLY=true`, `USE_MCP=true`, no reload; `[startup] MCP warm-up done in 3.7s: {'insights': 'ok', 'plans': 'ok', 'customers': 'ok'}`.
   `python -m infra.smoke_demo --base-url http://127.0.0.1:8002 --server-log <stderr log>`:

| check | result | detail |
| --- | --- | --- |
| 1 /problems has p_validity_28 with level | PASS | spike, 154, source=postgres |
| 2 phone socket open | PASS | |
| 3 trace reaches waiting_approval | PASS | 27 events in 11 s |
| 4a affected_customers == 1374 | PASS | 1374 |
| 4b margin_impact_pct ~ -3.8 | PASS | -3.8 |
| 4c no fixture numbers (2140, 2620) | PASS | |
| 5a approve returns status approved | PASS | http 200 |
| 5b trace has approved + notified events | PASS | تم إشعار 1,182 من 1,374 عميل متأثر (الموافقون على التواصل) |
| 6 c_0001 gets notification within 30 s | PASS | 1.6 s |
| 7 /impact notified == 1182 | PASS | approved_on 2026-12-07 |
| LLM cache: no misses in server log | PASS | **0 misses** |
| server log: no tracebacks | PASS | |
| **total** | **12/12** | |

4. **Arabic fields** on the card from `GET /decisions` (cache-only run): all three Arabic, same numbers as the English:
   - `title_ar`: معالجة الانقطاع المبكر لباقات الـ 28 يومًا
   - `reason_ar`: تشير 154 منشورًا (3.9% منها تهدد بالانتقال إلى مشغّل آخر، وفي تصاعد) و1,374 عميلًا متأثرًا … (53%) … (29%) … 30 يومًا بسعة 15 جيجا وسعر 75 ريال …
   - `finance_note_ar`: الهامش -3.8% (1347 ريال شهريًا لعدد 1374 عميلًا). الاحتفاظ بنحو 19 من أصل 54 … 495 ريال … 35% … 0.98 … 3.8% … 26.07 … 5.0% (1.30 ريال) … 3.0 ريال … 0.0 …
5. Backend stopped, `infra.reset` → `RESET OK`. `pytest tests -q` → 16 passed.

## 4. Money spent
1 call to `claude-sonnet-5-5`: 543 input tokens + ~656 output tokens (counted with the free `count_tokens`
endpoint on the exact prompt and cached reply; the key hash matches the file) ≈ **$0.0076** at $2 / $10 per MTok.
Budget $1.

## 5. New cache files to commit
- `cache/agents_card_text_ar/0e898dd677c1edde540ceeb8.json` (**new in this chat**)
- `cache/agents_card_ar/a8587ce63662ef9eb92ff9e4.json` (from chat D, still untracked)

Without them, Railway shows the card header (or actions) in English and logs a cache miss. If a department or
finance answer changes, the card text changes, so re-warm `card_text_ar` too (~$0.008 per card).

## 6. What failed or was skipped
- Nothing failed.
- `USE_MCP=false` was not run as a server (the change doesn't touch the tools).
- Only the demo card was warmed. Another problem's card would miss in cache-only mode and show the English text in the `_ar` fields (no crash).

## 7. WhatsApp message for Hassan

> هلا حسان 👋 ملخص تغييرات اليوم اللي تهم الواجهة (كلها إضافات، ما حذفنا ولا غيّرنا اسم أي حقل، والتفاصيل في docs/contract.md تحت "Changelog 2026-12-07"):
>
> 1️⃣ كل ردود الداشبورد (/problems و /stats و /impact) فيها هيدر `X-Data-Source` قيمته `postgres` أو `files`. ممكن تعرضه كشارة صغيرة.
> 2️⃣ `/stats`: الـ `switch_pct` صار النسبة العامة لكل المنشورات **3.8%** بدل 3.9% حقت مشكلة الـ28 يوم، فالرقم في السايدبار بيتغير. وفيه حقول جديدة: `posts_total` (7,370) و `posts_by_source` و `posts_total_by_source`.
> 3️⃣ `/problems` فيها `level` (normal / rising / spike)، و `/problems/{id}` فيها `example_posts`، و `/problems/{id}/posts` الافتراضي صار 20 والحد الأعلى 100.
> 4️⃣ `/impact`: فيه `after_simulated: true` و `approved_on` (بتوقيت الرياض) و `after_starts`، و `notified` = عدد العملاء المختلفين.
> 5️⃣ بطاقة القرار صار فيها عربي: `title_ar` و `reason_ar` و `finance_note_ar` و `department_ar`. والإجراءات `actions[].action` صارت عربي (الإنجليزي في `action_en`) ومعها `department_ar`. الحقول الإنجليزية زي ما هي. والأرقام في العربي نفسها بالضبط.
> 6️⃣ بعد الموافقة البطاقة فيها `notified` و `notify_message_ar`، وحدث `notified` في التريس صار عربي وفيه `notified` و `affected_customers`.
>
> تم التحقق: smoke 12/12 وبدون أي cache miss ✅
