"""Merge all collected posts into data/posts.csv and clean them.

Run (from repo root):
    python -m data.build_posts

Inputs:  data/reviews.csv (google_play + app_store), data/youtube.csv, data/x.csv,
         data/raw/x/*.json (only to know which X query found each tweet)
Output:  data/posts.csv = posts format from docs/contract.md
         (id, source, operator, text, rating, date, area) + query_type + video_title

Cleaning only removes junk (duplicates, emoji-only, URLs). It does NOT drop short or old
posts: deciding what is relevant is the labeling step's job.
"""
import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent
INPUTS = [DATA / "reviews.csv", DATA / "youtube.csv", DATA / "x.csv"]
RAW_X = DATA / "raw" / "x"
OUT = DATA / "posts.csv"
FIELDS = ["id", "source", "operator", "text", "rating", "date", "area", "query_type", "video_title"]

URL = re.compile(r"https?://\S+|www\.\S+")
SPACES = re.compile(r"\s+")
LETTER = re.compile(r"[A-Za-zء-يٱ-ۓ]")   # Arabic or Latin letters
QUERY_PRIORITY = {"brand": 0, "mentions": 1, "topic": 2}

# Windows consoles default to cp1252 and crash on Arabic text.
sys.stdout.reconfigure(encoding="utf-8")


def load_rows() -> list[dict]:
    rows = []
    for path in INPUTS:
        if not path.exists():
            print(f"  (missing, skipped) {path.name}")
            continue
        with open(path, encoding="utf-8", newline="") as f:
            n = 0
            for r in csv.DictReader(f):
                rows.append({k: (r.get(k) or "") for k in FIELDS})
                n += 1
        print(f"  {path.name:12} {n:6} rows")
    return rows


def x_query_types() -> dict[str, dict[str, str]]:
    """tweet id -> {operator or "": query type}, from the saved raw X pages."""
    found: dict[str, dict[str, str]] = defaultdict(dict)
    for path in sorted(RAW_X.glob("*.json")) if RAW_X.exists() else []:
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        qtype, op = saved.get("type"), saved.get("operator") or ""
        for t in saved.get("response", {}).get("data", []):
            old = found[f"x_{t['id']}"].get(op)
            if old is None or QUERY_PRIORITY[qtype] < QUERY_PRIORITY[old]:
                found[f"x_{t['id']}"][op] = qtype
    return found


def set_query_type(rows: list[dict]) -> None:
    """X rows: the query that found the tweet for its operator (topic if operator is empty)."""
    found = x_query_types()
    missing = 0
    for r in rows:
        if r["source"] not in ("x_api", "x_sim"):
            continue
        by_op = found.get(r["id"], {})
        if not r["operator"]:
            r["query_type"] = "topic"
        elif r["operator"] in by_op:
            r["query_type"] = by_op[r["operator"]]
        elif by_op:
            r["query_type"] = min(by_op.values(), key=QUERY_PRIORITY.get)
        else:
            missing += 1
    if missing:
        print(f"  warning: {missing} X rows not found in data/raw/x/, query_type left empty")


def clean_text(text: str) -> str:
    return SPACES.sub(" ", URL.sub(" ", text)).strip()


def fix_app_store_title(rows: list[dict]) -> int:
    """'title. content' where content repeats the title -> keep it once."""
    changed = 0
    for r in rows:
        if r["source"] != "app_store" or ". " not in r["text"]:
            continue
        title, content = r["text"].split(". ", 1)
        t, c = title.strip(), content.strip()
        if t and (c == t or c.startswith(t)):
            r["text"] = c
            changed += 1
    return changed


def drop_duplicates(rows: list[dict]) -> tuple[list[dict], int, int]:
    """Duplicate ids, then the same text (ignoring URLs/spaces) from the same source. Keeps the first."""
    seen_ids, seen_texts, out = set(), set(), []
    dup_ids = dup_texts = 0
    for r in rows:
        if r["id"] in seen_ids:
            dup_ids += 1
            continue
        seen_ids.add(r["id"])
        key = (r["source"], clean_text(r["text"]))
        if key in seen_texts:
            dup_texts += 1
            continue
        seen_texts.add(key)
        out.append(r)
    return out, dup_ids, dup_texts


def main() -> None:
    print("Loading:")
    rows = load_rows()
    total = len(rows)
    set_query_type(rows)

    print(f"\nCleaning ({total} rows):")
    n = fix_app_store_title(rows)
    print(f"  1. App Store title repeated in content:  {n:6} texts shortened (no rows removed)")

    rows, dup_ids, dup_texts = drop_duplicates(rows)
    print(f"  2. duplicate ids:                        {dup_ids:6} removed")
    print(f"     same text, same source:               {dup_texts:6} removed")

    before = len(rows)
    rows = [r for r in rows if LETTER.search(URL.sub(" ", r["text"]))]   # a bare URL is not text
    print(f"  3. no Arabic/Latin letters (emoji/URL):  {before - len(rows):6} removed")

    changed = 0
    for r in rows:
        t = clean_text(r["text"])
        if t != r["text"]:
            changed += 1
            r["text"] = t
    print(f"  4. URLs/extra spaces stripped:           {changed:6} texts changed (no rows removed)")
    print(f"  -> {total} -> {len(rows)} rows")

    rows.sort(key=lambda r: (r["source"], r["date"], r["id"]))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWrote {len(rows)} rows to {OUT}")

    # ---------------------------------------------------------------- summary
    operators = sorted({r["operator"] or "(empty)" for r in rows})
    counts = Counter((r["source"], r["operator"] or "(empty)") for r in rows)
    sources = sorted({r["source"] for r in rows})
    print(f"\n{'source':12}" + "".join(f"{op:>9}" for op in operators) + f"{'total':>8}")
    for s in sources:
        line = "".join(f"{counts.get((s, op), 0):9}" for op in operators)
        print(f"{s:12}{line}{sum(counts.get((s, op), 0) for op in operators):8}")

    print("\nDate range per source:")
    for s in sources:
        d = [r["date"] for r in rows if r["source"] == s and r["date"]]
        print(f"  {s:12} {min(d)} -> {max(d)}" if d else f"  {s:12} -")

    xq = Counter(r["query_type"] or "(empty)" for r in rows if r["source"].startswith("x_"))
    if xq:
        print("\nX rows by query_type: " + ", ".join(f"{k} {v}" for k, v in sorted(xq.items())))

    print("\n5 random rows:")
    for r in random.Random(0).sample(rows, min(5, len(rows))):
        extra = r["query_type"] or (r["video_title"][:40] if r["video_title"] else "")
        print(f"  [{r['source']} | {r['operator'] or '-'} | {r['date']} | rating {r['rating'] or '-'}"
              f"{' | ' + extra if extra else ''}]\n    {r['text'][:200]}")


if __name__ == "__main__":
    main()
