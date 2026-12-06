"""NLP pipeline (AI track). Public functions are the contract: classify, embed, build_problems."""
from nlp.classify import classify
from nlp.embed import embed
from nlp.build_problems import build_problems

__all__ = ["classify", "embed", "build_problems"]
