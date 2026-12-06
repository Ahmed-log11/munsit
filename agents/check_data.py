"""Checkpoint 1 of docs/tasks/ai-tonight.md: the tools on real data (no LLM, no Docker needed).

Run from the repo root:  python -m agents.check_data [problem_id]
"""
import json
import sys

from agents import tools


def main(problem_id: str) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    affected = tools.find_affected_customers(problem_id)
    print(f"find_affected_customers({problem_id!r}): count={affected['count']}, "
          f"c_0001 included={'c_0001' in affected['customer_ids']}")
    for seg in ("student", "driver", "visitor", "family", "other"):
        print(f"  {seg:<8} {tools.find_affected_customers(problem_id, seg)['count']}")

    problem = tools.get_problem(problem_id)
    print("\nget_problem:", json.dumps({k: v for k, v in problem.items() if k != "example_post_ids"},
                                       ensure_ascii=False))
    print(f"\nget_evidence({problem_id!r}, limit=6):")
    for p in tools.get_evidence(problem_id, limit=6):
        print(f"  [{p['id']} · {p['source']} · {p['operator']} · {p['date']}]\n    {p['text'][:160]}")
    print(f"\nget_outages(): {len(tools.get_outages())} outages, "
          + ", ".join(f"{o['area']} {o['start'][:10]}" for o in tools.get_outages()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "p_validity_28")
