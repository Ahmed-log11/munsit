"""Munsit API (Platform track).  Run from the repo root:  uvicorn backend.main:app --reload"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routes import live, problems, runs, slack, talk

app = FastAPI(title="Munsit API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

app.include_router(problems.router)
app.include_router(runs.router)
app.include_router(talk.router)
app.include_router(live.router)
app.include_router(slack.router)


@app.get("/health")
def health():
    return {"ok": True}
