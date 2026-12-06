"""embed(texts) -> 1024-dim vectors.  STUB: returns zeros.

Plan: BAAI/bge-m3 locally (sentence-transformers), written to posts.embedding.
"""

DIM = 1024


def embed(texts: list[str]) -> list[list[float]]:
    # TODO(AI): load bge-m3 once, encode with normalize_embeddings=True
    return [[0.0] * DIM for _ in texts]
