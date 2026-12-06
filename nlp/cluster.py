"""Cluster labeled posts into problems: BERTopic per root cause on the saved bge-m3 embeddings.

CLI (from the repo root):  python -m nlp.cluster [--no-bertopic]
Inputs : nlp/output/labeled_posts.csv (Hassan's labels) + nlp/output/embeddings.npy / embedding_ids.csv
Outputs: nlp/output/clusters.csv   one row per (post, root_cause): id, root_cause, cluster_id
         nlp/output/clusters.json  one object per cluster: size, keywords, examples, switch %,
                                   segments, daily_counts, trend_pct, spike (via nlp.spikes)
build_problems() will read clusters.json, name the clusters with the LLM and write problems.json.

- Only is_relevant posts. Multi-label posts are clustered under each of their root causes.
- Deterministic (random_state=42): the same clusters on every run, important for the demo.
- Fallback: --no-bertopic (or bertopic not installed) -> KMeans on the embeddings.
- Daily counts, spikes and trend use only sources complete per day, per root cause
  (spike_sources()); post_count uses every source.
- Clusters bigger than SPLIT_ABOVE (one giant BERTopic cluster) are re-split with KMeans.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from nlp.spikes import daily_counts, detect_spikes, highest_level

OUT_DIR = Path(__file__).resolve().parent / "output"
LABELED = OUT_DIR / "labeled_posts.csv"
EMB_NPY = OUT_DIR / "embeddings.npy"
EMB_IDS = OUT_DIR / "embedding_ids.csv"
CLUSTERS_CSV = OUT_DIR / "clusters.csv"
CLUSTERS_JSON = OUT_DIR / "clusters.json"

SEED = 42
DAYS = 30           # length of daily_counts in the output
N_EXAMPLES = 5
MIN_SPIKE_COUNT = 5  # a day needs >= 5 posts to be "rising" / "spike"
MIN_TREND_POSTS = 10  # trend_pct is null if either 7-day window has fewer posts
SPLIT_ABOVE = 600     # re-split any cluster bigger than this ...
SPLIT_K = 6           # ... into this many KMeans sub-clusters
SEGMENTS = ["student", "driver", "visitor", "family", "other"]

# Small list of Arabic function words so c-TF-IDF keywords are about the topic.
AR_STOPWORDS = """
في من على الى إلى عن مع هذا هذه ذلك التي الذي اللي او أو ثم كل ما لا لم لن ان أن إن كان كانت
انا أنا انت أنت هو هي احنا نحن هم و يا قد بس كذا عشان علشان ليش وش ايش مو مب حتى اذا إذا لو
والله الله شي شيء عندي عندكم لكم لي له لها فيه فيها منه منها كيف متى وين الحين بعد قبل جدا جداً
تم يتم صار مره مرة the to and is of in for it my i you a this not
""".split()


# ---------------------------------------------------------------- inputs

def _parse_list(v) -> list[str]:
    if isinstance(v, list):
        return v
    try:
        out = json.loads(v) if v else []
    except (TypeError, ValueError):
        out = [s.strip() for s in str(v).strip("[]").replace('"', "").split(",") if s.strip()]
    return out if isinstance(out, list) else []


def load_posts() -> pd.DataFrame:
    """Relevant labeled posts with at least one root cause; root_causes parsed to a list."""
    posts = pd.read_csv(LABELED, dtype=str, keep_default_na=False)
    posts = posts[posts["is_relevant"].str.lower() == "true"].drop_duplicates("id")
    posts["root_causes"] = posts["root_causes"].map(_parse_list)
    return posts[posts["root_causes"].map(len) > 0].reset_index(drop=True)


def load_inputs() -> tuple[pd.DataFrame, np.ndarray]:
    """Relevant labeled posts joined with their embeddings (rows aligned)."""
    if not (EMB_NPY.exists() and EMB_IDS.exists()):
        sys.exit("No embeddings yet: run  python -m nlp.embed  first.")
    posts = load_posts()

    ids = pd.read_csv(EMB_IDS, dtype=str)["id"].tolist()
    mat = np.load(EMB_NPY)
    pos = {pid: i for i, pid in enumerate(ids)}
    missing = ~posts["id"].isin(pos)
    if missing.any():
        print(f"[cluster] {missing.sum()} labeled posts have no embedding (re-run nlp.embed); skipped")
        posts = posts[~missing]
    posts = posts.reset_index(drop=True)
    return posts, mat[[pos[p] for p in posts["id"]]]


# ---------------------------------------------------------------- clustering

def _min_size(n: int) -> int:
    return int(min(60, max(8, round(n * 0.02))))


def _cluster_bertopic(texts: list[str], emb: np.ndarray, kmeans_k: int | None = None
                      ) -> tuple[np.ndarray, dict[int, list[str]]]:
    """HDBSCAN by default; kmeans_k forces exactly k clusters (used to split a giant cluster)."""
    from bertopic import BERTopic
    from hdbscan import HDBSCAN
    from sklearn.cluster import KMeans
    from sklearn.feature_extraction.text import CountVectorizer
    from umap import UMAP

    n = len(texts)
    min_size = _min_size(n)
    clusterer = (KMeans(n_clusters=kmeans_k, n_init=10, random_state=SEED) if kmeans_k else
                 HDBSCAN(min_cluster_size=min_size, metric="euclidean",
                         cluster_selection_method="eom", prediction_data=True))
    model = BERTopic(
        embedding_model=None,  # embeddings are precomputed
        umap_model=UMAP(n_neighbors=min(15, n - 1), n_components=5, min_dist=0.0,
                        metric="cosine", random_state=SEED),
        hdbscan_model=clusterer,
        vectorizer_model=CountVectorizer(stop_words=AR_STOPWORDS, ngram_range=(1, 2), min_df=2,
                                         preprocessor=_clean_for_keywords,
                                         token_pattern=r"(?u)\b\w\w+\b"),
        language="multilingual",  # "english" strips every non-Latin char before c-TF-IDF
        min_topic_size=min_size,
        calculate_probabilities=False,
    )
    topics, _ = model.fit_transform(texts, embeddings=emb)
    topics = np.asarray(topics)
    if (topics == -1).any() and (topics != -1).any():
        # give every post a cluster, so counts add up to the root-cause total
        topics = np.asarray(model.reduce_outliers(texts, list(topics), strategy="embeddings",
                                                  embeddings=emb))
    if (topics == -1).all():
        topics[:] = 0
        return topics, {0: _keywords(texts)}
    keywords = {t: [w for w, _ in (model.get_topic(t) or [])][:8] for t in set(topics)}
    return topics, keywords


def _cluster_kmeans(texts: list[str], emb: np.ndarray) -> tuple[np.ndarray, dict[int, list[str]]]:
    from sklearn.cluster import KMeans

    k = max(1, min(12, len(texts) // 150))
    topics = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit_predict(emb)
    keywords = {t: _keywords([x for x, c in zip(texts, topics) if c == t]) for t in set(topics)}
    return topics, keywords


def _clean_for_keywords(text: str) -> str:
    """Drop @handles and links so keywords describe the complaint (numbers like 28 / 5g stay)."""
    return re.sub(r"@\w+|https?://\S+", " ", text.lower())


def _keywords(texts: list[str], n: int = 8) -> list[str]:
    stop = set(AR_STOPWORDS)
    words = Counter(w for t in texts for w in re.findall(r"\w{2,}", _clean_for_keywords(t)) if w not in stop)
    return [w for w, _ in words.most_common(n)]


def _split_big(texts, emb, topics, kw):
    """HDBSCAN often makes one giant cluster (e.g. 1,944 'app' posts); re-split those with KMeans."""
    topics = topics.copy()
    next_id = int(topics.max()) + 1
    for t, size in Counter(topics.tolist()).items():
        if size <= SPLIT_ABOVE:
            continue
        sel = np.flatnonzero(topics == t)
        print(f"[cluster]   splitting a {size}-post cluster into {SPLIT_K}", flush=True)
        sub, sub_kw = _cluster_bertopic([texts[i] for i in sel], emb[sel], kmeans_k=SPLIT_K)
        del kw[t]
        for s_ in sorted(set(sub.tolist())):
            topics[sel[sub == s_]] = next_id
            kw[next_id] = sub_kw.get(s_, [])
            next_id += 1
    return topics, kw


def cluster_root_cause(texts, emb, use_bertopic=True):
    """Returns (cluster index per text, ordered by size: 0 = largest; keywords per index)."""
    if len(texts) < 20:  # too few to split
        return np.zeros(len(texts), dtype=int), {0: _keywords(texts)}
    if use_bertopic:
        try:
            topics, kw = _cluster_bertopic(texts, emb)
            topics, kw = _split_big(texts, emb, topics, kw)
        except ImportError:
            print("[cluster] bertopic/umap/hdbscan not installed -> KMeans fallback")
            use_bertopic = False
    if not use_bertopic:
        topics, kw = _cluster_kmeans(texts, emb)
    order = [t for t, _ in Counter(topics.tolist()).most_common()]
    remap = {t: i for i, t in enumerate(order)}
    return np.array([remap[t] for t in topics]), {remap[t]: kw.get(t, []) for t in order}


# ---------------------------------------------------------------- per-cluster stats

# Sources whose daily volume is complete per day, per root cause. Others would fake spikes:
# app_store only returns the latest reviews (dense from 2026-11-28, sparse before), X brand /
# mentions queries are truncated. The X topic query is complete per day but only covers
# validity / 28-day talk, so it only counts for validity_plan.
# "x_topic" = X rows with query_type == 'topic'.
SPIKE_SOURCES_DEFAULT = {"google_play"}
SPIKE_SOURCES_BY_ROOT_CAUSE = {"validity_plan": {"google_play", "x_topic"}}
# First day each source was collected. Before it, 0 means "not collected", not "no complaints",
# so daily_counts and the spike baseline start at the latest start among a problem's sources.
SOURCE_START = {"x_topic": pd.Timestamp("2026-11-29")}


def spike_sources(root_cause: str) -> set[str]:
    return SPIKE_SOURCES_BY_ROOT_CAUSE.get(root_cause, SPIKE_SOURCES_DEFAULT)


def countable(df: pd.DataFrame, sources) -> pd.DataFrame:
    """Rows usable for daily volume. X counts only as 'x_topic' (brand/mentions are truncated)."""
    key = df["source"].where(~df["source"].str.startswith("x_"),
                             np.where(df["query_type"] == "topic", "x_topic", "x_truncated"))
    key = key.where(df["source"] != "x_sim", "x_sim")
    return df[key.isin(set(sources))]


def volume_stats(members: pd.DataFrame, root_cause: str, end: pd.Timestamp
                 ) -> tuple[dict, pd.DataFrame]:
    """daily_counts / trend_pct / level / spike for a set of posts. Also returns the daily table."""
    sources = spike_sources(root_cause)
    first = end - pd.Timedelta(days=DAYS - 1)
    start = max([first - pd.Timedelta(days=7)]  # +7 days so the first shown day has a baseline
                + [SOURCE_START[s] for s in sources if s in SOURCE_START])
    daily = daily_counts(countable(members, sources), start=start, end=end)
    table = detect_spikes(daily, min_count=MIN_SPIKE_COUNT).tail(DAYS).reset_index(drop=True)
    last7, prev7 = int(table["count"].tail(7).sum()), int(table["count"].iloc[-14:-7].sum())
    recent = table.tail(7)
    level = highest_level(recent["level"])
    return {
        "daily_counts": [{"date": d.strftime("%Y-%m-%d"), "count": int(c)}
                         for d, c in zip(table["date"], table["count"])],
        "volume_sources": sorted(spike_sources(root_cause)),
        "trend_pct": (round(100 * (last7 - prev7) / prev7, 1)
                      if min(last7, prev7) >= MIN_TREND_POSTS else None),
        "max_z_7d": None if recent["z"].isna().all() else round(float(recent["z"].max()), 2),
        "level": level,
        "spike": level == "spike",
    }, table


def segment_shares(members: pd.DataFrame) -> dict:
    seg = members["segment"][members["segment"].isin(SEGMENTS)]
    return {s: round(c / len(seg), 2) for s, c in seg.value_counts().items()} if len(seg) else {}


def switch_pct(members: pd.DataFrame) -> float:
    return round(100 * (members["switch_intent"].str.lower() == "true").mean(), 1) if len(members) else 0.0


def cluster_stats(members: pd.DataFrame, emb: np.ndarray, root_cause: str, end: pd.Timestamp) -> dict:
    centroid = emb.mean(axis=0)
    nearest = np.argsort(-(emb @ centroid))[:N_EXAMPLES]
    volume, _ = volume_stats(members, root_cause, end)
    return {
        "post_count": int(len(members)),
        "example_post_ids": members["id"].iloc[nearest].tolist(),
        "switch_intent_pct": switch_pct(members),
        "segments": segment_shares(members),
        "operators": members["operator"].replace("", "unknown").value_counts().to_dict(),
        **volume,
    }


# ---------------------------------------------------------------- main

def run(use_bertopic: bool = True) -> list[dict]:
    posts, emb = load_inputs()
    end = pd.to_datetime(posts["date"], errors="coerce").max()
    exploded = posts.assign(root_cause=posts["root_causes"]).explode("root_cause")

    assignments, clusters = [], []
    for rc, group in exploded.groupby("root_cause", sort=False):
        idx = group.index.to_numpy()
        texts = group["text"].tolist()
        print(f"[cluster] {rc}: {len(texts)} posts ...", flush=True)
        labels, keywords = cluster_root_cause(texts, emb[idx], use_bertopic)
        for k in sorted(set(labels)):
            cid = f"{rc}_{k}"
            sel = labels == k
            members = posts.loc[idx[sel]]
            assignments += [(pid, rc, cid) for pid in members["id"]]
            clusters.append({"cluster_id": cid, "root_cause": rc, "keywords": keywords.get(k, []),
                             **cluster_stats(members, emb[idx[sel]], rc, end)})

    clusters.sort(key=lambda c: (c["root_cause"], -c["post_count"]))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(assignments, columns=["id", "root_cause", "cluster_id"]).to_csv(
        CLUSTERS_CSV, index=False, encoding="utf-8")
    CLUSTERS_JSON.write_text(json.dumps(clusters, ensure_ascii=False, indent=2), encoding="utf-8")
    _print_summary(clusters, posts)
    return clusters


def _print_summary(clusters, posts):
    text_by_id = dict(zip(posts["id"], posts["text"]))
    print(f"\n{'cluster':<22}{'posts':>6}{'switch%':>8}{'trend%':>8}{'z7d':>7}  {'level':<7} keywords")
    for c in clusters:
        trend = "-" if c["trend_pct"] is None else f"{c['trend_pct']:.0f}"
        z = "-" if c["max_z_7d"] is None else f"{c['max_z_7d']:.1f}"
        print(f"{c['cluster_id']:<22}{c['post_count']:>6}{c['switch_intent_pct']:>8.0f}{trend:>8}{z:>7}"
              f"  {c['level']:<7} {' · '.join(c['keywords'][:5])}")
    for c in (c for c in clusters if c["root_cause"] == "validity_plan"):
        print(f"\n[{c['cluster_id']}] examples:")
        for pid in c["example_post_ids"][:3]:
            print(f"   {pid:<16} {str(text_by_id.get(pid, '')).replace(chr(10), ' ')[:110]}")
    print(f"\nsaved -> {CLUSTERS_CSV.name}, {CLUSTERS_JSON.name} ({len(clusters)} clusters)")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Cluster labeled posts per root cause")
    ap.add_argument("--no-bertopic", action="store_true", help="KMeans fallback")
    run(use_bertopic=not ap.parse_args().no_bertopic)


if __name__ == "__main__":
    main()
