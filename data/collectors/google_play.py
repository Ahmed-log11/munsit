"""Google Play reviews -> data/reviews.csv.

Run (from repo root):
    python -m data.collectors.google_play --verify       # check the apps are the Saudi ones
    python -m data.collectors.google_play --count 100    # quick test
    python -m data.collectors.google_play                # full run (1000 per app)
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

from google_play_scraper import Sort, app, reviews

# Saudi apps only (stc, Zain and Virgin also have Kuwait/Bahrain/UAE apps with other ids).
APPS = {
    "stc": "com.stc",                   # mystc KSA — STC
    "mobily": "com.mobily.activity",    # Mobily App — Mobily
    "zain": "com.zainsa.b2c",           # Zain KSA — Zain SA
    "virgin": "sa.virginmobile.vm",     # Virgin Mobile KSA — COMPANY BAAD OHL AL-SAOUDIA FOR COMMUNICATIONS
}
OUT = Path(__file__).resolve().parent.parent / "reviews.csv"
FIELDS = ["id", "source", "operator", "text", "rating", "date", "area"]

# Windows consoles default to cp1252 and crash on Arabic text.
sys.stdout.reconfigure(encoding="utf-8")


def verify_apps() -> None:
    """Print title, developer and installs for each app so a human can confirm it is the Saudi one."""
    for operator, app_id in APPS.items():
        try:
            info = app(app_id, lang="ar", country="sa")
            print(f"{operator:8} {app_id:22} | {info['title']} | {info['developer']} | {info['installs']}")
        except Exception as e:
            print(f"{operator:8} {app_id:22} | ERROR: {type(e).__name__}: {e}")


def collect(count_per_app: int = 1000) -> list[dict]:
    rows = []
    for operator, app_id in APPS.items():
        try:
            result, _ = reviews(app_id, lang="ar", country="sa", sort=Sort.NEWEST, count=count_per_app)
        except Exception as e:
            print(f"[{operator}] failed: {type(e).__name__}: {e}")
            continue
        for r in result:
            if not r.get("content"):
                continue
            rows.append({
                "id": f"gp_{r['reviewId']}", "source": "google_play", "operator": operator,
                "text": r["content"], "rating": r["score"], "date": r["at"].date().isoformat(), "area": "",
            })
        print(f"[{operator}] fetched {len(result)}")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect Saudi telecom app reviews from Google Play.")
    parser.add_argument("--verify", action="store_true", help="only print app info, do not collect")
    parser.add_argument("--count", type=int, default=1000, help="reviews per app (default 1000)")
    args = parser.parse_args()

    if args.verify:
        verify_apps()
        return

    rows = collect(args.count)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nWrote {len(rows)} reviews to {OUT}")
    counts = Counter(r["operator"] for r in rows)
    for operator in APPS:
        print(f"  {operator:8} {counts.get(operator, 0)}")


if __name__ == "__main__":
    main()
