"""classify(texts) -> labels.  STUB: returns a fixed label.

Plan: LLM labeling first (nlp/label_llm.py, via common.llm_cache), MARBERT swapped in later
behind this same function.
"""


def classify(texts: list[str]) -> list[dict]:
    # TODO(AI): replace with the LLM labeler, then MARBERT
    return [
        {
            "is_relevant": True,
            "operator": "operator_a",
            "root_causes": ["validity_plan"],
            "switch_intent": False,
            "sentiment": "negative",
            "segment": None,
        }
        for _ in texts
    ]
