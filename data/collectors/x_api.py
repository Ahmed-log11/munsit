"""X (Twitter) recent search (last 7 days) -> data/x.csv.

Test mode: ONE request (10 tweets), print only, nothing written to the CSV.
    python -m data.collectors.x_api --test --type mentions --operator stc
    python -m data.collectors.x_api --test --type brand --operator zain
    python -m data.collectors.x_api --test --type topic

Full collector: topic + brand + mentions for each operator, 100 tweets per page, follows
next_token up to --pages pages per query, merges into data/x.csv (no duplicate ids).
    python -m data.collectors.x_api --plan                  # print queries and max cost, no requests
    python -m data.collectors.x_api                         # default: stc mobily zain, 3 pages each
    python -m data.collectors.x_api --pages 1               # cheaper first run
    python -m data.collectors.x_api --operators stc zain virgin --types brand mentions

Every successful page is saved to data/raw/x/<timestamp>_<type>_<operator>[_pN].json.
A page saved TODAY for the same query/page is reused (no request, no cost); --refresh forces a call.
--max-requests caps the paid requests per run.
"""
import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

# Saudi accounts only (stc, Zain and Virgin also run Kuwait/Bahrain/UAE accounts).
# Handles WITHOUT "@". Taken from tweets in the first test run (2026-12-06): check each on x.com.
# "exclude": negative terms added to the brand and mentions queries, found from noise in test runs.
# Brand queries also exclude tweets FROM the operator's own handles (their ads and care replies).
OPERATORS = {
    "stc": {
        "handles": {"official": "stc_ksa", "care": "stccare_ksa"},
        # Quoted phrases only: bare "stc" also matches STC Pay / STC Bank / stc tv (not our target).
        "brand": '("شركة stc" OR "شبكة stc" OR "باقة stc" OR "شريحة stc" OR "نت stc" OR "عملاء stc" '
                 'OR "اس تي سي" OR "إس تي سي")',
        "exclude": '-"stc pay" -stcpay -"stc bank" -"بنك stc" -"stc tv" -مكافآت -تيمو -اليمن -الحوثي -عدن',  # STC Pay etc., Yemen politics
    },
    "mobily": {
        "handles": {"official": "Mobily", "care": "Mobily1100"},
        "brand": '("شركة موبايلي" OR "شبكة موبايلي" OR "باقة موبايلي" OR "شريحة موبايلي" OR "عملاء موبايلي")',
        "exclude": "",
    },
    "zain": {
        "handles": {"official": "ZainKSA", "care": "ZainHelpSA"},
        # Quoted phrases only: the bare word "زين" means "good".
        "brand": '("شركة زين" OR "زين السعودية" OR "شبكة زين" OR "باقة زين" OR "شريحة زين" '
                 'OR "نت زين" OR "عملاء زين" OR "خدمة عملاء زين")',
        "exclude": "-مفصولة -السداد -الخرطوم -السودان -العراق",  # charity spam, Zain Sudan/Iraq
    },
    "virgin": {
        "handles": {"official": "Virginmobileksa", "care": ""},  # official account also answers customers
        "brand": '("فيرجن موبايل" OR "virgin mobile" OR "شركة فيرجن" OR "شريحة فيرجن" OR "باقة فيرجن")',
        "exclude": "-#في_نت",                                 # their own campaign/contest
    },
}

TELECOM_WORDS = "(باقة OR صلاحية OR النت OR شبكة OR شريحة OR تجديد OR شحن)"
TOPIC_QUERY = ('("28 يوم" OR "٢٨ يوم" OR "صلاحية الباقة") (باقة OR النت OR شحن) '
               '-السيولة -التداول -الانتقالات lang:ar -is:retweet')   # stock market, football noise
MAX_QUERY_LEN = 512   # X limit for search/recent on self-serve plans
FILTERS = "lang:ar -is:retweet"
CONTEST_EXCLUDE = '-مبروك -الفوز -"تم تطبيق الشروط"'   # replies to giveaways (mentions)

API = "https://api.x.com/2/tweets/search/recent"
ROOT = Path(__file__).resolve().parent.parent          # data/
RAW = ROOT / "raw" / "x"
OUT = ROOT / "x.csv"
FIELDS = ["id", "source", "operator", "text", "rating", "date", "area"]   # posts format, docs/contract.md
DEFAULT_OPERATORS = ["stc", "mobily", "zain"]   # virgin: X results were ads/contests (0/10) in tests
STOP_STATUSES = {401, 402, 403, 429}            # no point trying the next query
KSA = timezone(timedelta(hours=3))

# Windows consoles default to cp1252 and crash on Arabic text.
sys.stdout.reconfigure(encoding="utf-8")


def build_query(qtype: str, operator: str | None) -> str:
    if qtype == "topic":
        return TOPIC_QUERY
    if not operator:
        sys.exit(f"--type {qtype} needs --operator ({', '.join(OPERATORS)})")
    op = OPERATORS[operator]
    h = {k: v.strip().lstrip("@") for k, v in op["handles"].items()}
    # Never collect the operator's own tweets (ads, care replies).
    not_from = " ".join(f"-from:{v}" for v in dict.fromkeys(h.values()) if v)
    if qtype == "brand":
        parts = [op["brand"], TELECOM_WORDS, op.get("exclude", ""), not_from, FILTERS]
        return " ".join(p for p in parts if p)
    # mentions: (@official OR @care OR to:care); with no care account, replies to the official one.
    mentions = [f"@{h[k]}" for k in ("official", "care") if h.get(k)]
    if not mentions:
        sys.exit(f"No handles for {operator}: fill OPERATORS['{operator}']['handles'] first.")
    reply_to = h.get("care") or h.get("official")
    terms = list(dict.fromkeys(mentions + [f"to:{reply_to}"]))
    parts = [f"({' OR '.join(terms)})", op.get("exclude", ""), CONTEST_EXCLUDE, not_from, FILTERS]
    return " ".join(p for p in parts if p)


def find_saved(query: str, max_results: int, page_token: str | None, today_only: bool) -> Path | None:
    """Newest saved page for exactly this query + page (+ saved today if today_only)."""
    if not RAW.exists():
        return None
    today = datetime.now(KSA).strftime("%Y%m%d")
    for path in sorted(RAW.glob("*.json"), reverse=True):
        if today_only and not path.name.startswith(today):
            continue
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if (saved.get("query") == query and saved.get("max_results", 10) == max_results
                and saved.get("pagination_token") == page_token):
            return path
    return None


def call_api(token: str, query: str, max_results: int = 10, page_token: str | None = None) -> tuple[int, dict]:
    params = {
        "query": query,
        "max_results": max_results,
        "tweet.fields": "created_at,lang,public_metrics,in_reply_to_user_id",
    }
    if page_token:
        params["next_token"] = page_token
    resp = requests.get(API, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    try:
        data = resp.json()
    except ValueError:
        data = {"raw_text": resp.text[:500]}
    if resp.status_code == 429:
        data["_rate_limit_reset"] = resp.headers.get("x-rate-limit-reset")
    return resp.status_code, data


def print_error(status: int, data: dict) -> None:
    print(f"\nAPI ERROR {status}")
    title = data.get("title") or ""
    detail = data.get("detail") or data.get("raw_text") or ""
    if title or detail:
        print(f"  {title}: {detail}")
    for e in data.get("errors", []):
        print(f"  - {e.get('title') or e.get('message')}: {e.get('detail', '')}")
    hints = {
        401: "Bearer token is wrong or missing. Check X_BEARER_TOKEN in .env.",
        402: "Payment required: the account has no credits. Add credits / check the spending limit.",
        403: "Forbidden: this plan or app has no access to search/recent, or no credits left.",
        429: f"Rate limited. Try again after {data.get('_rate_limit_reset')} (unix time).",
        400: "Bad query: check the printed query (length, quotes, operators).",
    }
    if status in hints:
        print(f"  -> {hints[status]}")


def get_token() -> str:
    load_dotenv()
    token = os.getenv("X_BEARER_TOKEN")
    if not token:
        sys.exit("X_BEARER_TOKEN is missing from .env")
    return token


class Fetcher:
    """One page = one request. Saves every page; reuses saved pages; counts paid requests."""

    def __init__(self, refresh: bool, today_only: bool, max_requests: int | None = None) -> None:
        self.refresh = refresh
        self.today_only = today_only
        self.max_requests = max_requests
        self.token: str | None = None
        self.requests = 0
        self.reused = 0
        self.tweets_read = 0   # tweets returned by paid requests (what X bills for)

    def page(self, query: str, qtype: str, operator: str | None, max_results: int,
             page_token: str | None, page_no: int) -> tuple[int, dict]:
        saved = None if self.refresh else find_saved(query, max_results, page_token, self.today_only)
        if saved:
            self.reused += 1
            print(f"    page {page_no}: reusing {saved.name} (no cost)")
            return 200, json.loads(saved.read_text(encoding="utf-8"))["response"]

        if self.max_requests is not None and self.requests >= self.max_requests:
            return -1, {"title": "max requests reached", "detail": f"--max-requests {self.max_requests}"}
        if not self.token:
            self.token = get_token()
        status, data = call_api(self.token, query, max_results, page_token)
        self.requests += 1
        if status != 200:
            return status, data

        self.tweets_read += data.get("meta", {}).get("result_count", 0)
        RAW.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(KSA).strftime("%Y%m%d_%H%M%S")
        suffix = f"_p{page_no}" if page_no > 1 else ""
        path = RAW / f"{stamp}_{qtype}_{operator or 'all'}{suffix}.json"
        path.write_text(json.dumps({"query": query, "type": qtype, "operator": operator,
                                    "max_results": max_results, "pagination_token": page_token,
                                    "fetched_at": stamp, "response": data},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"    page {page_no}: {data.get('meta', {}).get('result_count', 0)} tweets, saved {path.name}")
        return status, data


def to_row(tweet: dict, operator: str | None) -> dict:
    """posts format from docs/contract.md."""
    created = datetime.fromisoformat(tweet["created_at"].replace("Z", "+00:00"))
    return {
        "id": f"x_{tweet['id']}", "source": "x_api", "operator": operator,
        "text": tweet["text"], "rating": None,
        "date": created.astimezone(KSA).date().isoformat(), "area": None,
    }


# ---------------------------------------------------------------- test mode

def run_test(qtype: str, operator: str | None, refresh: bool) -> None:
    query = build_query(qtype, operator)
    print(f"Query ({len(query)} chars):\n  {query}\n")
    if len(query) > MAX_QUERY_LEN:
        sys.exit(f"Query is longer than {MAX_QUERY_LEN} chars: X would reject it. Shorten it first.")

    # Test mode reuses a saved 10-tweet response of any day (it is only a check).
    status, data = Fetcher(refresh, today_only=False).page(query, qtype, operator, 10, None, 1)
    if status != 200:
        print_error(status, data)
        return

    for e in data.get("errors", []):  # partial errors can come with a 200
        print(f"  warning: {e.get('title') or e.get('message')}: {e.get('detail', '')}")

    row_operator = None if qtype == "topic" else operator
    tweets = data.get("data", [])
    for t in tweets:
        row = to_row(t, row_operator)
        m = t.get("public_metrics", {})
        reply = " (reply)" if t.get("in_reply_to_user_id") else ""
        print(f"--- {row['date']} {row['id']}{reply}  likes {m.get('like_count', 0)}, "
              f"replies {m.get('reply_count', 0)}")
        print(f"    {row['text']}")
    count = data.get("meta", {}).get("result_count", len(tweets))
    print(f"\nResult count: {count}  (operator: {row_operator})")


# ---------------------------------------------------------------- full collector

def plan_queries(operators: list[str], types: list[str]) -> list[tuple[str, str | None, str]]:
    """(type, operator, query) for every query to run. Topic runs once, operator unknown."""
    jobs = []
    if "topic" in types:
        jobs.append(("topic", None, build_query("topic", None)))
    for op in operators:
        for qtype in ("brand", "mentions"):
            if qtype in types:
                jobs.append((qtype, op, build_query(qtype, op)))
    for qtype, op, q in jobs:
        if len(q) > MAX_QUERY_LEN:
            sys.exit(f"{qtype} {op}: query is {len(q)} chars (> {MAX_QUERY_LEN}). Shorten it first.")
    return jobs


def collect(jobs: list, pages: int, fetcher: Fetcher, max_results: int = 100) -> dict[str, dict]:
    """Run every query, follow next_token up to `pages` pages. Returns rows by id."""
    rows: dict[str, dict] = {}
    for qtype, op, query in jobs:
        print(f"\n[{qtype} {op or 'all'}] {query[:110]}{'...' if len(query) > 110 else ''}")
        page_token, n = None, 0
        for page_no in range(1, pages + 1):
            status, data = fetcher.page(query, qtype, op, max_results, page_token, page_no)
            if status != 200:
                print_error(status, data)
                if status in STOP_STATUSES or status == -1:
                    print("Stopping: saving what was collected so far.")
                    return rows
                break
            for t in data.get("data", []):
                row = to_row(t, None if qtype == "topic" else op)
                old = rows.get(row["id"])
                if old is None or (old["operator"] is None and row["operator"]):
                    rows[row["id"]] = row   # a known operator beats "unknown" (topic)
                n += 1
            page_token = data.get("meta", {}).get("next_token")
            if not page_token:
                break
        print(f"  -> {n} tweets")
    return rows


def merge_into_csv(new_rows: dict[str, dict]) -> tuple[int, int]:
    """Merge into data/x.csv: keep old rows (X only searches 7 days back), add new ids."""
    existing: dict[str, dict] = {}
    if OUT.exists():
        with open(OUT, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                existing[r["id"]] = r
    before = len(existing)
    for rid, row in new_rows.items():
        old = existing.get(rid)
        if old is None or (not old.get("operator") and row["operator"]):
            existing[rid] = row
    rows = sorted(existing.values(), key=lambda r: (r["date"], r["id"]))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return before, len(rows)


def print_summary(rows: dict[str, dict]) -> None:
    dates = defaultdict(list)
    for r in rows.values():
        dates[r["operator"] or "unknown (topic)"].append(r["date"])
    for op, d in sorted(dates.items()):
        print(f"  {op:16} {len(d):5}  {min(d)} -> {max(d)}")


def run_full(operators: list[str], types: list[str], pages: int, refresh: bool,
             max_requests: int, plan_only: bool) -> None:
    jobs = plan_queries(operators, types)
    print(f"{len(jobs)} queries x up to {pages} pages x 100 tweets "
          f"= at most {len(jobs) * pages} requests / {len(jobs) * pages * 100} tweets "
          f"(cap: {max_requests} requests)")
    if plan_only:
        for qtype, op, q in jobs:
            print(f"\n[{qtype} {op or 'all'}] ({len(q)} chars)\n  {q}")
        return

    fetcher = Fetcher(refresh, today_only=True, max_requests=max_requests)
    rows = collect(jobs, pages, fetcher)
    before, after = merge_into_csv(rows)

    print(f"\nThis run: {len(rows)} unique tweets")
    print_summary(rows)
    print(f"\n{OUT}: {before} -> {after} rows (+{after - before} new)")
    print(f"Paid requests: {fetcher.requests}, tweets read (billed): {fetcher.tweets_read}, "
          f"pages reused from data/raw/x: {fetcher.reused}")


def main() -> None:
    parser = argparse.ArgumentParser(description="X recent search for Saudi telecom posts.")
    parser.add_argument("--test", action="store_true", help="one request, max 10 tweets, print only")
    parser.add_argument("--type", choices=["mentions", "brand", "topic"], help="test mode: query type")
    parser.add_argument("--operator", choices=list(OPERATORS), help="test mode: needed for mentions and brand")
    parser.add_argument("--operators", nargs="+", choices=list(OPERATORS), default=DEFAULT_OPERATORS,
                        help="full run: operators (default: stc mobily zain)")
    parser.add_argument("--types", nargs="+", choices=["topic", "brand", "mentions"],
                        default=["topic", "brand", "mentions"], help="full run: query types")
    parser.add_argument("--pages", type=int, default=3, help="full run: max pages (100 tweets) per query")
    parser.add_argument("--max-requests", type=int, default=30, help="full run: cap on paid requests")
    parser.add_argument("--plan", action="store_true", help="full run: print queries and max cost only")
    parser.add_argument("--refresh", action="store_true", help="call the API even if the page is saved")
    args = parser.parse_args()

    if args.test:
        if not args.type:
            sys.exit("--test needs --type mentions|brand|topic")
        run_test(args.type, args.operator, args.refresh)
    else:
        run_full(args.operators, args.types, args.pages, args.refresh, args.max_requests, args.plan)


if __name__ == "__main__":
    main()
