"""classify(texts) -> labels (contract section 2). Step 7 of docs/tasks/nlp-labeling.md.

Labels new posts (live ingestion) with exactly the same prompt and validation as the bulk run
(nlp/label_llm.py). Model: CLASSIFY_MODEL, else LABEL_MODEL, from .env (Haiku is fast and cheap
for a few posts at a time). Cached through common.llm_cache like every LLM call.

    classify(["الباقة ٢٨ يوم مو شهر"])
    -> [{"is_relevant": True, "operator": "unknown", "root_causes": ["validity_plan"],
         "switch_intent": False, "sentiment": "negative", "segment": None}]

Pass posts (dicts with id/source/operator/text) to classify_posts() when you know the operator.
"""
import os

from nlp.label_llm import label_posts

FIELDS = ["is_relevant", "operator", "root_causes", "switch_intent", "sentiment", "segment"]


def _model() -> str | None:
    return os.getenv("CLASSIFY_MODEL") or os.getenv("LABEL_MODEL") or None


def classify_posts(posts: list[dict]) -> list[dict]:
    """posts: dicts with at least id and text. Returns the contract fields per post (same order)."""
    labeled = label_posts(posts, _model(), workers=4, progress=False)
    return [{f: r[f] for f in FIELDS} for r in labeled]


def classify(texts: list[str]) -> list[dict]:
    if not texts:
        return []
    return classify_posts([{"id": f"t_{i}", "source": "", "operator": "", "text": t}
                           for i, t in enumerate(texts)])
