"""/problems, /problems/{id}, /problems/{id}/posts, /stats, /impact/{problem_id}

Real data only (backend/repo.py): Postgres, else nlp/output files. Never the old fixtures.
Every response carries X-Data-Source: postgres | files.
"""
from fastapi import APIRouter, HTTPException, Query, Response

from backend import repo
from backend.routes.runs import CARDS_BY_ID

router = APIRouter()


def _tag(response: Response) -> None:
    response.headers["X-Data-Source"] = repo.source()


@router.get("/problems")
def list_problems(response: Response):
    out = repo.list_problems()
    _tag(response)
    return out


@router.get("/problems/{problem_id}")
def get_problem(problem_id: str, response: Response):
    p = repo.get_problem(problem_id)
    if p is None:
        raise HTTPException(404, "problem not found", headers={"X-Data-Source": repo.source()})
    _tag(response)
    return p


@router.get("/problems/{problem_id}/posts")
def get_posts(problem_id: str, response: Response, limit: int = Query(20, ge=1)):
    if all(p["id"] != problem_id for p in repo.list_problems()):
        raise HTTPException(404, "problem not found", headers={"X-Data-Source": repo.source()})
    out = repo.get_posts(problem_id, limit)
    _tag(response)
    return out


@router.get("/stats")
def stats(response: Response):
    # Decision cards still live in backend memory (runs.CARDS_BY_ID); merge them with the table.
    waiting = {cid for cid, c in CARDS_BY_ID.items() if c.get("status") == "waiting"}
    out = repo.get_stats(waiting)
    _tag(response)
    return out


@router.get("/impact/{problem_id}")
def impact(problem_id: str, response: Response):
    out = repo.get_impact(problem_id)
    if out is None:
        raise HTTPException(404, "problem not found", headers={"X-Data-Source": repo.source()})
    _tag(response)
    return out
