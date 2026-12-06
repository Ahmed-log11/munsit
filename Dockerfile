# Munsit backend for Railway (docs/deploy.md). No torch / bge-m3: runs on the LLM cache only.
# Same Python as the dev .venv (3.11.6).
FROM python:3.11.6-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LLM_CACHE_ONLY=true \
    PORT=8000

WORKDIR /app
RUN useradd --create-home --uid 1000 munsit

COPY requirements-deploy.txt .
RUN pip install -r requirements-deploy.txt

# Code + runtime data. .dockerignore keeps out .env, .venv, raw data, embeddings.npy, frontend.
COPY --chown=munsit . .

# Fail the build early if the demo would break at runtime.
RUN test -f nlp/output/problems.json \
 && test -f nlp/output/query_embeddings.json \
 && test -d cache/agents_card && test -d cache/agents_persona \
 && test ! -e .env \
 && test ! -e nlp/output/embeddings.npy \
 && ! python -c "import torch" 2>/dev/null \
 && python -c "import backend.main"

USER munsit
EXPOSE 8000

# 1 worker on purpose: runs, decision cards and the LangGraph MemorySaver live in process memory.
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
