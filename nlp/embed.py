"""embed(texts) -> 1024-dim vectors with BAAI/bge-m3 (sentence-transformers, runs locally).

CLI (from the repo root):  python -m nlp.embed
  1. embeds every post in data/posts.csv that is not embedded yet
     -> nlp/output/embeddings.npy + nlp/output/embedding_ids.csv (same row order)
  2. writes posts.embedding in Postgres (only rows where it is still NULL)
  3. sanity check: 5 nearest posts for 3 sample posts about "28 يوم"
Re-running is instant: ids already in embedding_ids.csv are skipped.
"""
import os
import sys
from functools import lru_cache
from pathlib import Path

DIM = 1024
MODEL_NAME = "BAAI/bge-m3"
BATCH_SIZE = 32
MAX_SEQ_LENGTH = 512  # posts are short; bge-m3's default 8192 only wastes memory on CPU

ROOT = Path(__file__).resolve().parents[1]
POSTS_CSV = ROOT / "data" / "posts.csv"
OUT_DIR = Path(__file__).resolve().parent / "output"
EMB_NPY = OUT_DIR / "embeddings.npy"
EMB_IDS = OUT_DIR / "embedding_ids.csv"
DB_BATCH = 500


@lru_cache(maxsize=1)
def _model():
    """Load bge-m3 once per process (first call downloads ~2.3 GB to the HF cache)."""
    import torch
    from sentence_transformers import SentenceTransformer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[embed] loading {MODEL_NAME} on {device}", file=sys.stderr)
    model = SentenceTransformer(MODEL_NAME, device=device)
    model.max_seq_length = MAX_SEQ_LENGTH
    return model


def embed(texts: list[str]) -> list[list[float]]:
    """Contract: 1024-dim, L2-normalised (so dot product == cosine similarity)."""
    if not texts:
        return []
    vecs = _model().encode(
        [t or "" for t in texts],
        batch_size=BATCH_SIZE,
        normalize_embeddings=True,
        show_progress_bar=True,
        convert_to_numpy=True,
    )
    return vecs.tolist()


# ---------------------------------------------------------------- CLI helpers

def _load_cache():
    """Return (ids, matrix) already on disk, or ([], None)."""
    import numpy as np
    import pandas as pd

    if not (EMB_NPY.exists() and EMB_IDS.exists()):
        return [], None
    ids = pd.read_csv(EMB_IDS, dtype=str)["id"].tolist()
    mat = np.load(EMB_NPY)
    if len(ids) != len(mat):
        print("[embed] cache files disagree in length -> re-embedding everything")
        return [], None
    return ids, mat


def _save_cache(ids, mat):
    import numpy as np
    import pandas as pd

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    np.save(EMB_NPY, mat.astype(np.float32))
    pd.DataFrame({"id": ids}).to_csv(EMB_IDS, index=False, encoding="utf-8")


def _write_db(ids, mat):
    """Fill posts.embedding where it is NULL. Skips (with a warning) if Postgres is unreachable."""
    import psycopg
    from pgvector.psycopg import register_vector

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    dsn = os.getenv("DATABASE_URL", "postgresql://munsit:munsit@localhost:5432/munsit")

    try:
        conn = psycopg.connect(dsn)
    except psycopg.OperationalError as e:
        print(f"[embed] Postgres not reachable, skipped DB write ({e.__class__.__name__}). "
              "Files are saved; re-run once the DB is up.")
        return
    with conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM posts WHERE embedding IS NULL")
            missing = {r[0] for r in cur.fetchall()}
            pos = {pid: i for i, pid in enumerate(ids)}
            todo = [pid for pid in missing if pid in pos]
            for i in range(0, len(todo), DB_BATCH):
                chunk = todo[i : i + DB_BATCH]
                cur.executemany(
                    "UPDATE posts SET embedding = %s WHERE id = %s",
                    [(mat[pos[pid]], pid) for pid in chunk],
                )
            conn.commit()
            cur.execute("SELECT count(*), count(embedding) FROM posts")
            total, done = cur.fetchone()
    print(f"[embed] DB: updated {len(todo)} rows; {done}/{total} posts now have an embedding"
          + ("" if not missing - set(pos) else
             f" ({len(missing - set(pos))} DB posts are not in posts.csv, e.g. fixture samples)"))


def _sanity_check(posts, ids, mat, k=5, n_queries=3):
    import numpy as np

    text_by_id = dict(zip(posts["id"], posts["text"]))
    source_by_id = dict(zip(posts["id"], posts["source"]))
    hits = posts[posts["text"].str.contains(r"28 ?يوم|٢٨ ?يوم", regex=True)]
    if hits.empty:
        print("[sanity] no post mentions 28 يوم")
        return
    # spread the 3 samples across sources so it's not three retweets of the same tweet
    sample = hits.drop_duplicates("text").groupby("source").head(1).head(n_queries)
    if len(sample) < n_queries:
        sample = hits.drop_duplicates("text").head(n_queries)

    pos = {pid: i for i, pid in enumerate(ids)}
    for _, q in sample.iterrows():
        qi = pos[q["id"]]
        sims = mat @ mat[qi]  # normalised vectors -> cosine
        sims[qi] = -1
        top = np.argsort(-sims)[:k]
        print(f"\n[sanity] {q['id']} ({q['source']}): {q['text'][:120]}")
        for j in top:
            pid = ids[j]
            snippet = str(text_by_id.get(pid, "")).replace("\n", " ")[:100]
            print(f"   {sims[j]:.3f}  {pid:<16} {source_by_id.get(pid, ''):<11} {snippet}")


def main():
    import numpy as np
    import pandas as pd

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Arabic in the Windows console

    posts = pd.read_csv(POSTS_CSV, dtype=str, keep_default_na=False)
    posts = posts.drop_duplicates("id")

    ids, mat = _load_cache()
    known = set(ids)
    new = posts[~posts["id"].isin(known)]
    print(f"[embed] {len(posts)} posts, {len(known)} cached, {len(new)} to embed")

    if len(new):
        vecs = np.asarray(embed(new["text"].tolist()), dtype=np.float32)
        ids = ids + new["id"].tolist()
        mat = vecs if mat is None else np.vstack([mat, vecs])
        _save_cache(ids, mat)
        print(f"[embed] saved {mat.shape} -> {EMB_NPY.relative_to(ROOT)}")

    _write_db(ids, mat)
    _sanity_check(posts, ids, mat)


if __name__ == "__main__":
    main()
