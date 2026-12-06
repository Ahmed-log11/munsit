"""Every LLM call goes through cached(), so the demo works offline on slow venue Wi-Fi.

Usage:
    from common.llm_cache import cached
    answer = cached("label", prompt, lambda: call_llm(prompt))

The cache key is the namespace + a hash of the prompt. Responses are JSON-serializable.
Set LLM_CACHE_ONLY=true at the venue to fail loudly instead of calling the API.
"""
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

CACHE_DIR = Path(os.getenv("LLM_CACHE_DIR", Path(__file__).resolve().parent.parent / "cache"))


def _path(namespace: str, prompt: str) -> Path:
    key = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:24]
    return CACHE_DIR / namespace / f"{key}.json"


def cached(namespace: str, prompt: str, call: Callable[[], Any]) -> Any:
    path = _path(namespace, prompt)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if os.getenv("LLM_CACHE_ONLY", "false").lower() == "true":
        raise RuntimeError(f"Cache miss in cache-only mode: {namespace}/{path.name}")
    result = call()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result
