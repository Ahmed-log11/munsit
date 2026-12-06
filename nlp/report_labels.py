"""Step 6 of docs/tasks/nlp-labeling.md: summary of nlp/output/labeled_posts.csv.

Run from the repo root:  python -m nlp.report_labels
Prints: relevant per source, root causes x operator, switch intent, segments,
validity_plan posts per day (X topic rows, the only complete daily series), 10 random examples.
"""
import csv
import json
import random
import sys
from collections import Counter, defaultdict

from nlp.label_llm import OPERATORS, OUTPUT, ROOT_CAUSES


def load() -> list[dict]:
    with open(OUTPUT, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["root_causes"] = json.loads(r["root_causes"] or "[]")
        for k in ("is_relevant", "switch_intent", "label_error"):
            r[k] = r[k] == "true"
    return rows


def pct(a: int, b: int) -> str:
    return f"{a * 100 / b:.1f}%" if b else "-"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = load()
    rel = [r for r in rows if r["is_relevant"]]
    errors = sum(r["label_error"] for r in rows)
    print(f"{len(rows)} posts, {len(rel)} relevant ({pct(len(rel), len(rows))}), label_error {errors}\n")

    print("Relevant per source")
    by_src = Counter(r["source"] for r in rows)
    rel_src = Counter(r["source"] for r in rel)
    for s, n in by_src.most_common():
        print(f"  {s:<12} {rel_src[s]:>5} / {n:<5} ({pct(rel_src[s], n)})")

    ops = [o for o in OPERATORS if any(r["operator"] == o for r in rel)]
    table = defaultdict(Counter)
    for r in rel:
        for c in r["root_causes"]:
            table[c][r["operator"]] += 1
    print("\nRoot causes x operator (relevant posts; a post can have several causes)")
    print(f"  {'':<17}" + "".join(f"{o:>9}" for o in ops) + f"{'total':>9}")
    for c in sorted(ROOT_CAUSES, key=lambda c: -sum(table[c].values())):
        print(f"  {c:<17}" + "".join(f"{table[c][o]:>9}" for o in ops) + f"{sum(table[c].values()):>9}")

    sw = [r for r in rel if r["switch_intent"]]
    print(f"\nSwitch intent: {len(sw)} of {len(rel)} relevant ({pct(len(sw), len(rel))})")
    for o in ops:
        n = sum(r["operator"] == o for r in rel)
        print(f"  {o:<8} {sum(r['operator'] == o for r in sw):>4} / {n:<5} ({pct(sum(r['operator'] == o for r in sw), n)})")
    print("  by root cause: " + ", ".join(
        f"{c} {pct(sum(c in r['root_causes'] for r in sw), sum(c in r['root_causes'] for r in rel))}"
        for c in ROOT_CAUSES if any(c in r["root_causes"] for r in rel)))

    print("\nSegments found: " + ", ".join(f"{s} {n}" for s, n in
                                         Counter(r["segment"] for r in rel if r["segment"]).most_common()))

    vp = [r for r in rel if "validity_plan" in r["root_causes"]]
    print(f"\nvalidity_plan: {len(vp)} posts ({pct(len(vp), len(rel))} of relevant), "
          f"switch intent {pct(sum(r['switch_intent'] for r in vp), len(vp))}, by operator "
          + ", ".join(f"{o} {n}" for o, n in Counter(r["operator"] for r in vp).most_common()))
    topic = [r for r in rows if r.get("query_type") == "topic"]
    days = Counter(r["date"] for r in topic)
    vdays = Counter(r["date"] for r in topic if r["is_relevant"] and "validity_plan" in r["root_causes"])
    print(f"validity_plan per day (X topic rows: {len(topic)})")
    for d in sorted(days):
        print(f"  {d}  {vdays[d]:>3} / {days[d]}")
    for r in random.Random(3).sample(vp, min(5, len(vp))):
        print(f"  [{r['id']} · {r['operator']}] {r['text'][:150]}")

    print("\n10 random labeled posts")
    for r in random.Random(42).sample(rows, min(10, len(rows))):
        lab = ("not relevant" if not r["is_relevant"] else "+".join(r["root_causes"])
               + (" · SWITCH" if r["switch_intent"] else "") + (f" · {r['segment']}" if r["segment"] else ""))
        print(f"  [{r['source']} · {r['operator']} · {r['sentiment']}] {lab}\n      {r['text'][:160]}")


if __name__ == "__main__":
    main()
