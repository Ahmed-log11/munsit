"""ask_persona / ask_munsit / briefing.

ask_persona (task 4 of docs/tasks/ai-tonight.md): a customer persona the manager can interview.
  - WHO: profile from the simulated operator data (agents.persona.profile)
  - WHAT THEY SAY: the problem's real posts most relevant to the question (agents.persona.retrieve)
  - Claude answers in first person, Saudi dialect, 2-4 sentences, ONLY from those; the answer cites
    the post ids it actually used. If the posts don't cover the question, it says so in character.
ask_munsit: answer + chart id picked by the LLM; chart data computed in agents.stats.
briefing: 3 things to look at today, from the current problems; the spiking problem with affected customers first.
All LLM calls through common.llm_cache.cached() (agents.llm.llm_json).
"""
import asyncio
import re

from agents import persona, stats
from agents.llm import llm_json
from agents.data import load_problems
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

BRIEFING_SYSTEM = """You write the morning briefing for a Saudi telecom operator's manager: the 3 things
to look at first today, from the current problems below (already ranked: spikes first, then by customers
affected and posts). Item 1 MUST be the first problem listed (the headline), and its title gives its
number of posts, its peak date and its customers affected. Items 2 and 3: two other
problems from the list, favouring spikes, rising problems and switch intent.
Each title: one short sentence, in Arabic (title_ar, natural Saudi/Gulf business Arabic) and English
(title_en). Use ONLY the numbers and dates given below, written exactly as given, with Western digits.
Do not claim growth that is not given (collection was incomplete before 2026-11-29).

{problems}

Reply with JSON only: {{"items": [{{"title_ar": "...", "title_en": "...", "problem_id": "..."}}]}}"""


def _overview_text() -> str:
    return "\n".join(f"- {r['problem_id']}: {r['name_en']} — {r['posts']} posts, {r['switch_pct']}% say they will "
                     f"switch, most posts about {r['top_operator']}" for r in stats.overview())


# The two questions whose answers are cached (the Ask chips on the Radar, frontend/src/pages/Radar.jsx).
DEMO_QUESTIONS = ["What is the biggest problem and which operator has it most?",
                  "وش نسبة اللي يبون يحولون بسبب الشبكة؟"]


def _not_prepared(question: str) -> str:
    q1, q2 = DEMO_QUESTIONS
    if re.search(r"[؀-ۿ]", question):
        return f"هذا السؤال ليس من أسئلة العرض المجهّزة، فما أقدر أجاوب عليه الحين. جرّب: «{q1}» أو «{q2}»"
    return (f"This question isn't one of the prepared demo questions, so I can't answer it right now. "
            f"Try: \"{q1}\" or \"{q2}\"")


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
    # Cache miss in cache-only mode (or an LLM failure): say so honestly, in the question's language, and point
    # to the prepared questions. Never a canned answer about another topic, never a chart.
    fallback = {"answer": _not_prepared(question), "chart_id": None, "post_ids": []}
    out = await asyncio.to_thread(llm_json, "ask_munsit", system, question, fallback)
    known = {p["id"] for p in example_posts}
    return {"answer": (out.get("answer") or fallback["answer"]).strip(),
            "chart": charts.get(out.get("chart_id") or ""),
            "post_ids": [i for i in out.get("post_ids") or [] if i in known]}


_LEVEL_RANK = {"spike": 2, "rising": 1}
_MONTHS = [("January", "يناير"), ("February", "فبراير"), ("March", "مارس"), ("April", "أبريل"), ("May", "مايو"),
           ("June", "يونيو"), ("July", "يوليو"), ("August", "أغسطس"), ("September", "سبتمبر"),
           ("October", "أكتوبر"), ("November", "نوفمبر"), ("December", "ديسمبر")]


def _peak(problem: dict) -> dict | None:
    """Busiest day of the last 7 in the problem's daily_counts (the spike day for a spiking problem)."""
    days = (problem.get("daily_counts") or [])[-7:]
    return max(days, key=lambda d: d["count"], default=None)


def _numbers(text: str) -> set[str]:
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,"))
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


async def briefing() -> list[dict]:
    """3 things to look at today, from the current problems: [{"title_ar", "title_en", "problem_id"}].
    Item 1 is the spiking problem with the most affected customers (the demo's p_validity_28). Titles whose
    numbers are not in the data are replaced by a rule-based title with the real numbers."""
    problems = sorted(load_problems(), key=lambda p: (-_LEVEL_RANK.get(p.get("level"), 0),
                                                      -(p.get("silent_customers") or 0), -(p.get("post_count") or 0)))
    facts, rule = {}, {}
    for p in problems:
        peak = _peak(p)
        line = (f"{p['id']} ({p['name_en']} / {p['name_ar']}): level {p.get('level', 'normal')}, "
                f"{p['post_count']} posts, {p['switch_intent_pct']}% say they will switch")
        en = f"{p['name_en']}: {p['post_count']} posts, {p['switch_intent_pct']}% say they will switch"
        ar = f"{p['name_ar']}: {p['post_count']} منشور، و{p['switch_intent_pct']}% يقولون إنهم بيحوّلون"
        if p.get("level") in ("spike", "rising") and peak:
            m, d = int(peak["date"][5:7]), int(peak["date"][8:10])
            line += f", {p['level']} peaking on {_MONTHS[m - 1][0]} {d}"
            en = f"{p['level'].capitalize()}: {p['name_en']}, {p['post_count']} posts, peak on {_MONTHS[m - 1][0]} {d}"
            ar = (f"{'ارتفاع حاد' if p['level'] == 'spike' else 'في ازدياد'}: {p['name_ar']}، "
                  f"{p['post_count']} منشور، والذروة {d} {_MONTHS[m - 1][1]}")
        if p.get("silent_customers"):
            line += f", {p['silent_customers']:,} customers affected (from usage data)"
            en += f", {p['silent_customers']:,} customers affected"
            ar += f"، و{p['silent_customers']:,} عميل متأثر"
        facts[p["id"]] = line
        rule[p["id"]] = {"title_ar": ar, "title_en": en, "problem_id": p["id"]}
    if not problems:
        return []
    headline = problems[0]["id"]
    fallback = {"items": [rule[p["id"]] for p in problems[:3]]}
    system = BRIEFING_SYSTEM.format(problems="\n".join(f"- {line}" for line in facts.values()))
    out = await asyncio.to_thread(llm_json, "briefing", system, f"Morning briefing, {stats.last_day().isoformat()}",
                                  fallback)
    items, seen = [], set()
    for i in out.get("items") or []:
        pid = i.get("problem_id") if isinstance(i, dict) else None
        if pid not in facts or pid in seen or not (i.get("title_ar") and i.get("title_en")):
            continue
        allowed = _numbers(facts[pid])
        ok = _numbers(i["title_ar"]) <= allowed and _numbers(i["title_en"]) <= allowed
        if pid == headline:  # the headline must carry the post count shown next to it on the Radar
            ok = ok and all(str(problems[0]["post_count"]) in _numbers(i[k]) for k in ("title_ar", "title_en"))
        items.append({"title_ar": i["title_ar"], "title_en": i["title_en"], "problem_id": pid} if ok else rule[pid])
        seen.add(pid)
    items = items[:3]
    if len(items) != 3 or items[0]["problem_id"] != headline:
        return fallback["items"]
    return items
