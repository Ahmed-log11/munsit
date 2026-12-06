"""Precompute bge-m3 embeddings of the persona demo questions, so the deployed server (no torch,
no sentence-transformers) can still rank posts by embeddings for those questions.

Run from the repo root (needs the local NLP install: torch + sentence-transformers + bge-m3):
    python -m nlp.precompute_query_embeddings                 # the 3 demo questions
    python -m nlp.precompute_query_embeddings "سؤال إضافي"    # plus extra questions

Writes nlp/output/query_embeddings.json:
    {"model": "BAAI/bge-m3", "dim": 1024, "items": {"<question, stripped>": [1024 floats]}}
Same model and normalisation as the runtime (nlp.embed.embed: L2-normalised float32), so
agents/persona.py gets the exact vector it would compute itself, and the persona prompt (and
its LLM cache key) is identical to the laptop's. Existing items are kept; re-running is safe.
"""
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent / "output" / "query_embeddings.json"


def main(extra: list[str]) -> None:
    from agents.try_persona import DEMO_QUESTIONS  # the questions the persona cache was warmed with
    from nlp.embed import DIM, MODEL_NAME, embed

    questions = list(dict.fromkeys(q.strip() for q in DEMO_QUESTIONS + extra if q.strip()))
    items = {}
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        if old.get("model") == MODEL_NAME and old.get("dim") == DIM:
            items = old.get("items", {})
    vecs = embed(questions)
    for q, v in zip(questions, vecs):
        assert len(v) == DIM, f"expected {DIM} dims, got {len(v)}"
        items[q] = v
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"model": MODEL_NAME, "dim": DIM, "items": items}, ensure_ascii=False),
                   encoding="utf-8")
    print(f"[query_embeddings] {len(items)} questions -> {OUT.relative_to(OUT.parents[2])}")
    for q in items:
        print(f"  {q}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
