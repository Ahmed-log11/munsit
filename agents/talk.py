"""ask_persona / ask_munsit / briefing.

ask_persona (task 4 of docs/tasks/ai-tonight.md): a customer persona the manager can interview.
  - WHO: profile from the simulated operator data (agents.persona.profile)
  - WHAT THEY SAY: the problem's real posts most relevant to the question (agents.persona.retrieve)
  - Claude answers in first person, Saudi dialect, 2-4 sentences, ONLY from those; the answer cites
    the post ids it actually used. If the posts don't cover the question, it says so in character.
ask_munsit: answer + chart id picked by the LLM; chart data computed in agents.stats.
briefing: 3 things customers said on the last day of data, with problem ids.
All LLM calls through common.llm_cache.cached() (agents.llm.llm_json).
"""
import asyncio

from agents import persona, stats
from agents.llm import llm_json
from agents.tools import get_problem

PERSONA_SYSTEM = """You play ONE customer of a Saudi telecom operator, talking to the operator's manager.
You are a {segment_ar} ({segment}). This is you, from the operator's own data:
{profile}

These are real posts written by customers with your problem ({problem}). They are your voice:
{posts}

Answer the manager's question in first person, in natural Saudi dialect, 2-4 short sentences,
using ONLY the facts above (your profile and these posts). Do not invent prices, offers, numbers or
experiences that are not there. Speak as one person, not as "customers". If the profile and posts do
not cover the question, say so honestly in character (for example "والله ما عندي فكرة عن…").
Reply with JSON only: {{"answer": "...", "post_ids": ["ids of the posts you actually drew on"]}}"""


async def ask_persona(problem_id: str, segment: str, question: str) -> dict:
    problem = get_problem(problem_id)
    prof = persona.profile(problem_id, segment)
    posts = persona.retrieve(problem_id, question, segment, k=10)
    if not posts:
        return {"answer": "والله ما عندي شي أقوله عن هالموضوع.", "post_ids": []}
    system = PERSONA_SYSTEM.format(
        segment=segment, segment_ar=prof["segment_ar"], profile=persona.profile_text(prof),
        problem=problem.get("name_en") or problem_id,
        posts="\n".join(f"[{p['id']}] {p['text'][:400]}" for p in posts))
    top = posts[0]
    fallback = {"answer": f"أنا {prof['segment_ar']}، وزي ما قال واحد مثلي: «{top['text'][:160]}»",
                "post_ids": [top["id"]]}
    out = await asyncio.to_thread(llm_json, "persona", system, question, fallback)
    retrieved = {p["id"] for p in posts}
    used = [i for i in out.get("post_ids") or [] if i in retrieved]
    return {"answer": (out.get("answer") or fallback["answer"]).strip(),
            "post_ids": used or fallback["post_ids"]}


MUNSIT_SYSTEM = """You are Munsit, an analyst for a Saudi telecom operator's management. You answer
questions about what customers say, using ONLY the numbers and posts below (7,370 real posts from X,
YouTube and app reviews, labeled by root cause and switch intent).

Problems (one per root cause):
{overview}

Example posts:
{examples}

Charts you can attach (pick the one that best supports the answer, or null):
{charts}

Rules: answer in the language of the question, 2-3 sentences, with the exact numbers above. Do not
claim growth or a trend from week-over-week counts: X was collected only for the last week, so recent
days look bigger for every problem. Cite only post ids listed above.
Reply with JSON only: {{"answer": "...", "chart_id": "one id from the list or null", "post_ids": ["..."]}}"""

BRIEFING_SYSTEM = """You write the morning briefing for a Saudi telecom operator's manager: the 3 most
important things customers said on {day}. Use ONLY the posts and numbers below. Pick 3 different
problems, favouring many posts and switch intent. Each title: one short sentence with a number when
there is one, in Arabic (title_ar, natural Saudi/Gulf business Arabic) and English (title_en).
Do not claim growth versus earlier days (collection was incomplete before this week).

{day_posts}

Reply with JSON only: {{"items": [{{"title_ar": "...", "title_en": "...", "problem_id": "..."}}]}}"""


def _overview_text() -> str:
    return "\n".join(f"- {r['problem_id']}: {r['name_en']} — {r['posts']} posts, {r['switch_pct']}% say they will "
                     f"switch, most posts about {r['top_operator']}" for r in stats.overview())


async def ask_munsit(question: str) -> dict:
    """Free question about the data -> {"answer", "chart": {type,x,y,data} | None, "post_ids"}.
    The LLM writes the answer and picks a chart id; the chart data is computed, never written by the LLM."""
    charts = stats.charts()
    example_posts = [p for r in stats.overview()[:9] for p in stats.examples(r["root_cause"], k=2)]
    system = MUNSIT_SYSTEM.format(
        overview=_overview_text(),
        examples="\n".join(f"[{p['id']}] ({', '.join(p['root_causes'])}, {p['operator']}) {p['text'][:200]}"
                           for p in example_posts),
        charts=", ".join(charts))
    top = stats.overview()[0]
    fallback = {"answer": f"The biggest problem is {top['name_en']}: {top['posts']} posts, "
                          f"{top['switch_pct']}% say they will switch.",
                "chart_id": "posts_by_problem", "post_ids": [p["id"] for p in example_posts[:2]]}
    out = await asyncio.to_thread(llm_json, "ask_munsit", system, question, fallback)
    known = {p["id"] for p in example_posts}
    return {"answer": (out.get("answer") or fallback["answer"]).strip(),
            "chart": charts.get(out.get("chart_id") or ""),
            "post_ids": [i for i in out.get("post_ids") or [] if i in known]}


async def briefing() -> list[dict]:
    """3 things customers said on the last day of data: [{"title_ar", "title_en", "problem_id"}]."""
    day = stats.last_day().isoformat()
    rows = []
    for r in stats.overview():
        posts = stats.examples(r["root_cause"], k=3, since=day)
        n_day = sum(1 for p in stats.relevant() if r["root_cause"] in p["root_causes"] and p["date"] == day)
        if n_day:
            rows.append((r, n_day, posts))
    text = "\n\n".join(
        f"{r['problem_id']} ({r['name_en']}): {n} posts on {day}, {r['switch_pct']}% switch intent overall\n"
        + "\n".join(f"  [{p['id']}] {p['text'][:200]}" for p in posts) for r, n, posts in rows)
    ranked = sorted(rows, key=lambda x: -x[1])[:3]
    fallback = {"items": [{"title_ar": f"{n} شكوى عن {r['name_ar']} أمس", "title_en": f"{n} posts about {r['name_en']} yesterday",
                           "problem_id": r["problem_id"]} for r, n, _ in ranked]}
    out = await asyncio.to_thread(llm_json, "briefing", BRIEFING_SYSTEM.format(day=day, day_posts=text), day, fallback)
    valid = {r["problem_id"] for r, _, _ in rows}
    items = [i for i in out.get("items") or [] if isinstance(i, dict) and i.get("problem_id") in valid
             and i.get("title_ar") and i.get("title_en")][:3]
    return items if len(items) == 3 else fallback["items"]
