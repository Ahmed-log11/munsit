"""Step 4 of docs/tasks/nlp-labeling.md: label the same 50 posts with LABEL_MODEL (Haiku) and
LLM_MODEL (Sonnet) and print them side by side, so the team can judge Haiku on Saudi dialect.

Run from the repo root:  python -m nlp.compare_models [--n 50]
Writes nlp/output/model_comparison.csv (one row per post, both label sets). Cached.
"""
import argparse
import csv
import os
import random
import sys
import textwrap
from pathlib import Path

from nlp.label_llm import POSTS, label_posts, load_posts

OUT = Path(__file__).resolve().parent / "output" / "model_comparison.csv"
FIELDS = ["is_relevant", "operator", "root_causes", "switch_intent", "sentiment", "segment"]


def short(r: dict) -> str:
    if r["label_error"]:
        return "LABEL_ERROR"
    if not r["is_relevant"]:
        return f"not relevant · {r['operator']} · {r['sentiment']}"
    return (f"{'+'.join(r['root_causes'])} · {r['operator']} · {r['sentiment']}"
            f"{' · SWITCH' if r['switch_intent'] else ''}{' · ' + r['segment'] if r['segment'] else ''}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=POSTS)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--a", default=os.getenv("LABEL_MODEL") or "claude-haiku-5-5")
    ap.add_argument("--b", default=os.getenv("LLM_MODEL") or "claude-sonnet-5-5")
    args = ap.parse_args()

    posts = load_posts(args.input)
    posts = random.Random(7).sample(posts, min(args.n, len(posts)))
    a = label_posts(posts, args.a, progress=False)
    b = label_posts(posts, args.b, progress=False)

    agree = {f: 0 for f in FIELDS}
    differ_rows = 0
    for i, (ra, rb) in enumerate(zip(a, b), 1):
        diffs = [f for f in FIELDS if (sorted(ra[f]) if f == "root_causes" else ra[f])
                 != (sorted(rb[f]) if f == "root_causes" else rb[f])]
        for f in FIELDS:
            agree[f] += f not in diffs
        differ_rows += bool(diffs)
        mark = "≠ " + ",".join(diffs) if diffs else "="
        print(f"\n{i:>2}. [{ra['id']} · {ra['source']}] {mark}")
        print(textwrap.indent(textwrap.fill(ra["text"][:400], 110), "    "))
        print(f"    {args.a:<20} {short(ra)}")
        print(f"    {args.b:<20} {short(rb)}")

    n = len(posts)
    print(f"\n=== agreement on {n} posts ({n - differ_rows} identical on every field) ===")
    for f in FIELDS:
        print(f"  {f:<14} {agree[f]}/{n}  ({agree[f] * 100 // n}%)")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:  # utf-8-sig: Excel shows Arabic
        w = csv.writer(fh)
        w.writerow(["id", "source", "text"] + [f"{m}_{f}" for m in ("a", "b") for f in FIELDS]
                   + ["model_a", "model_b"])
        for ra, rb in zip(a, b):
            w.writerow([ra["id"], ra["source"], ra["text"]] + [ra[f] for f in FIELDS]
                       + [rb[f] for f in FIELDS] + [args.a, args.b])
    print(f"\n-> {OUT}")


if __name__ == "__main__":
    main()
