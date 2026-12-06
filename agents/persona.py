"""Persona building blocks for ask_persona (task 4 of docs/tasks/ai-tonight.md).

- profile(problem_id, segment): WHO the persona is, from the simulated operator data
  (share of the affected customers, typical plan, average data_runout_day, top areas).
  Post labels rarely state a segment (29 of 7,370 posts), so the profile never comes from posts.
- retrieve(problem_id, question, k): WHAT they say: the problem's real posts most relevant to the
  question. Embeddings (bge-m3): the question vector from nlp/output/query_embeddings.json (demo
  questions, no torch), else bge-m3 loaded lazily (never with LLM_CACHE_ONLY=true); post vectors from
  posts.embedding in Postgres, else nlp/output/embeddings.npy. Otherwise TF-IDF (pure Python).
  PERSONA_RETRIEVAL=tfidf forces TF-IDF (e.g. to replay answers cached on a machine without embeddings).
"""
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

from agents import data
from common import fixtures

ROOT = Path(__file__).resolve().parent.parent
EMB_NPY = ROOT / "nlp" / "output" / "embeddings.npy"
EMB_IDS = ROOT / "nlp" / "output" / "embedding_ids.csv"
QUERY_EMB = ROOT / "nlp" / "output" / "query_embeddings.json"   # python -m nlp.precompute_query_embeddings
_query_items: dict = {}
_post_vecs: dict = {}   # post id -> embedding from Postgres

SEGMENT_AR = {"student": "طالب", "driver": "كابتن توصيل", "visitor": "زائر", "family": "رب أسرة",
              "other": "عميل"}
_logged = set()


# ---------- profile (simulated operator data) ----------

def profile(problem_id: str, segment: str) -> dict:
    affected_all = data.affected_customers(problem_id)
    people = [c for c in affected_all if c["segment"] == segment]
    basis = "affected"
    if not people:  # no affected-customer definition for this problem yet: the segment overall
        people = [c for c in data.load_customers() if c["segment"] == segment]
        basis = "all customers"
    ids = {c["customer_id"] for c in people}
    runouts = [r["data_runout_day"] for r in data.load_recharges()
               if r["customer_id"] in ids and r["data_runout_day"] is not None]
    plans = {p["id"]: p for p in fixtures.plan_catalog()}
    plan_id, plan_n = Counter(c["plan"] for c in people).most_common(1)[0] if people else (None, 0)
    plan = plans.get(plan_id, {})
    areas = Counter(c["area"] for c in people).most_common(3)
    return {
        "segment": segment, "segment_ar": SEGMENT_AR.get(segment, segment), "basis": basis,
        "count": len(people),
        "share_of_affected_pct": round(len(people) * 100 / len(affected_all)) if affected_all and basis == "affected" else None,
        "typical_plan": plan.get("name"), "typical_plan_id": plan_id,
        "typical_plan_price_sar": plan.get("price_sar"), "typical_plan_days": plan.get("validity_days"),
        "typical_plan_gb": plan.get("data_gb"),
        "typical_plan_share_pct": round(plan_n * 100 / len(people)) if people else None,
        "avg_data_runout_day": round(sum(runouts) / len(runouts), 1) if runouts else None,
        "early_cycles_pct": round(sum(d <= data.EARLY_RUNOUT_MAX_DAY for d in runouts) * 100 / len(runouts))
        if runouts else None,
        "top_areas": [{"area": a, "pct": round(n * 100 / len(people))} for a, n in areas],
    }


def profile_text(p: dict) -> str:
    lines = [f"Segment: {p['segment']} ({p['segment_ar']})"]
    if p["share_of_affected_pct"] is not None:
        lines.append(f"{p['count']} affected customers like you ({p['share_of_affected_pct']}% of all affected)")
    else:
        lines.append(f"{p['count']} customers like you")
    if p["typical_plan"]:
        lines.append(f"Typical plan: {p['typical_plan']} ({p['typical_plan_gb']}GB, {p['typical_plan_days']} days, "
                     f"{p['typical_plan_price_sar']} SAR), {p['typical_plan_share_pct']}% of you")
    if p["avg_data_runout_day"] is not None:
        lines.append(f"Your data runs out on day {p['avg_data_runout_day']} of the {p['typical_plan_days'] or 28}-day "
                     f"cycle on average; {p['early_cycles_pct']}% of your cycles ran out by day "
                     f"{data.EARLY_RUNOUT_MAX_DAY}")
    if p["top_areas"]:
        lines.append("Where you live: " + ", ".join(f"{a['area']} {a['pct']}%" for a in p["top_areas"]))
    return "\n".join(lines)


# ---------- retrieval ----------

_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟـ]")
_TOKEN = re.compile(r"[\w]+", re.UNICODE)


def normalize(text: str) -> str:
    text = _AR_DIACRITICS.sub("", text or "")
    text = re.sub("[إأآٱ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return text.lower()


def _features(text: str) -> Counter:
    """Words plus character 4-grams (robust to dialect spelling and Arabic prefixes like ال / و / ب)."""
    feats = Counter()
    for w in _TOKEN.findall(normalize(text)):
        if len(w) < 2:
            continue
        feats["w:" + w] += 1
        padded = f"#{w}#"
        for i in range(max(1, len(padded) - 3)):
            feats["c:" + padded[i:i + 4]] += 1
    return feats


def _tfidf_rank(posts: list[dict], question: str) -> list[tuple[float, dict]]:
    docs = [_features(p["text"]) for p in posts]
    df = Counter(f for d in docs for f in d)
    n = len(docs)

    def vec(feats: Counter) -> dict:
        v = {f: (1 + math.log(c)) * math.log((1 + n) / (1 + df.get(f, 0))) for f, c in feats.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {f: x / norm for f, x in v.items()}

    q = vec(_features(question))
    return [(sum(q.get(f, 0) * x for f, x in vec(d).items()), p) for d, p in zip(docs, posts)]


def _precomputed_query(question: str):
    """bge-m3 vector of a demo question from nlp/output/query_embeddings.json (exact match after
    strip), or None. No torch needed."""
    if "items" not in _query_items:
        try:
            _query_items["items"] = json.loads(QUERY_EMB.read_text(encoding="utf-8")).get("items", {})
        except (OSError, ValueError):
            _query_items["items"] = {}
    return _query_items["items"].get(question.strip())


def _db_vectors(ids: list[str]) -> dict:
    """posts.embedding from Postgres (cached per post id); {} when the DB is unreachable."""
    missing = [i for i in ids if i not in _post_vecs]
    if missing and os.getenv("DATABASE_URL") and not data._db_state.get("down"):
        try:
            import psycopg
            with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as conn:
                rows = conn.execute("SELECT id, embedding::real[] FROM posts "
                                    "WHERE id = ANY(%s) AND embedding IS NOT NULL", (missing,)).fetchall()
            _post_vecs.update(rows)
        except Exception as exc:
            _log_once("db", f"post vectors not in Postgres ({type(exc).__name__}); trying embeddings.npy")
    return {i: _post_vecs[i] for i in ids if i in _post_vecs}


def _npy_vectors(ids: list[str]) -> dict:
    """Post vectors from nlp/output/embeddings.npy (laptop only; not in the deployed image)."""
    if not (EMB_NPY.exists() and EMB_IDS.exists()):
        return {}
    import csv

    import numpy as np
    with open(EMB_IDS, encoding="utf-8") as f:
        row = {r["id"]: i for i, r in enumerate(csv.DictReader(f))}
    mat = np.load(EMB_NPY)
    return {i: mat[row[i]] for i in ids if i in row}


def _log_once(key: str, message: str) -> None:
    if key not in _logged:
        _logged.add(key)
        print(f"[agents.persona] {message}", file=sys.stderr)


def _embedding_rank(posts: list[dict], question: str) -> list[tuple[float, dict]] | None:
    """Cosine ranking with bge-m3 vectors, or None (the caller then uses TF-IDF).
    Question vector: query_embeddings.json first; bge-m3 is loaded only for a question that is not
    there, and never with LLM_CACHE_ONLY=true (a new question can't have a cached answer anyway).
    Post vectors: Postgres posts.embedding first, else embeddings.npy."""
    if os.getenv("PERSONA_RETRIEVAL", "").lower() == "tfidf":
        return None
    try:
        import numpy as np

        ids = [p["id"] for p in posts]
        vecs = _db_vectors(ids) or _npy_vectors(ids)
        if not vecs:
            return None
        q = _precomputed_query(question)
        if q is None:
            if os.getenv("LLM_CACHE_ONLY", "false").lower() == "true":
                _log_once("cache_only", "question not in query_embeddings.json and LLM_CACHE_ONLY=true: "
                                        "not loading bge-m3")
                return None
            from nlp.embed import embed  # lazy: loads torch + bge-m3 on first use only
            q = embed([question])[0]
        q = np.asarray(q, dtype=np.float32)
        q /= np.linalg.norm(q) or 1.0
        ranked = []
        for p in posts:
            if p["id"] in vecs:
                v = np.asarray(vecs[p["id"]], dtype=np.float32)
                ranked.append((float(v @ q / (np.linalg.norm(v) or 1.0)), p))
        return ranked or None
    except Exception as exc:
        _log_once("emb", f"embeddings unavailable ({type(exc).__name__}); using TF-IDF")
        return None


def retrieve(problem_id: str, question: str, segment: str | None = None, k: int = 10) -> list[dict]:
    """The k posts of the problem most relevant to the question (relevant posts, text > 20 chars).
    Posts labeled with the persona's segment get a small boost."""
    posts = [p for p in data.posts_for_problem(problem_id) if len(p["text"].strip()) > 20]
    if not posts:
        return []
    ranked = _embedding_rank(posts, question)
    method = "embeddings"
    if ranked is None:
        ranked, method = _tfidf_rank(posts, question), "tfidf"
    if method not in _logged:
        _logged.add(method)
        print(f"[agents.persona] retrieval: {method}", file=sys.stderr)
    boosted = [(s + (0.05 if segment and p["segment"] == segment else 0), p) for s, p in ranked]
    boosted.sort(key=lambda sp: (sp[0], sp[1]["date"]), reverse=True)
    return [p for _, p in boosted[:k]]
