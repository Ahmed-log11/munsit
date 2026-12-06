"""YouTube comments about the Saudi operators -> data/youtube.csv.

Two ways to pick videos:
  - channels (default): the operators' official channels, only videos whose title is about
    offers/services (TOPIC_WORDS), newest first.
  - --search: also search all of YouTube (SEARCHES) for recent Saudi videos about each operator
    (reviews, complaints), which usually carry more complaint comments than the operators' ads.

Run (from repo root):
    python -m data.collectors.youtube --find "@stc"           # look up one channel (1 unit)
    python -m data.collectors.youtube --verify                # look up every channel in CHANNELS
    python -m data.collectors.youtube --videos 5 --max-comments 100   # quick test
    python -m data.collectors.youtube                         # full run: channels only
    python -m data.collectors.youtube --all-topics            # channels, no title filter
    python -m data.collectors.youtube --search                # channels + search (100 units per query)
    python -m data.collectors.youtube --refresh               # ignore the cache, fetch again
    python -m data.collectors.youtube --refilter              # re-apply keep_video() to youtube.csv, 0 units

Quota (YouTube Data API v3, 10,000 units/day): channels.list, playlistItems.list and
commentThreads.list cost 1 unit per call; search.list costs 100 (at most MAX_SEARCHES per run).
Every raw response is cached in data/raw/youtube/, so a re-run the same day costs ~0 units.
"""
import argparse
import csv
import hashlib
import html
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

# Saudi channels only (stc, Zain and Virgin also run Kuwait/Bahrain/UAE channels).
# A value is a channel id ("UC...") or a handle ("@..."). Confirmed with --verify (country SA).
CHANNELS = {
    "stc": "UCxVfCqwkNJZ-T5nGYl6ZJHg",      # @stc — stc, SA, 759K subs (@stc_ksa is an empty channel)
    "mobily": "UCOYX2-hHsEOn6dbTg9mb9lA",   # @mobily — Mobily, SA, 531K subs
    "zain": "UCur1wvE5t_L-tM3b6Si8bSQ",     # @zainksa — ZainKSA, SA, 176K subs
    "virgin": "UCJwCypwuY9eaqlAMVNgUJpg",   # @virginmobileksa — Virgin Mobile KSA, SA, 12.4K subs
}

# A channel video is kept only if its title contains one of these (after normalizing أ/إ/آ→ا, ة→ه).
TOPIC_WORDS = [
    "باقه", "باقات", "عرض", "عروض", "انترنت", "نت", "بيانات", "داتا", "شريحه", "شرائح",
    "esim", "5g", "سعر", "اسعار", "مسبقه الدفع", "مفوتر", "تجديد", "تعبئه", "شحن", "سوا", "جيجا",
]

# Video-level filter (keep_video): a video is kept if it is on the operator's official channel,
# OR its title names the operator AND contains a telecom word. Matching is after normalize().
OPERATOR_NAMES = {
    "stc": ["stc", "اس تي سي", "الاتصالات السعوديه"],
    "mobily": ["mobily", "موبايلي"],
    "zain": ["zain", "زين"],
    "virgin": ["virgin", "فيرجن"],
}
TELECOM_WORDS = [
    "باقه", "باقات", "عرض", "عروض", "انترنت", "شبكه", "شريحه", "شرائح", "5g",
    "راوتر", "فاتوره", "فواتير", "مسبقه الدفع", "تجديد",
]

# --search queries -> the operator their comments are filed under.
SEARCHES = {
    "باقات stc": "stc",
    "مشاكل stc": "stc",
    "stc انترنت": "stc",
    "باقات موبايلي": "mobily",
    "مشاكل موبايلي": "mobily",
    "موبايلي انترنت": "mobily",
    "باقات زين": "zain",
    "مشاكل زين": "zain",
    "زين انترنت": "zain",
    "فيرجن موبايل السعودية": "virgin",
    "باقات فيرجن موبايل": "virgin",
}
MAX_SEARCHES = 20          # 100 units each -> at most 2,000 units per run
SEARCH_DAYS = 90
SEARCH_RESULTS = 10        # top videos per query

ROOT = Path(__file__).resolve().parent.parent          # data/
OUT = ROOT / "youtube.csv"
CACHE = ROOT / "raw" / "youtube"
FIELDS = ["id", "source", "operator", "text", "rating", "date", "area", "video_id", "video_title"]
API = "https://www.googleapis.com/youtube/v3/"
KSA = timezone(timedelta(hours=3))
ARABIC = re.compile(r"[ء-ي]")
COST = {"search": 100}     # every other endpoint costs 1 unit

# Windows consoles default to cp1252 and crash on Arabic text.
sys.stdout.reconfigure(encoding="utf-8")


class QuotaExceeded(Exception):
    pass


class YouTube:
    """Tiny Data API client: every response is cached on disk, every real call is counted."""

    def __init__(self, key: str, refresh: bool = False) -> None:
        self.key = key
        self.refresh = refresh
        self.units = 0
        self.cached = 0
        self.searches = 0
        CACHE.mkdir(parents=True, exist_ok=True)

    def get(self, endpoint: str, **params) -> dict:
        # The cache file name never contains the API key.
        name = json.dumps([endpoint, sorted(params.items())], ensure_ascii=False)
        path = CACHE / f"{endpoint}_{hashlib.sha1(name.encode()).hexdigest()[:16]}.json"
        if path.exists() and not self.refresh:
            self.cached += 1
            return json.loads(path.read_text(encoding="utf-8"))

        resp = requests.get(API + endpoint, params={**params, "key": self.key}, timeout=30)
        self.units += COST.get(endpoint, 1)
        if endpoint == "search":
            self.searches += 1
        data = resp.json()
        if resp.status_code != 200:
            reasons = [e.get("reason") for e in data.get("error", {}).get("errors", [])]
            if "quotaExceeded" in reasons or "dailyLimitExceeded" in reasons:
                raise QuotaExceeded(data["error"].get("message", "quota exceeded"))
            # Errors (comments disabled, video removed) are not cached.
            raise RuntimeError(f"{resp.status_code} {reasons or data.get('error', {}).get('message')}")
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    def channel(self, ref: str, parts: str = "snippet,statistics,contentDetails") -> dict | None:
        """Look up a channel by id ("UC...") or handle ("@name" or "name")."""
        by = {"id": ref} if ref.startswith("UC") else {"forHandle": ref if ref.startswith("@") else "@" + ref}
        items = self.get("channels", part=parts, **by).get("items", [])
        return items[0] if items else None


def print_channel(label: str, ch: dict | None) -> None:
    if not ch:
        print(f"{label:16} | NOT FOUND")
        return
    sn, st = ch["snippet"], ch.get("statistics", {})
    subs = "hidden" if st.get("hiddenSubscriberCount") else st.get("subscriberCount", "?")
    print(f"{label:16} | {ch['id']} | {sn['title']} | {sn.get('customUrl', '')} | "
          f"country: {sn.get('country', '-')} | subscribers: {subs} | videos: {st.get('videoCount', '?')}")


def normalize(text: str) -> str:
    text = re.sub("[أإآ]", "ا", text.lower())
    return text.replace("ة", "ه").replace("ى", "ي")


def on_topic(title: str) -> bool:
    t = normalize(title)
    # Short words ("نت", "5g") must be whole words, so "نت" doesn't match "انتظار".
    # Longer words match anywhere, so "باقه" also matches "الباقه".
    for w in TOPIC_WORDS:
        if len(w) <= 2:
            if re.search(rf"(^|[^\w]){re.escape(w)}($|[^\w])", t):
                return True
        elif w in t:
            return True
    return False


def names_operator(title: str, operator: str) -> bool:
    t = normalize(title)
    for name in OPERATOR_NAMES[operator]:
        n = normalize(name)
        if n.isascii():
            if n in t:  # "stc" also matches "mystc"
                return True
        # Arabic: whole word, optionally with و/ب/ل/ف in front ("لزين"), so "زين" doesn't match "تزيين".
        elif re.search(rf"(?<!\w)[وبلف]?{re.escape(n)}(?!\w)", t):
            return True
    return False


def has_telecom_word(title: str) -> bool:
    t = normalize(title)
    return any(normalize(w) in t for w in TELECOM_WORDS)


def keep_video(operator: str, channel_id: str | None, title: str) -> bool:
    """Official channel of this operator, or title names the operator AND has a telecom word."""
    if channel_id and channel_id == CHANNELS.get(operator):
        return True
    return names_operator(title, operator) and has_telecom_word(title)


def channel_videos(yt: YouTube, uploads: str, n: int, max_scan: int, topic_only: bool) -> tuple[list, int]:
    """(video_id, title) of the newest n uploads (on-topic only if topic_only), and how many were scanned."""
    videos, token, scanned = [], None, 0
    while len(videos) < n and scanned < max_scan:
        params = {"part": "snippet,contentDetails", "playlistId": uploads, "maxResults": 50}
        if token:
            params["pageToken"] = token
        data = yt.get("playlistItems", **params)
        for it in data.get("items", []):
            scanned += 1
            title = it["snippet"]["title"]
            if not topic_only or on_topic(title):
                videos.append((it["contentDetails"]["videoId"], title))
        token = data.get("nextPageToken")
        if not token:
            break
    return videos[:n], scanned


def search_videos(yt: YouTube, query: str) -> list[tuple[str, str, str, str]]:
    """(video_id, title, channel id, channel title) of the top Saudi videos for `query` in the last SEARCH_DAYS."""
    # Rounded to the day so re-runs on the same day hit the cache.
    since = (datetime.now(timezone.utc).date() - timedelta(days=SEARCH_DAYS)).isoformat() + "T00:00:00Z"
    data = yt.get("search", part="snippet", q=query, type="video", regionCode="SA",
                  relevanceLanguage="ar", publishedAfter=since, maxResults=SEARCH_RESULTS,
                  order="relevance")
    return [(it["id"]["videoId"], html.unescape(it["snippet"]["title"]),
             it["snippet"]["channelId"], html.unescape(it["snippet"]["channelTitle"]))
            for it in data.get("items", []) if it["id"].get("videoId")]


def video_comments(yt: YouTube, video_id: str, limit: int) -> list[dict]:
    """Top-level comments of one video, newest first, up to `limit`."""
    out, token = [], None
    while len(out) < limit:
        params = {"part": "snippet", "videoId": video_id, "maxResults": 100,
                  "order": "time", "textFormat": "plainText"}
        if token:
            params["pageToken"] = token
        data = yt.get("commentThreads", **params)
        out += [t["snippet"]["topLevelComment"] for t in data.get("items", [])]
        token = data.get("nextPageToken")
        if not token:
            break
    return out[:limit]


def to_row(comment: dict, operator: str, video_id: str, video_title: str) -> dict | None:
    sn = comment["snippet"]
    text = (sn.get("textOriginal") or sn.get("textDisplay") or "").strip()
    if not ARABIC.search(text):
        return None
    date = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00")).astimezone(KSA).date().isoformat()
    return {
        "id": f"yt_{comment['id']}", "source": "youtube", "operator": operator,
        "text": text, "rating": "", "date": date, "area": "",
        "video_id": video_id, "video_title": video_title,
    }


class Collector:
    def __init__(self, yt: YouTube, max_comments: int) -> None:
        self.yt = yt
        self.max_comments = max_comments
        self.rows: list[dict] = []
        self.seen_comments: set[str] = set()
        self.seen_videos: set[str] = set()
        self.stats = defaultdict(lambda: {"videos": 0, "comments": 0, "arabic": 0, "dropped": 0})

    def add_video(self, operator: str, video_id: str, title: str, label: str, channel_id: str | None) -> None:
        if video_id in self.seen_videos:
            return
        self.seen_videos.add(video_id)
        if not keep_video(operator, channel_id, title):  # checked before fetching comments: no quota spent
            self.stats[label]["dropped"] += 1
            return
        try:
            comments = video_comments(self.yt, video_id, self.max_comments)
        except RuntimeError as e:  # comments disabled, private video...
            print(f"  [{label}] {video_id} skipped: {e}")
            return
        s = self.stats[label]
        s["videos"] += 1
        s["comments"] += len(comments)
        for c in comments:
            row = to_row(c, operator, video_id, title)
            if row and row["id"] not in self.seen_comments:
                self.seen_comments.add(row["id"])
                self.rows.append(row)
                s["arabic"] += 1

    def channels(self, n_videos: int, max_scan: int, topic_only: bool) -> None:
        for operator, ref in CHANNELS.items():
            ch = self.yt.channel(ref, parts="snippet,contentDetails")
            if not ch:
                print(f"[{operator}] channel {ref} NOT FOUND, skipped")
                continue
            sn = ch["snippet"]
            print(f"[{operator}] channel {ch['id']} | {sn['title']} | {sn.get('customUrl', '')} "
                  f"| country: {sn.get('country', '-')}")
            uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
            videos, scanned = channel_videos(self.yt, uploads, n_videos, max_scan, topic_only)
            print(f"  scanned {scanned} uploads, {len(videos)} {'on-topic ' if topic_only else ''}videos picked")
            for video_id, title in videos:
                self.add_video(operator, video_id, title, operator, ch["id"])
            s = self.stats[operator]
            print(f"  {s['videos']} videos with comments, {s['comments']} comments, {s['arabic']} Arabic")

    def search(self, queries: dict[str, str]) -> None:
        for query, operator in list(queries.items())[:MAX_SEARCHES]:
            label = f"search:{operator}"
            before = self.stats[label]["arabic"]
            results = search_videos(self.yt, query)
            print(f"[search] \"{query}\" -> {operator}: {len(results)} videos")
            dropped_before = self.stats[label]["dropped"]
            for video_id, title, channel_id, _channel in results:
                self.add_video(operator, video_id, title, label, channel_id)
            print(f"  +{self.stats[label]['arabic'] - before} Arabic comments, "
                  f"{self.stats[label]['dropped'] - dropped_before} videos dropped by the filter")


def cached_video_channels() -> dict[str, str]:
    """video_id -> channel id, read from cached playlistItems/search responses (no API calls)."""
    owner = {}
    for path in list(CACHE.glob("playlistItems_*.json")) + list(CACHE.glob("search_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for it in data.get("items", []):
            sn = it.get("snippet", {})
            vid = it.get("contentDetails", {}).get("videoId") or it.get("id", {}).get("videoId")
            if vid and sn.get("channelId"):
                owner[vid] = sn["channelId"]
    return owner


def refilter() -> None:
    """Apply keep_video() to the existing data/youtube.csv by video_title. No API calls."""
    if not OUT.exists():
        sys.exit(f"{OUT} not found")
    with open(OUT, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    owner = cached_video_channels()

    kept, before, after = [], defaultdict(int), defaultdict(int)
    dropped_videos = defaultdict(set)
    for r in rows:
        before[r["operator"]] += 1
        if keep_video(r["operator"], owner.get(r["video_id"]), r["video_title"]):
            kept.append(r)
            after[r["operator"]] += 1
        else:
            dropped_videos[r["operator"]].add(r["video_title"])

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(kept)

    print(f"Re-filtered {OUT}: {len(rows)} -> {len(kept)} comments "
          f"(channel known from cache for {sum(r['video_id'] in owner for r in rows)} of {len(rows)})")
    for operator in CHANNELS:
        print(f"  {operator:8} {before[operator]:5} -> {after[operator]:5}  "
              f"({len(dropped_videos[operator])} videos dropped)")
    for operator, titles in dropped_videos.items():
        for t in sorted(titles)[:5]:
            print(f"    dropped [{operator}] {t[:80]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect Arabic comments about Saudi operators from YouTube.")
    parser.add_argument("--find", metavar="HANDLE_OR_ID", help='look up one channel, e.g. "@stc" (1 unit)')
    parser.add_argument("--verify", action="store_true", help="look up every channel in CHANNELS")
    parser.add_argument("--videos", type=int, default=30, help="on-topic videos per channel")
    parser.add_argument("--scan", type=int, default=500, help="max uploads scanned per channel (50 per unit)")
    parser.add_argument("--all-topics", action="store_true", help="no title filter on channel videos")
    parser.add_argument("--search", action="store_true",
                        help=f"also search YouTube (100 units per query, max {MAX_SEARCHES} queries)")
    parser.add_argument("--max-comments", type=int, default=300, help="top-level comments per video")
    parser.add_argument("--refresh", action="store_true", help="ignore the cache and call the API again")
    parser.add_argument("--refilter", action="store_true",
                        help="apply the video filter to the existing youtube.csv (no API calls, no key needed)")
    args = parser.parse_args()

    if args.refilter:
        refilter()
        return

    load_dotenv()
    key = os.getenv("YOUTUBE_API_KEY")
    if not key:
        sys.exit("YOUTUBE_API_KEY is missing from .env")
    yt = YouTube(key, refresh=args.refresh)

    try:
        if args.find:
            print_channel(args.find, yt.channel(args.find))
            return
        if args.verify:
            for operator, ref in CHANNELS.items():
                print_channel(f"{operator} {ref}", yt.channel(ref))
            return

        col = Collector(yt, args.max_comments)
        try:
            col.channels(args.videos, args.scan, topic_only=not args.all_topics)
            if args.search:
                col.search(SEARCHES)
        except QuotaExceeded as e:
            print(f"\nQUOTA EXCEEDED: {e}\nSaving what was collected. Re-run tomorrow: cached calls cost 0.")

        rows = sorted(col.rows, key=lambda r: (r["operator"], r["date"]))
        with open(OUT, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)

        print(f"\nWrote {len(rows)} Arabic comments to {OUT}")
        print("  by where the videos came from:")
        for label, s in col.stats.items():
            print(f"    {label:16} {s['arabic']:5} Arabic / {s['comments']:5} total, {s['videos']:3} videos, "
                  f"{s['dropped']:3} dropped")
        print("  by operator:")
        dates = defaultdict(list)
        for r in rows:
            dates[r["operator"]].append(r["date"])
        for operator in CHANNELS:
            d = dates.get(operator, [])
            span = f"{min(d)} -> {max(d)}" if d else "-"
            print(f"    {operator:8} {len(d):5}  {span}")
    except QuotaExceeded as e:
        print(f"QUOTA EXCEEDED: {e}")
    finally:
        print(f"\nQuota units used: {yt.units}  (search calls: {yt.searches} x 100; "
              f"cached calls: {yt.cached}, cost 0)")


if __name__ == "__main__":
    main()
