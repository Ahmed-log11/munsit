"""ask_persona / ask_munsit / briefing.  STUBS with fixed answers.

Plan: personas = pgvector RAG over the segment's posts; answers must cite post IDs.
ask_munsit = question -> answer + chart spec. briefing = 3 things customers said yesterday.
All LLM calls through common.llm_cache.cached().
"""
from agents.tools import get_evidence, get_problem


async def ask_persona(problem_id: str, segment: str, question: str) -> dict:
    # TODO(AI): RAG over posts where problem_id and segment match
    ids = [p["id"] for p in get_evidence(problem_id, limit=3)]
    return {"answer": "الباقة تخلص قبل نهاية الشهر، ولو فيه باقة شهر كامل بنفس السعر ما راح أفكر أحوّل.",
            "post_ids": ids}


async def ask_munsit(question: str) -> dict:
    # TODO(AI): LLM picks the data + chart type
    p = get_problem("p_validity_28")
    return {
        "answer": "Complaints about 28-day validity rose 24% this week, led by students.",
        "chart": {"type": "line", "x": "date", "y": "count", "data": p.get("daily_counts", [])},
        "post_ids": p.get("example_post_ids", [])[:3],
    }


async def briefing() -> list[dict]:
    # TODO(AI): LLM summary over yesterday's posts
    return [
        {"title_ar": "شكاوى صلاحية ٢٨ يوم ارتفعت ٢٤٪", "title_en": "28-day validity complaints up 24%", "problem_id": "p_validity_28"},
        {"title_ar": "الطلاب يذكرون التحويل لشركة ثانية", "title_en": "Students mention switching", "problem_id": "p_validity_28"},
        {"title_ar": "تعليق التطبيق عند الدفع", "title_en": "App freezes at payment", "problem_id": "p_app_payment"},
    ]
