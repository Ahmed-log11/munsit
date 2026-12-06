"""Checkpoint check: run the agent system on a problem, print the TraceEvents and the decision card,
then approve it and print what happens after approval.

Run from the repo root:  python -m agents.try_graph [problem_id] [approve|modify|reject]
"""
import asyncio
import json
import sys

from agents.run import new_run_id, resume, run_agents


def show(event: dict) -> None:
    line = {k: v for k, v in event.items() if k != "card"}
    print(json.dumps(line, ensure_ascii=False))


async def main(problem_id: str, decision: str) -> None:
    run_id = new_run_id()
    card = None
    async for event in run_agents(problem_id, run_id=run_id):
        show(event)
        card = event.get("card", card)

    print("\n--- decision card ---")
    print(json.dumps(card, ensure_ascii=False, indent=2))

    print(f"\n--- resume({run_id!r}, {decision!r}) ---")
    updated = await resume(run_id, decision, note="from try_graph")
    from agents.run import resume_events
    for event in resume_events(run_id):
        show(event)
    print(f"card status: {updated['status']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    asyncio.run(main(args[0] if args else "p_validity_28", args[1] if len(args) > 1 else "approve"))
