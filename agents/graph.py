"""Munsit agent graph (LangGraph, orchestrator-workers).

    coordinator ─► department agents in parallel (network, product, digital, marketing, care)
                ─► finance critic ─(over budget, max 2 rounds)─► revise the rejected departments
                ─► coordinator builds the decision card ─► interrupt() for the manager
                ─► approved ─► notify customers ("طلبتوا وسوّينا")

Every node reports progress as TraceEvents (contract section 2) through a custom event named
"trace", so graph.astream_events(...) carries them in exactly the contract format.
Each agent reaches tools only through agents.toolbox.call_tool (its own MCP server).
Every LLM call goes through agents.llm.llm_json -> common.llm_cache.cached(); with no API key,
each node uses its rule-based fallback so the demo always runs.

Try it:  python -m agents.try_graph
"""
import asyncio
import re
import sys
from datetime import datetime, timezone
from typing import Annotated, TypedDict

from langchain_core.callbacks import adispatch_custom_event, dispatch_custom_event
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import var_child_runnable_config
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agents.llm import llm_json
from common import fixtures
from agents.toolbox import call_tool

DEPARTMENTS = ["network", "product", "digital", "marketing", "care"]

# Rule-based routing, used when there is no LLM (and when the LLM answer is unusable)
ROUTES = {
    "coverage": ["network", "care"],
    "speed": ["network", "care"],
    "pricing": ["product", "marketing"],
    "validity_plan": ["product", "marketing", "care"],
    "app": ["digital", "care"],
    "customer_service": ["care"],
    "billing": ["digital", "care"],
    "sim_esim": ["digital", "care"],
    "other": ["care"],
}

# Finance rules (assumptions, stated in the finance note)
MAX_COST_PER_USER = 3.0   # SAR per affected customer per month, per action
MAX_MARGIN_IMPACT_PCT = 5.0  # the whole package may cost at most 5% of the monthly margin per user
MAX_REVISE_ROUNDS = 2
KEEP_RATE = 0.35          # share of customers who mention switching that the fix keeps


def merge_proposals(old: list[dict] | None, new: list[dict] | None) -> list[dict]:
    """Parallel agents each add a proposal; a revised proposal replaces its department's old one."""
    merged = {p["department"]: p for p in (old or [])}
    for p in new or []:
        merged[p["department"]] = p
    return list(merged.values())


class MunsitState(TypedDict, total=False):
    run_id: str
    problem_id: str
    problem: dict
    evidence: list[dict]
    departments: list[str]
    proposals: Annotated[list[dict], merge_proposals]
    critiques: dict          # department -> finance critique for the current revise round
    to_revise: list[str]     # departments finance sent back
    round: int               # revise rounds done
    finance_ctx: dict        # affected count + plan catalog, loaded once per run
    finance: dict            # finance numbers for the card
    card: dict
    decision: dict


# ---------- helpers ----------

def make_event(run_id: str, agent: str, type_: str, message: str, tool: str | None = None, **extra) -> dict:
    return {"run_id": run_id, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "agent": agent, "type": type_, "tool": tool, "message": message, **extra}


async def emit(state: MunsitState, config: RunnableConfig, agent: str, type_: str, message: str,
               tool: str | None = None, **extra) -> None:
    await adispatch_custom_event("trace", make_event(state["run_id"], agent, type_, message, tool, **extra),
                                 config=config)


def emit_sync(state: MunsitState, config: RunnableConfig, agent: str, type_: str, message: str) -> None:
    dispatch_custom_event("trace", make_event(state["run_id"], agent, type_, message), config=config)


async def use_tool(state, config, agent: str, tool: str, message: str, **kwargs):
    await emit(state, config, agent, "tool_call", message, tool=tool)
    return await call_tool(agent, tool, **kwargs)


async def ask_llm(namespace: str, system: str, prompt: str, fallback: dict) -> dict:
    # llm_json is blocking (HTTP); run it in a thread so parallel agents really run in parallel
    return await asyncio.to_thread(llm_json, namespace, system, prompt, fallback)


def problem_brief(problem: dict, evidence: list[dict]) -> str:
    """Compact text description of a problem for prompts."""
    lines = [f"Problem: {problem.get('name_en')} / {problem.get('name_ar')}",
             f"Root cause: {problem.get('root_cause')}"]
    stats = [f"{problem.get('post_count')} customer posts"]
    if problem.get("trend_pct") is not None:
        stats.append(f"trend {problem['trend_pct']:+}% week over week")
    if problem.get("switch_intent_pct") is not None:
        stats.append(f"{problem['switch_intent_pct']}% of them say they will switch operator")
    if problem.get("spike"):
        stats.append("spike detected")
    lines.append("Volume: " + ", ".join(stats))
    if problem.get("sub_causes"):
        lines.append("Sub-causes: " + "; ".join(f"{s['name_en']} ({s['post_count']})" for s in problem["sub_causes"]))
    if problem.get("segments"):
        lines.append("Affected customers by segment: "
                     + ", ".join(f"{k} {round(v * 100)}%" for k, v in problem["segments"].items()))
    if problem.get("silent_customers"):
        lines.append(f"Silent customers (affected, never complained): {problem['silent_customers']}")
    lines.append("Customer posts (Saudi dialect):")
    lines += [f"[{p['id']}] {p['text']}" for p in evidence]
    return "\n".join(lines)


def top_segment(problem: dict) -> str | None:
    segs = problem.get("segments") or {}
    return max(segs, key=segs.get) if segs else None


def arabic_digits(text) -> str:
    return str(text).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


# ---------- coordinator ----------

ROUTE_SYSTEM = (
    "You are the coordinator of a Saudi telecom operator's customer-loyalty team. "
    "Pick which departments must act on a customer problem. Departments: "
    "network (coverage, outages, speed), product (plans, bundles, pricing, validity), "
    "digital (app, website, payments, eSIM), marketing (messaging, campaigns, offers), "
    "care (customer service, proactive contact). Pick 2-4. "
    'Reply with JSON only: {"departments": [...], "reason": "one short sentence"}'
)


async def coordinator(state: MunsitState, config: RunnableConfig) -> dict:
    pid = state["problem_id"]
    await emit(state, config, "coordinator", "start", f"Received problem {pid}")
    problem = await use_tool(state, config, "coordinator", "get_problem", "Loading the problem", problem_id=pid)
    if not problem:
        raise ValueError(f"Unknown problem_id: {pid}")
    evidence = await use_tool(state, config, "coordinator", "get_evidence", "Reading customer posts",
                              problem_id=pid)

    rule = ROUTES.get(problem.get("root_cause"), ["care"])
    out = await ask_llm("route", ROUTE_SYSTEM, problem_brief(problem, evidence),
                        fallback={"departments": rule, "reason": f"root cause is {problem.get('root_cause')}"})
    departments = [d for d in DEPARTMENTS if d in out.get("departments", [])] or rule
    await emit(state, config, "coordinator", "routed",
               f"Routing to {', '.join(departments)}: {out.get('reason', '')}".strip())
    return {"problem": problem, "evidence": evidence, "departments": departments,
            "round": 0, "to_revise": [], "critiques": {}}


def to_departments(state: MunsitState) -> list[str]:
    return state["departments"]  # each runs as a parallel branch


# ---------- department agents ----------

DEPT_SYSTEM = (
    "You are the {dept} department agent of a Saudi telecom operator. Your job: {focus}. "
    "Other departments work on the same problem in parallel, so stay inside your job and do not "
    "propose what belongs to another department ({others}). "
    "Propose ONE concrete action your department takes to fix the customer problem, grounded in "
    "the customer posts and numbers given. "
    "cost_per_user = SAR per affected customer per month; price it honestly with these unit costs: "
    "{unit_costs}. Finance checks it against a budget of {budget} SAR per action. "
    "Cite only post IDs that appear in the posts. "
    "Reply with JSON only: {schema}"
)
BASE_SCHEMA = ('{{"title": "3-6 words", "action": "one sentence, max 30 words", "cost_per_user": 0.0, '
               '"reason": "one sentence citing the posts or numbers", "evidence_post_ids": ["..."]{extra}}}')
JOBS = {
    "network": "the network: coverage, outages and speed (use the outages list)",
    "product": "the plan itself: bundles, validity and price (choose a plan from the catalog)",
    "digital": "the app and website: usage counters, expiry reminders, renewal and payment flows",
    "marketing": "telling affected customers that we listened and fixed it",
    "care": "proactive care for the affected customers who keep running out early",
}

FOCUS = {
    "network": JOBS["network"],
    "product": JOBS["product"] + ". Pick the plan that fixes what the posts complain about",
    "digital": JOBS["digital"] + ". Reminders and counters are yours, not marketing's or care's",
    "marketing": JOBS["marketing"] + ". Propose the announcement campaign (who first, which "
                 "channel) and write message_ar: the SMS/push text in natural Saudi Arabic, 1-2 short "
                 "sentences, starting with 'طلبتوا وسوّينا', announcing the full-month fix the posts ask for. "
                 "Do not propose reminders or alerts (digital owns those)",
    "care": JOBS["care"] + ". Propose the retention gesture you believe will actually keep them "
            "(for example compensation data or a free renewal), sized to what they lost, and price it "
            "with the unit costs. Do not propose reminders or announcements (digital and marketing own those)",
}


def unit_costs() -> str:
    """Cost facts for pricing proposals: data from the plan catalog, messaging assumptions."""
    catalog = fixtures.plan_catalog()
    per_gb = min(p["cost_sar"] / p["data_gb"] for p in catalog)
    return (f"1GB of data costs the operator {per_gb:.2f} SAR (cheapest plan in the catalog); "
            "one SMS or push message 0.05 SAR; one agent phone call 3 SAR; "
            "an app change about 0.1-0.3 SAR per user per month once built")
EXTRA_FIELDS = {"product": ', "plan_id": "..."', "marketing": ', "message_ar": "..."'}


async def gather(dept: str, state: MunsitState, config: RunnableConfig) -> dict:
    """Each department calls only its own tools; returns what it learned."""
    pid, problem = state["problem_id"], state["problem"]
    if dept == "network":
        areas = sorted({p.get("area") for p in state["evidence"] if p.get("area")})
        outages = await use_tool(state, config, dept, "get_outages", "Checking outages in complaint areas")
        outages = [o for o in outages or [] if not areas or o.get("area") in areas]
        return {"areas": areas, "outages": outages}
    if dept == "product":
        catalog = await use_tool(state, config, dept, "get_plan_catalog", "Checking plans catalog")
        return {"catalog": catalog}
    if dept == "digital":
        posts = await use_tool(state, config, dept, "get_evidence", "Reading app-related posts",
                               problem_id=pid, limit=10)
        return {"posts": posts}
    segment = top_segment(problem) if dept == "marketing" else None
    affected = await use_tool(state, config, dept, "find_affected_customers",
                              f"Finding affected customers{f' ({segment}s first)' if segment else ''}",
                              problem_id=pid, segment=segment)
    return {"affected": affected.get("count", 0), "segment": segment}


def fallback_proposal(dept: str, state: MunsitState, facts: dict, revising: bool) -> dict:
    """Rule-based proposal when there is no LLM."""
    problem = state["problem"]
    ev = [p["id"] for p in state["evidence"]]
    if dept == "network":
        if facts["outages"]:
            return {"title": "Fix outage areas", "cost_per_user": 1.0, "evidence_post_ids": ev[:2],
                    "action": f"Prioritise repairs in {', '.join(facts['areas'])} and credit 1GB to affected customers",
                    "reason": f"{len(facts['outages'])} outages match complaint areas"}
        return {"title": "Monitor complaint areas", "cost_per_user": 0.0, "evidence_post_ids": ev[:2],
                "action": f"No outage linked; watch coverage KPIs in {', '.join(facts['areas']) or 'complaint areas'} for 2 weeks",
                "reason": "Complaints are not explained by network outages"}
    if dept == "product":
        catalog = facts["catalog"]
        monthly = sorted((p for p in catalog if p["validity_days"] >= 30), key=lambda p: p["price_sar"])
        pick = monthly[0] if monthly else catalog[0]
        return {"title": "Full-month validity bundle", "plan_id": pick["id"], "cost_per_user": 0.0,
                "action": f"Launch a {pick['validity_days']}-day {pick['data_gb']}GB bundle at {pick['price_sar']} SAR",
                "reason": "Customers want a plan that lasts a real month", "evidence_post_ids": ev[:3]}
    if dept == "digital":
        return {"title": "Days-left counter in app", "cost_per_user": 0.2, "evidence_post_ids": ev[1:3],
                "action": "Show days and data left in the app home screen, with a reminder 3 days before expiry",
                "reason": "Customers are surprised when data or validity runs out"}
    if dept == "marketing":
        seg = facts["segment"] or "customer"
        return {"title": "Tell them we listened", "cost_per_user": 0.1, "evidence_post_ids": ev[3:5],
                "action": f"Send 'طلبتوا وسوّينا' to {facts['affected']} affected customers, {seg}s first",
                "reason": f"{seg.capitalize()}s are the largest affected segment",
                "message_ar": "طلبتوا وسوّينا: باقة شهر كامل بدل ٢٨ يوم"}
    # care: first idea is generous; finance pushes back; the revision is cheap
    silent = problem.get("silent_customers") or facts.get("affected", 0)
    if not revising:
        return {"title": "Gift data to silent customers", "cost_per_user": 4.0, "evidence_post_ids": ev[:2],
                "action": f"Gift 2GB to the {silent} silent customers whose data runs out early",
                "reason": "They are affected but never complained, so they leave quietly"}
    return {"title": "Proactive SMS to silent customers", "cost_per_user": 0.1, "evidence_post_ids": ev[:2],
            "action": f"Proactive SMS to the {silent} silent customers offering the full-month bundle",
            "reason": "Reaches quiet churners at almost no cost"}


def clean_proposal(dept: str, out: dict, fb: dict, state: MunsitState, facts: dict) -> dict:
    """Keep the LLM answer inside what the tools returned."""
    posts = {p["id"] for p in state["evidence"]}
    try:
        cost = float(out.get("cost_per_user"))
    except (TypeError, ValueError):
        cost = fb["cost_per_user"]
    proposal = {
        "department": dept,
        "title": out.get("title") or fb["title"],
        "action": out.get("action") or fb["action"],
        "cost_per_user": round(max(cost, 0.0), 2),
        "reason": out.get("reason") or fb["reason"],
        "evidence_post_ids": [i for i in out.get("evidence_post_ids") or [] if i in posts] or fb["evidence_post_ids"],
    }
    if dept == "product":
        ids = {p["id"] for p in facts["catalog"]}
        proposal["plan_id"] = out.get("plan_id") if out.get("plan_id") in ids else fb["plan_id"]
    if dept == "marketing":
        proposal["message_ar"] = out.get("message_ar") or fb["message_ar"]
    return proposal


def make_department(dept: str):
    async def agent(state: MunsitState, config: RunnableConfig) -> dict:
        critique = state.get("critiques", {}).get(dept) if dept in state.get("to_revise", []) else None
        previous = next((p for p in state.get("proposals", []) if p["department"] == dept), None)
        if critique:
            await emit(state, config, dept, "revise", f"Revising after finance: {critique}")

        facts = await gather(dept, state, config)
        fb = fallback_proposal(dept, state, facts, revising=bool(critique))
        others = "; ".join(f"{d}: {JOBS[d]}" for d in DEPARTMENTS if d != dept)
        system = DEPT_SYSTEM.format(dept=dept, focus=FOCUS[dept], budget=MAX_COST_PER_USER, others=others,
                                    unit_costs=unit_costs(),
                                    schema=BASE_SCHEMA.format(extra=EXTRA_FIELDS.get(dept, "")))
        prompt = problem_brief(state["problem"], state["evidence"])
        prompt += "\n\nWhat your tools returned:\n" + str(facts)
        if critique:
            prompt += (f"\n\nFinance rejected your previous proposal ({previous['action']}, "
                       f"{previous['cost_per_user']} SAR/user): {critique}\nPropose a cheaper alternative.")
        out = await ask_llm(dept, system, prompt, fb)

        proposal = clean_proposal(dept, out, fb, state, facts)
        if dept == "product":  # the plan's cost comes from cost_of_option, never from the LLM's guess
            option = await use_tool(state, config, dept, "cost_of_option", f"Costing {proposal['plan_id']}",
                                    plan_id=proposal["plan_id"],
                                    affected_customers=state["problem"].get("silent_customers") or 0)
            proposal["cost_per_user"] = option["cost_per_user_sar"]
        await emit(state, config, dept, "proposal", f"{proposal['action']} ({proposal['cost_per_user']} SAR/user)")
        return {"proposals": [proposal]}

    agent.__name__ = f"{dept}_agent"
    return agent


# ---------- finance critic ----------

FINANCE_SYSTEM = (
    "You are the finance critic of a Saudi telecom operator. Review the department proposals "
    "against the numbers given. Budget: {budget} SAR per affected customer per month per action, and "
    "the whole package may cost at most {max_margin}% of the monthly margin per user. "
    "Reject a proposal only for a clear financial reason. "
    'Reply with JSON only: {{"verdicts": [{{"department": "...", "ok": true, "critique": "one sentence"}}], '
    '"note": "one or two sentences for the manager"}}'
)


async def finance(state: MunsitState, config: RunnableConfig) -> dict:
    pid, problem = state["problem_id"], state["problem"]
    proposals = list(state["proposals"])
    ctx = state.get("finance_ctx")
    if not ctx:  # first pass only; revise rounds reuse it
        ctx = {"affected": (await use_tool(state, config, "finance", "find_affected_customers",
                                           "Counting affected customers", problem_id=pid)).get("count", 0),
               "catalog": await use_tool(state, config, "finance", "get_plan_catalog", "Loading plan costs")}
    affected, catalog = ctx["affected"], ctx["catalog"]

    # Baseline: the cheapest 28-day plan customers are on today; margins normalised to a month
    base = min((p for p in catalog if p["validity_days"] < 30), key=lambda p: p["price_sar"], default=catalog[0])
    base_monthly = (base["price_sar"] - base["cost_sar"]) * 365 / base["validity_days"] / 12

    for p in proposals:
        if p["department"] == "product" and p.get("plan_id") and "finance_cost" not in p:
            option = await use_tool(state, config, "finance", "cost_of_option",
                                    f"Costing {p['plan_id']} for {affected} customers",
                                    plan_id=p["plan_id"], affected_customers=affected)
            p["cost_per_user"] = option["cost_per_user_sar"]  # margin lost per user: the tool's number
            p["finance_cost"] = True

    # Rules first: over budget is never ok
    over = {p["department"]: p for p in proposals if p["cost_per_user"] > MAX_COST_PER_USER}
    rule_verdicts = {p["department"]: (
        f"{p['cost_per_user']} SAR/user is over the {MAX_COST_PER_USER} SAR budget; find a cheaper option"
        if p["department"] in over else "Within budget") for p in proposals}

    numbers = (f"Affected customers: {affected}. Baseline monthly margin per user: {base_monthly:.2f} SAR "
               f"({base['name']}). Proposals:\n" + "\n".join(
                   f"- {p['department']}: {p['action']} ({p['cost_per_user']} SAR/user/month)" for p in proposals))
    out = await ask_llm("finance", FINANCE_SYSTEM.format(budget=MAX_COST_PER_USER,
                                                         max_margin=MAX_MARGIN_IMPACT_PCT), numbers,
                        fallback={"verdicts": [{"department": d, "ok": d not in over, "critique": c}
                                               for d, c in rule_verdicts.items()], "note": ""})
    llm_verdicts = {v.get("department"): v for v in out.get("verdicts", []) if isinstance(v, dict)}
    rejected = {}
    for p in proposals:
        d = p["department"]
        v = llm_verdicts.get(d, {})
        if d in over or v.get("ok") is False:
            rejected[d] = rule_verdicts[d] if d in over else (v.get("critique") or "Not worth the cost")

    # Package rule: if everything still in costs more than MAX_MARGIN_IMPACT_PCT of the monthly margin,
    # send back the most expensive action (product's plan change is the fix itself, so never product)
    in_play = [p for p in proposals if p["department"] not in rejected]
    package = sum(p["cost_per_user"] for p in in_play)
    package_pct = package / base_monthly * 100 if base_monthly else 0.0
    others = [p for p in in_play if p["department"] != "product"]
    if package_pct > MAX_MARGIN_IMPACT_PCT and others:
        worst = max(others, key=lambda p: p["cost_per_user"])
        rejected[worst["department"]] = (
            f"the package costs {package:.2f} SAR/user/month ({-package_pct:.1f}% margin), over the "
            f"-{MAX_MARGIN_IMPACT_PCT:g}% limit, and this action is the biggest part at "
            f"{worst['cost_per_user']} SAR/user; find a cheaper way to keep these customers")

    rnd = state.get("round", 0)
    if rejected and rnd < MAX_REVISE_ROUNDS:
        for d, c in rejected.items():
            await emit(state, config, "finance", "critique", f"{d.capitalize()}: {c}")
        return {"proposals": proposals, "critiques": rejected, "to_revise": list(rejected),
                "round": rnd + 1, "finance_ctx": ctx}

    # Final: drop what is still rejected, then price the package
    kept = [p for p in proposals if p["department"] not in rejected]
    cost_per_user = sum(p["cost_per_user"] for p in kept)
    margin_pct = round(-cost_per_user / base_monthly * 100, 1) if base_monthly else 0.0
    at_risk = round(affected * problem.get("switch_intent_pct", 0) / 100)
    est_kept = round(at_risk * KEEP_RATE)
    monthly_cost = round(cost_per_user * affected)
    kept_value = round(est_kept * base_monthly)
    note = (f"Margin {margin_pct:+}% ({monthly_cost} SAR/month for {affected} customers). "
            f"Keeping ~{est_kept} of {at_risk} customers who mention switching protects ~{kept_value} SAR/month "
            f"(assumes {round(KEEP_RATE * 100)}% of them stay).")
    if rejected:
        note += " Dropped: " + "; ".join(f"{d} ({c})" for d, c in rejected.items()) + "."
    if out.get("note"):
        note += " " + out["note"]
    await emit(state, config, "finance", "critique", note)
    return {"proposals": kept, "critiques": {}, "to_revise": [], "finance_ctx": ctx,
            "finance": {"affected": affected, "est_kept": est_kept, "margin_impact_pct": margin_pct, "note": note,
                        "kept": [p["department"] for p in kept]}}


def after_finance(state: MunsitState) -> list[str]:
    return state["to_revise"] or ["decide"]


# ---------- decision card, approval, notification ----------

CARD_SYSTEM = (
    "You are the coordinator. Write the decision card header for the manager from the approved "
    "proposals. Reply with JSON only: "
    '{"title": "3-6 words", "reason": "one sentence with the key numbers"}'
)

DEPARTMENT_AR = {"network": "الشبكة", "product": "المنتجات والباقات", "digital": "القنوات الرقمية",
                 "marketing": "التسويق", "care": "خدمة العملاء", "finance": "المالية", "coordinator": "المنسّق"}

# Separate call (own cache namespace "card_ar") so the department prompts, and their cached answers, stay as they are
CARD_AR_SYSTEM = (
    "You translate the actions on a Saudi telecom operator's decision card into Arabic for the manager: "
    "clear Modern Standard Arabic with a Saudi business tone, not word for word. Keep every number, "
    "percentage, data size, price and duration exactly, in Western digits; write SAR as ريال and GB as جيجا. "
    "One Arabic sentence per action, same order. "
    'Reply with JSON only: {"actions_ar": ["...", "..."]}'
)
_LETTER = re.compile(r"[^\W\d_]")
_ARABIC_LETTER = re.compile(r"[\u0600-\u06FF]")  # Arabic block


def is_arabic(text: str) -> bool:
    letters = _LETTER.findall(text or "")
    return bool(letters) and len(_ARABIC_LETTER.findall(text)) / len(letters) > 0.5


async def arabic_actions(actions: list[dict]) -> list[dict]:
    """Card actions in Arabic. Non-Arabic action texts are translated in one cached call; the
    original stays in action_en. If the translation is unusable (or a cache miss), the text stays as is."""
    todo = [a for a in actions if not is_arabic(a["action"])]
    if not todo:
        return actions
    out = await ask_llm("card_ar", CARD_AR_SYSTEM,
                        "\n".join(f"{i}. ({a['department']}) {a['action']}" for i, a in enumerate(todo, 1)),
                        fallback={"actions_ar": []})
    translated = out.get("actions_ar") if isinstance(out.get("actions_ar"), list) else []
    if len(translated) == len(todo):
        for a, text in zip(todo, translated):
            if isinstance(text, str) and is_arabic(text):
                a["action_en"], a["action"] = a["action"], text.strip()
    return actions


# Title, reason and finance note in Arabic: one more separate call (own namespace "card_text_ar"), so the
# card, finance and card_ar cache keys stay exactly as they are
CARD_TEXT_AR_SYSTEM = (
    "You translate the header of a Saudi telecom operator's decision card into Arabic for the manager: "
    "clear Modern Standard Arabic with a Saudi business tone, not word for word. Keep every number, "
    "percentage, sign, data size, price, customer count and duration exactly as written, in Western digits "
    "(1,374 stays 1,374; -3.8% stays -3.8%); do not add, drop, round or compute any number. "
    "Write SAR as ريال, GB as جيجا, MB as ميجا. Keep department names readable in Arabic. "
    'Reply with JSON only: {"title_ar": "...", "reason_ar": "...", "finance_note_ar": "..."}'
)
_NUMBER = re.compile(r"\d+(?:[.,٫٬]\d+)*")


def card_numbers(text: str) -> set[str]:
    """Numbers in a text, normalised (Eastern digits -> Western, thousands commas dropped, sign ignored)."""
    text = str(text or "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    out = set()
    for n in _NUMBER.findall(text):
        n = n.replace("٫", ".").replace("٬", ",")
        n = re.sub(r",(?=\d{3}\b)", "", n)  # 1,374 -> 1374
        out.add(n)
    return out


async def arabic_card_text(card: dict) -> dict:
    """title_ar, reason_ar, finance_note_ar for the card, in one cached call. A field is used only if it
    is Arabic and carries exactly the same numbers as the English; otherwise it falls back to the English."""
    fields = ("title", "reason", "finance_note")
    en = {f: str(card.get(f) or "") for f in fields}
    out = await ask_llm("card_text_ar", CARD_TEXT_AR_SYSTEM,
                        "\n".join(f"{f}: {en[f]}" for f in fields), fallback={})
    result = {}
    for f in fields:
        text = out.get(f"{f}_ar") if isinstance(out, dict) else None
        ok = isinstance(text, str) and (is_arabic(text) or not en[f]) and card_numbers(text) == card_numbers(en[f])
        if isinstance(text, str) and not ok:
            print(f"[agents.graph] card_text_ar: {f}_ar rejected (not Arabic or numbers differ); "
                  f"using the English", file=sys.stderr)
        result[f"{f}_ar"] = text.strip() if ok else en[f]
    return result


async def decide(state: MunsitState, config: RunnableConfig) -> dict:
    problem, fin = state["problem"], state["finance"]
    proposals = sorted((p for p in state["proposals"] if p["department"] in fin["kept"]),
                       key=lambda p: DEPARTMENTS.index(p["department"]))
    lead = next((p for p in proposals if p["department"] == "product"), proposals[0] if proposals else None)
    if lead:  # lead department first on the card
        proposals = [lead] + [p for p in proposals if p is not lead]
    fb = {"title": lead["title"] if lead else problem.get("name_en"),
          "reason": (f"{problem.get('name_en')}: {problem.get('post_count')} posts, up {problem.get('trend_pct')}%, "
                     f"{problem.get('switch_intent_pct')}% mention switching")}
    out = await ask_llm("card", CARD_SYSTEM,
                        problem_brief(problem, state["evidence"]) + "\n\nProposals:\n"
                        + "\n".join(f"- {p['department']}: {p['action']}" for p in proposals), fb)

    evidence = []
    for p in proposals:
        evidence += [i for i in p["evidence_post_ids"] if i not in evidence]
    actions = await arabic_actions([
        {"department": p["department"], "department_ar": DEPARTMENT_AR.get(p["department"], p["department"]),
         "action": p["action"], "cost_per_user": p["cost_per_user"]} for p in proposals])
    department = lead["department"] if lead else "care"
    card = {
        "id": f"d_{state['run_id']}", "problem_id": state["problem_id"],
        "department": department, "department_ar": DEPARTMENT_AR[department],
        "title": out.get("title") or fb["title"],
        "actions": actions,
        "affected_customers": fin["affected"], "est_kept": fin["est_kept"],
        "margin_impact_pct": fin["margin_impact_pct"],
        "reason": out.get("reason") or fb["reason"], "finance_note": fin["note"],
        "evidence_post_ids": evidence, "status": "waiting",
    }
    card.update(await arabic_card_text(card))  # adds title_ar, reason_ar, finance_note_ar; English kept
    await emit(state, config, "coordinator", "decision_card", "Decision card ready", card=card)
    await emit(state, config, "coordinator", "waiting_approval", "Waiting for manager approval")
    return {"card": card}


STATUS = {"approve": "approved", "modify": "modified", "reject": "rejected"}


def approval(state: MunsitState, config: RunnableConfig) -> dict:
    # Pauses the run here. resume() continues with Command(resume={"decision": ..., "note": ...}).
    # interrupt() reads the run config from a context variable that is lost on Python < 3.11;
    # setting it from the node's own config makes it work on every version.
    token = var_child_runnable_config.set(config)
    try:
        answer = interrupt(state["card"])
    finally:
        var_child_runnable_config.reset(token)
    decision = answer.get("decision") if isinstance(answer, dict) else answer
    note = answer.get("note") if isinstance(answer, dict) else None
    if decision not in STATUS:
        raise ValueError(f"decision must be approve, modify or reject, not {decision!r}")

    card = {**state["card"], "status": STATUS[decision]}
    if note:
        card["note"] = note
    suffix = f": {note}" if note else ""
    if decision == "approve":
        emit_sync(state, config, "coordinator", "approved", f"Manager approved{suffix}")
    elif decision == "reject":
        emit_sync(state, config, "coordinator", "rejected", f"Manager rejected{suffix}")
    else:
        emit_sync(state, config, "coordinator", "revise", f"Manager asked for changes{suffix}")
    return {"card": card, "decision": {"decision": decision, "note": note}}


def after_approval(state: MunsitState) -> str:
    return "notify" if state["decision"]["decision"] == "approve" else END


async def notify(state: MunsitState, config: RunnableConfig) -> dict:
    pid = state["problem_id"]
    affected = await use_tool(state, config, "coordinator", "find_affected_customers",
                              "Finding customers to notify", problem_id=pid)
    approved = [p for p in state["proposals"] if p["department"] in state["finance"]["kept"]]
    marketing = next((p for p in approved if p["department"] == "marketing"), {})
    product = next((p for p in approved if p["department"] == "product"), {})
    plan_id = product.get("plan_id")
    plan = {}
    if plan_id:
        catalog = await call_tool("finance", "get_plan_catalog")
        plan = next((p for p in catalog if p["id"] == plan_id), {})
    body = (f"باقة شهر كامل {arabic_digits(plan['validity_days'])} يوم، {arabic_digits(plan['data_gb'])} جيجا "
            f"بـ {arabic_digits(plan['price_sar'])} ريال") if plan else marketing.get("message_ar", "")
    offer = {"plan_id": plan_id, "price_sar": plan.get("price_sar")} if plan else {}
    total = affected.get("count", 0)
    result = await use_tool(state, config, "coordinator", "notify_customers",
                            f"Sending 'طلبتوا وسوّينا' to the {total:,} affected customers "
                            "(only those who agreed to be contacted receive it)",
                            customer_ids=affected.get("customer_ids", []),
                            title_ar="طلبتوا وسوّينا", body_ar=body, offer=offer)
    notified = result.get("notified", 0)  # consent applied inside notify_customers
    message = notify_message_ar(notified, total)
    await emit(state, config, "coordinator", "notified", message, notified=notified, affected_customers=total)
    # Same wording on the card (resume() returns this card to the approve endpoint and /decisions)
    return {"card": {**state["card"], "notified": notified, "notify_message_ar": message}}


def notify_message_ar(notified: int, affected: int) -> str:
    """Wording shared by the 'notified' trace event and the card. The backend reads the first
    number of this message as the notified count (backend/routes/runs.py), so keep it first."""
    return f"تم إشعار {notified:,} من {affected:,} عميل متأثر (الموافقون على التواصل)"


# ---------- graph ----------

def build_graph(checkpointer=None):
    g = StateGraph(MunsitState)
    g.add_node("coordinator", coordinator)
    for dept in DEPARTMENTS:
        g.add_node(dept, make_department(dept))
    g.add_node("finance", finance)
    g.add_node("decide", decide)
    g.add_node("approval", approval)
    g.add_node("notify", notify)

    g.add_edge(START, "coordinator")
    g.add_conditional_edges("coordinator", to_departments, DEPARTMENTS)
    for dept in DEPARTMENTS:
        g.add_edge(dept, "finance")  # finance waits for every branch of the step
    g.add_conditional_edges("finance", after_finance, DEPARTMENTS + ["decide"])
    g.add_edge("decide", "approval")
    g.add_conditional_edges("approval", after_approval, ["notify", END])
    g.add_edge("notify", END)
    return g.compile(checkpointer=checkpointer)
