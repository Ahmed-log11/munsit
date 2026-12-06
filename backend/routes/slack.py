"""POST /slack/actions — Slack button presses (Approve / Modify / Reject) call resume().
STUB. Posting the card to Slack lives in integrations/slack.py.
"""
from fastapi import APIRouter, Request

router = APIRouter()


@router.post("/slack/actions")
async def slack_actions(request: Request):
    # TODO(Platform): verify the Slack signature, parse the form "payload", call approve()
    return {"ok": True}
