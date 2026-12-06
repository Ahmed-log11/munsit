"""Step 1 of docs/tasks/nlp-labeling.md: is our root-cause list missing a big category?

Sends 300 random relevant-looking posts to the LLM WITHOUT our label list, lets it invent the
categories and assign every post to one, then prints the categories with counts and 2 examples.
Compare them by eye with ROOT_CAUSES in nlp/label_llm.py.

Run from the repo root:  python -m nlp.label_set_check [--n 300] [--model claude-sonnet-5-5]
Writes nlp/output/label_set_check.json. Cached: re-runs are free.
"""
import argparse
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

from common.llm_cache import cached
from nlp.label_llm import POSTS, ROOT_CAUSES, chat, load_posts, parse_json

OUT = Path(__file__).resolve().parent / "output" / "label_set_check.json"

# Obvious non-customer text: company replies, greetings (labeling decides properly later)
NOT_CUSTOMER = re.compile(r"^(هلا|أهلا|اهلا|مرحبا|نعتذر|نأسف|عزيزنا|عميلنا|صديقنا|نسعد|شكرا لتواصلك)")

DISCOVER = """You analyse what customers of Saudi telecom operators complain or talk about.
You get posts (Saudi Arabic dialect) from X, YouTube and app reviews.
Group them into 8-15 categories of the underlying issue the customer talks about. Invent the
categories yourself from the posts; make them specific (e.g. not "network issues" if posts clearly
split into "no signal" and "slow internet"). Include one category "not_about_telecom_service" for
posts that are not a customer talking about a service (company replies, ads, greetings, off-topic).

Reply with ONLY JSON: {"categories": [{"name": "short_snake_case", "description": "one sentence"}]}"""

ASSIGN = """Assign every post to exactly ONE of these categories (its main issue):
{categories}

Reply with one line per post, nothing else:  <post id> | <category name>"""

CHUNK = 100


def sample(posts: list[dict], n: int, seed: int = 42) -> list[dict]:
    looks_relevant = [p for p in posts
                      if len((p.get("text") or "").strip()) >= 15 and not NOT_CUSTOMER.match(p["text"].strip())]
    return random.Random(seed).sample(looks_relevant, min(n, len(looks_relevant)))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=POSTS)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--model", default=os.getenv("LLM_MODEL") or "claude-sonnet-5-5")
    args = ap.parse_args()

    posts = sample(load_posts(args.input), args.n)
    by_id = {p["id"]: p for p in posts}
    payload = json.dumps([{"id": p["id"], "text": p["text"][:600]} for p in posts], ensure_ascii=False)
    print(f"Sending {len(posts)} posts to {args.model} (no label list)...", file=sys.stderr)
    out = cached(f"label_set_check_{args.model}", DISCOVER + "\n\n" + payload,
                 lambda: parse_json(chat(args.model, DISCOVER, [("human", payload)], max_tokens=4000)))
    names = [c["name"] for c in out.get("categories", [])]
    system = ASSIGN.format(categories="\n".join(f"- {c['name']}: {c.get('description', '')}"
                                                for c in out.get("categories", [])))
    assigned = {}
    for i in range(0, len(posts), CHUNK):
        chunk = json.dumps([{"id": p["id"], "text": p["text"][:600]} for p in posts[i:i + CHUNK]],
                           ensure_ascii=False)
        lines = cached(f"label_set_assign_{args.model}", system + "\n\n" + chunk,
                       lambda: chat(args.model, system, [("human", chunk)], max_tokens=4000).splitlines())
        for line in lines:
            if "|" in line:
                pid, cat = (x.strip(" -*`") for x in line.split("|", 1))
                if pid in by_id and cat in names:
                    assigned[pid] = cat

    descriptions = {c["name"]: c.get("description", "") for c in out.get("categories", [])}
    counts = Counter(assigned.values())
    print(f"\n{len(assigned)}/{len(posts)} posts assigned, {len(counts)} categories "
          f"(our list: {', '.join(ROOT_CAUSES)})\n")
    report = []
    for name, count in counts.most_common():
        examples = [i for i, c in assigned.items() if c == name][:2]
        print(f"{name}  {count} ({count * 100 // len(assigned)}%)  - {descriptions.get(name, '')}")
        for i in examples:
            print(f"    [{i}] {by_id[i]['text'][:150]}")
        report.append({"category": name, "count": count, "description": descriptions.get(name, ""),
                       "examples": [{"id": i, "text": by_id[i]["text"]} for i in examples]})
    missing = [p["id"] for p in posts if p["id"] not in assigned]
    if missing:
        print(f"\n{len(missing)} posts not assigned by the model")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"model": args.model, "n": len(posts), "categories": report},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n-> {OUT}")


if __name__ == "__main__":
    main()
