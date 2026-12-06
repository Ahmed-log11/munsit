"""build_problems() -> problems list.  STUB: returns the fixture.

Plan: embeddings -> BERTopic per root cause -> LLM names clusters (tree.py: sub-causes)
-> spikes.py: rolling z-score -> write nlp/output/problems.json and Postgres.
"""
import json
from pathlib import Path

from common import fixtures

OUTPUT = Path(__file__).resolve().parent / "output" / "problems.json"


def build_problems() -> list[dict]:
    # TODO(AI): real pipeline
    problems = [fixtures.problem()]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(problems, ensure_ascii=False, indent=2), encoding="utf-8")
    return problems


def load_problems() -> list[dict]:
    """Read the latest output; fall back to the fixture."""
    if OUTPUT.exists():
        return json.loads(OUTPUT.read_text(encoding="utf-8"))
    return [fixtures.problem()]
