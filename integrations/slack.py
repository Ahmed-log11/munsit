"""Post a decision card to Slack with Approve / Modify / Reject buttons.  STUB.

TODO(Platform):
- SLACK_BOT_TOKEN and SLACK_CHANNEL in .env
- chat.postMessage with Block Kit: title, reason, finance note, 3 buttons (action_id = approve|modify|reject,
  value = decision id)
- Slack sends button presses to POST /slack/actions (backend/routes/slack.py)
"""


def post_decision_card(card: dict) -> None:
    raise NotImplementedError
