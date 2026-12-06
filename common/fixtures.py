"""Load the shared fixtures. Every stub reads from here until real data replaces it."""
import csv
import json
from functools import lru_cache
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "data" / "fixtures"


@lru_cache
def problem() -> dict:
    return json.loads((FIXTURES / "p_validity_28.json").read_text(encoding="utf-8"))


@lru_cache
def posts() -> list[dict]:
    with open(FIXTURES / "posts_sample.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@lru_cache
def plan_catalog() -> list[dict]:
    return json.loads((FIXTURES / "plan_catalog.json").read_text(encoding="utf-8"))
