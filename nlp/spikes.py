"""Spike detection: rolling z-score of daily counts against the PREVIOUS days.

Generic on purpose: build_problems() calls daily_counts() + detect_spikes() per cluster.

CLI (from the repo root):  python -m nlp.spikes [--since YYYY-MM-DD]
  Daily volume of the 28-day validity problem, without needing labels:
    - X rows with query_type == 'topic' (the only X rows complete per day; brand/mentions
      rows are truncated and would fake a trend, so they are NOT counted)
    - app reviews (google_play, app_store) mentioning صلاحية / 28 يوم / ٢٨ يوم
  Prints the table and saves nlp/output/spikes_validity.csv
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
POSTS_CSV = ROOT / "data" / "posts.csv"
OUTPUT = Path(__file__).resolve().parent / "output" / "spikes_validity.csv"

REVIEW_SOURCES = {"google_play", "app_store"}
VALIDITY_PATTERN = r"صلاحي[ةه]|28 ?يوم|٢٨ ?يوم"


def daily_counts(df: pd.DataFrame, date_col: str = "date", start=None, end=None) -> pd.DataFrame:
    """Rows -> one row per calendar day: [date, count]. Days with no rows get 0.

    start/end (optional) widen or clip the range; default = first..last date in df.
    """
    dates = pd.to_datetime(df[date_col], errors="coerce").dropna().dt.normalize()
    counts = dates.value_counts()
    lo = pd.Timestamp(start) if start is not None else (counts.index.min() if len(counts) else None)
    hi = pd.Timestamp(end) if end is not None else (counts.index.max() if len(counts) else None)
    if lo is None or hi is None:
        return pd.DataFrame({"date": pd.Series(dtype="datetime64[ns]"), "count": pd.Series(dtype=int)})
    idx = pd.date_range(lo, hi, freq="D")
    out = counts.reindex(idx, fill_value=0).astype(int)
    return out.rename_axis("date").reset_index(name="count")


def detect_spikes(
    daily: pd.DataFrame,
    window: int = 7,
    min_periods: int = 4,
    z: float = 2.0,
    count_col: str = "count",
    min_std: float = 1.0,
    min_count: int = 0,
    rising_z: float = 1.5,
) -> pd.DataFrame:
    """Add baseline_mean, baseline_std, z, spike, level to a daily table (sorted by date).

    Baseline = rolling mean/std over the previous `window` days (today excluded), needs at
    least `min_periods` previous days, otherwise z is NaN and spike is False.
    std is floored at `min_std` so a flat baseline (e.g. all zeros) doesn't give z = inf.
    A day also needs at least `min_count` posts to be a spike (0 -> 2 posts is not a story).
    level: "spike" (z >= z), "rising" (z >= rising_z), else "normal"; both need min_count.
    """
    out = daily.sort_values("date").reset_index(drop=True).copy()
    prev = out[count_col].shift(1).rolling(window, min_periods=min_periods)
    out["baseline_mean"] = prev.mean()
    out["baseline_std"] = prev.std()
    std = out["baseline_std"].clip(lower=min_std)
    out["z"] = (out[count_col] - out["baseline_mean"]) / std
    enough = out[count_col] >= min_count
    out["spike"] = ((out["z"] >= z) & enough).fillna(False).astype(bool)
    rising = ((out["z"] >= rising_z) & enough).fillna(False).astype(bool)
    out["level"] = "normal"
    out.loc[rising, "level"] = "rising"
    out.loc[out["spike"], "level"] = "spike"
    return out


LEVELS = ["normal", "rising", "spike"]


def highest_level(levels) -> str:
    """Highest alert level in a sequence ("normal" if empty)."""
    return max(levels, key=LEVELS.index, default="normal")


# ---------------------------------------------------------------- CLI

def validity_rows(posts: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(X topic rows, app reviews about validity / 28 days)."""
    is_x = posts["source"].str.startswith("x_")
    x_topic = posts[is_x & (posts["query_type"] == "topic")]
    reviews = posts[
        posts["source"].isin(REVIEW_SOURCES)
        & posts["text"].str.contains(VALIDITY_PATTERN, regex=True)
    ]
    return x_topic, reviews


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Daily spikes for the 28-day validity problem")
    ap.add_argument("--since", help="first day (default: first day of X topic coverage)")
    ap.add_argument("--window", type=int, default=7)
    ap.add_argument("--min-periods", type=int, default=4)
    ap.add_argument("--z", type=float, default=2.0)
    args = ap.parse_args()

    posts = pd.read_csv(POSTS_CSV, dtype=str, keep_default_na=False)
    x_topic, reviews = validity_rows(posts)

    # Before X topic collection started, a 0 means "not collected", not "no complaints".
    start = args.since or x_topic["date"].min() or reviews["date"].min()
    end = max(d for d in (x_topic["date"].max(), reviews["date"].max()) if d)

    x_daily = daily_counts(x_topic, start=start, end=end).rename(columns={"count": "x_topic"})
    r_daily = daily_counts(reviews, start=start, end=end).rename(columns={"count": "reviews"})
    daily = x_daily.merge(r_daily, on="date")
    daily["count"] = daily["x_topic"] + daily["reviews"]

    table = detect_spikes(daily, window=args.window, min_periods=args.min_periods, z=args.z)
    table["date"] = table["date"].dt.strftime("%Y-%m-%d")
    table = table.round({"baseline_mean": 2, "baseline_std": 2, "z": 2})

    print(f"X topic rows: {len(x_topic)} | validity reviews: {len(reviews)} "
          f"(in range: {int(daily['reviews'].sum())}) | range {start} .. {end}")
    print(table.to_string(index=False))
    spikes = table[table["spike"]]
    print(f"\nspike days (z >= {args.z}): " + (", ".join(spikes["date"]) if len(spikes) else "none"))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUTPUT, index=False, encoding="utf-8")
    print(f"saved -> {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
