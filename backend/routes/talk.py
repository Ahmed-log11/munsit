"""POST /personas/ask, POST /ask, GET /briefing"""
from fastapi import APIRouter
from pydantic import BaseModel

from agents import ask_munsit, ask_persona, briefing

router = APIRouter()


class PersonaQuestion(BaseModel):
    problem_id: str
    segment: str
    question: str


class Question(BaseModel):
    question: str


@router.post("/personas/ask")
async def personas_ask(body: PersonaQuestion):
    return await ask_persona(body.problem_id, body.segment, body.question)


@router.post("/ask")
async def ask(body: Question):
    return await ask_munsit(body.question)


@router.get("/briefing")
async def get_briefing():
    return await briefing()
