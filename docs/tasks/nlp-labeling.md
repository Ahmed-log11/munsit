# Task brief: AI track — Labeling (Understand, step 1)

Owner: Hassan · Folders: `nlp/` only · Branch: `ai` (pull `main` first)

## Goal
Turn `data/posts.csv` (7,370 real posts: X, YouTube, Google Play, App Store) into
`nlp/output/labeled_posts.csv`: every post gets the labeled-post fields from `docs/contract.md`.
Everything after this (clusters, problem tree, spikes, the real `p_validity_28`, personas)
reads this file. It is the critical path for tonight's checkpoint.

## Setup
```powershell
git pull origin main
pip install -r requirements.txt
pip install langchain-anthropic
```
`.env`:
```
LLM_API_KEY=...
LLM_MODEL=claude-sonnet-5-5      # agents, personas
LABEL_MODEL=claude-haiku-5-5     # bulk labeling (if it passes the comparison below)
```

## Fields per post (contract: labeled posts)
| Field | Values | Rule |
| --- | --- | --- |
| is_relevant | true / false | true only if a CUSTOMER talks about a telecom service (network, data, plans, prices, validity, app, billing, SIM, customer service). false for: company/agent replies ("هلا والله صديقنا…", "نعتذر منك…"), greetings and prayers to the brand, ads, contests, spam, one-word praise ("ممتاز", "👍"), off-topic |
| operator | stc / mobily / zain / virgin / other / unknown | keep the given operator if present; fill it for X topic rows from the text (Yaqoot, Salam, Lebara, Red Bull → other) |
| root_causes | list from: coverage, speed, pricing, validity_plan, app, customer_service, billing, sim_esim, other | multi-label; empty list if not relevant |
| switch_intent | true / false | true only if the customer says they will leave, switch, or already switched ("بحوّل", "بنقل رقمي", "حولت لـ…") |
| sentiment | negative / neutral / positive | |
| segment | student / driver / visitor / family / other / null | ONLY if the post states or clearly implies it ("طالب", "كابتن توصيل", "زائر", "عيالي", "أهلي"). Otherwise null; never guess |
| problem_id | (empty for now) | filled by clustering in the next step |

`validity_plan` = the 28-day validity, plan duration, data running out before the period ends, renewal timing.

## Steps
1. **Label-set check (300 posts, ~10 min).** Send 300 random relevant-looking posts to the LLM
   WITHOUT our label list; ask it to group them into categories with counts and 2 examples each.
   Compare with our 9 root causes. If a big category is missing (e.g. roaming, 5G/home internet),
   tell Ahmed before changing the contract.
2. **Prompt** (`nlp/label_llm.py`): system prompt with the field definitions above + 8–10 few-shot
   examples in Saudi dialect (include: a company reply → not relevant, "ممتاز" → not relevant,
   a 28-day complaint, a switch threat, an app login problem, a student). Output: a JSON array,
   one object per post with its `id`.
3. **Batching:** 20 posts per call; every call through `common/llm_cache.cached()`; parallel with a
   small thread pool (e.g. 4–8). Validate every answer: unknown labels dropped, missing ids retried
   once, then marked `label_error`. Never crash the whole run on one bad batch.
4. **Model comparison (50 posts):** label the same 50 with Haiku and Sonnet, print side by side,
   Ahmed and Hassan read them. If Haiku is close on Saudi dialect, use Haiku for the rest.
5. **Run all 7,370.** Write `nlp/output/labeled_posts.csv` (posts.csv columns + label fields) and
   update the `posts` table in Postgres (is_relevant, operator, root_causes, switch_intent,
   sentiment, segment).
6. **Report:** relevant count per source; root causes × operator; switch-intent %; segments found;
   validity_plan posts per day from X `query_type = 'topic'` rows; 10 random labeled examples.
7. **`nlp/classify.py`:** `classify(texts)` reuses the same prompt so new posts (live ingestion)
   are labeled the same way.

## Expected cost (Claude)
~370 calls. Haiku 5.5 ≈ $0.30 for everything; Sonnet 5.5 ≈ $6. Re-runs are free (cache).

## Done when
- `labeled_posts.csv` exists with all 7,370 rows and no crash
- the report shows validity_plan as a clear problem with real quotes
- Ahmed has read 30 random labels and agrees with them

## Next (after this)
embeddings (bge-m3) → BERTopic per root cause → LLM names clusters + sub-causes (problem tree)
→ spikes → `build_problems()` → real `p_validity_28` → agents run on it.

## First prompt for Claude Code
```
Read CLAUDE.md, docs/contract.md and docs/tasks/nlp-labeling.md. I own nlp/ only.
Do step 1 (label-set check on 300 posts) and show me the categories. Then build
nlp/label_llm.py (steps 2-3) and run the 50-post Haiku vs Sonnet comparison (step 4).
Use LABEL_MODEL from .env. Small steps; I run the commands. Don't commit.
```
