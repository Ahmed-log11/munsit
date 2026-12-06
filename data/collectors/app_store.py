"""App Store reviews -> appended to data/reviews.csv (no duplicate ids).

Run (from repo root):
    python -m data.collectors.app_store --verify          # check the apps are the Saudi ones
    python -m data.collectors.app_store --search "zain"   # find an app id in the Saudi store
    python -m data.collectors.app_store --pages 2         # quick test (~100 per app)
    python -m data.collectors.app_store                   # full run (10 pages, ~500 per app)

Apple's public RSS feed gives at most 10 pages x 50 reviews per app, newest first.
"""
import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import requests

from data.collectors.google_play import FIELDS, OUT  # same file, same columns

# Saudi apps only (stc, Zain and Virgin also have Kuwait/Bahrain/UAE apps with other ids).
APPS = {
    "stc": "808807355",       # mystc KSA — STC
    "mobily": "375539359",    # Mobily - موبايلي — Etihad Etisalat Company
    "zain": "1272141660",     # Zain KSA — Mobile Telecommunications Company Saudi Arabia
    "virgin": "1439413116",   # Virgin Mobile KSA — Virgin Mobile Saudi Consortium LLC
}
RSS = "https://itunes.apple.com/sa/rss/customerreviews/page={page}/id={app_id}/sortby=mostrecent/json"
KSA = timezone(timedelta(hours=3))

# Windows consoles default to cp1252 and crash on Arabic text.
sys.stdout.reconfigure(encoding="utf-8")


def verify_apps() -> None:
    """Print trackName and sellerName for each app so a human can confirm it is the Saudi one."""
    for operator, app_id in APPS.items():
        try:
            data = requests.get("https://itunes.apple.com/lookup",
                                params={"id": app_id, "country": "sa"}, timeout=20).json()
            if not data.get("results"):
                print(f"{operator:8} {app_id:12} | NOT FOUND in the Saudi store")
                continue
            r = data["results"][0]
            print(f"{operator:8} {app_id:12} | {r['trackName']} | {r['sellerName']} | ratings: {r.get('userRatingCount')}")
        except Exception as e:
            print(f"{operator:8} {app_id:12} | ERROR: {type(e).__name__}: {e}")


def search_apps(term: str) -> None:
    """Print trackId, trackName, sellerName for apps in the Saudi store matching `term`."""
    data = requests.get("https://itunes.apple.com/search",
                        params={"term": term, "country": "sa", "entity": "software", "limit": 15},
                        timeout=20).json()
    for r in data.get("results", []):
        print(f"{r['trackId']:12} | {r['trackName']} | {r['sellerName']}")


def _to_row(entry: dict, operator: str) -> dict | None:
    if "im:rating" not in entry:  # app-info entry, not a review
        return None
    title = entry.get("title", {}).get("label", "").strip()
    content = entry.get("content", {}).get("label", "").strip()
    text = f"{title}. {content}" if title and content else (title or content)
    if not text:
        return None
    date = datetime.fromisoformat(entry["updated"]["label"]).astimezone(KSA).date().isoformat()
    return {
        "id": f"as_{entry['id']['label']}", "source": "app_store", "operator": operator,
        "text": text, "rating": int(entry["im:rating"]["label"]), "date": date, "area": "",
    }


def collect(pages: int = 10) -> list[dict]:
    rows = []
    for operator, app_id in APPS.items():
        n = 0
        for page in range(1, pages + 1):
            try:
                resp = requests.get(RSS.format(page=page, app_id=app_id), timeout=20)
                if resp.status_code != 200:
                    break
                entries = resp.json().get("feed", {}).get("entry", [])
            except Exception as e:
                print(f"[{operator}] page {page} failed: {type(e).__name__}: {e}")
                break
            if isinstance(entries, dict):  # a page with one entry comes back as a dict
                entries = [entries]
            if not entries:
                break
            for entry in entries:
                row = _to_row(entry, operator)
                if row:
                    rows.append(row)
                    n += 1
        print(f"[{operator}] fetched {n}")
    return rows


def append_to_csv(rows: list[dict]) -> int:
    """Append rows to data/reviews.csv, skipping ids already in it. Returns how many were added."""
    existing = set()
    if OUT.exists():
        with open(OUT, encoding="utf-8", newline="") as f:
            existing = {r["id"] for r in csv.DictReader(f)}
    new = []
    for r in rows:
        if r["id"] not in existing:
            existing.add(r["id"])
            new.append(r)
    write_header = not OUT.exists() or OUT.stat().st_size == 0
    with open(OUT, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerows(new)
    return len(new)


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect Saudi telecom app reviews from the App Store.")
    parser.add_argument("--verify", action="store_true", help="only print app info, do not collect")
    parser.add_argument("--search", metavar="NAME", help="search the Saudi App Store and print app ids")
    parser.add_argument("--pages", type=int, default=10, help="RSS pages per app, 50 reviews each, max 10")
    args = parser.parse_args()

    if args.verify:
        verify_apps()
        return
    if args.search:
        search_apps(args.search)
        return

    rows = collect(min(args.pages, 10))
    added = append_to_csv(rows)
    print(f"\nCollected {len(rows)} App Store reviews, added {added} new to {OUT} "
          f"({len(rows) - added} already there)")

    dates = defaultdict(list)
    for r in rows:
        dates[r["operator"]].append(r["date"])
    for operator in APPS:
        d = dates.get(operator, [])
        span = f"{min(d)} -> {max(d)}" if d else "-"
        print(f"  {operator:8} {len(d):4}  {span}")


if __name__ == "__main__":
    main()
