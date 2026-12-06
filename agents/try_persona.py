"""Checkpoint 4: the student persona on p_validity_28 answers the 3 demo questions (pre-warms the cache).

Run from the repo root:  python -m agents.try_persona [problem_id] [segment]
"""
import asyncio
import sys

from agents import data, persona
from agents.talk import ask_persona

DEMO_QUESTIONS = [
    "لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟",
    "متى يخلص نتك عادة؟",
    "وش أكثر شي يزعجك؟",
]


async def main(problem_id: str, segment: str) -> None:
    print("Profile (simulated operator data):")
    print("  " + persona.profile_text(persona.profile(problem_id, segment)).replace("\n", "\n  "))
    texts = {p["id"]: p for p in data.load_posts()}
    for q in DEMO_QUESTIONS:
        r = await ask_persona(problem_id, segment, q)
        print(f"\nQ: {q}\nA: {r['answer']}\npost_ids: {r['post_ids']}")
        for pid in r["post_ids"]:
            p = texts.get(pid, {})
            print(f"   [{pid} · {p.get('source')} · {p.get('date')}] {p.get('text', '')[:120]}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    asyncio.run(main(args[0] if args else "p_validity_28", args[1] if len(args) > 1 else "student"))
