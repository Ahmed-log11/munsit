"""LLM helper for the agents. Every call goes through common.llm_cache.cached().

    from agents.llm import llm_json
    out = llm_json("route", system, prompt, fallback={...})

- Provider picked from LLM_MODEL: "claude-*" -> langchain-anthropic, "gemini-*" -> langchain-google-genai,
  anything else -> langchain-openai (LLM_BASE_URL optional, for OpenAI-compatible APIs).
- No LLM_API_KEY -> returns `fallback` (rule-based answer) and does NOT write it to the cache,
  so a later run with a key still calls the real model.
- Any LLM failure (non-JSON reply, network, timeout) -> logs one line and returns `fallback`.
"""
import json
import os
import re
import sys

from common.llm_cache import cached

try:  # optional: read .env if python-dotenv is installed
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

_warned = False


class _NoKey(Exception):
    pass


def _chat_model():
    model = os.getenv("LLM_MODEL", "")
    key = os.getenv("LLM_API_KEY")
    if model.startswith("claude"):
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=model, api_key=key, max_tokens=2048)
    if model.startswith("gemini"):
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=model, google_api_key=key, temperature=0)
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=model or "gpt-4o-mini", api_key=key, temperature=0,
                      base_url=os.getenv("LLM_BASE_URL") or None)


def _parse_json(text: str) -> dict:
    match = re.search(r"\{", text)
    if not match:
        raise ValueError(f"LLM did not return JSON: {text[:200]}")
    value, _ = json.JSONDecoder().raw_decode(text[match.start():])  # ignores ``` fences / text after
    return value


def _call(system: str, prompt: str) -> dict:
    if not os.getenv("LLM_API_KEY"):
        raise _NoKey
    reply = _chat_model().invoke([("system", system), ("human", prompt)])
    content = reply.content
    if isinstance(content, list):  # some providers return content blocks
        content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return _parse_json(content)


def llm_json(namespace: str, system: str, prompt: str, fallback: dict) -> dict:
    """Ask the LLM for a JSON object. Cached by namespace + system + prompt."""
    global _warned
    try:
        return cached(f"agents_{namespace}", f"{system}\n\n{prompt}", lambda: _call(system, prompt))
    except _NoKey:
        if not _warned:
            print("[agents.llm] LLM_API_KEY not set: using rule-based fallbacks", file=sys.stderr)
            _warned = True
        return fallback
    except Exception as exc:  # bad JSON, network, timeout, rate limit: never crash the run on stage
        print(f"[agents.llm] {namespace}: LLM call failed ({type(exc).__name__}: {str(exc)[:120]}); "
              f"using the rule-based fallback", file=sys.stderr)
        return fallback  # not cached: cached() only stores successful results
