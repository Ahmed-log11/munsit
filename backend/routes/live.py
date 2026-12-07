"""WS /feed (live posts for the map) and WS /customer/{id}/notifications (the phone view)."""
import asyncio
from collections import defaultdict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()

FEED_SUBSCRIBERS: set[WebSocket] = set()
PHONES: dict[str, set[WebSocket]] = defaultdict(set)
NOTIFIED: dict[str, int] = defaultdict(int)   # problem_id -> customers notified
DEMO_CUSTOMER = "c_0001"


async def broadcast_post(post: dict):
    """Called by backend/ingest (scheduler or infra/replay.py) for each new post."""
    for ws in list(FEED_SUBSCRIBERS):
        try:
            await ws.send_json(post)
        except Exception:
            FEED_SUBSCRIBERS.discard(ws)


async def push_notification(customer_id: str, payload: dict):
    for ws in list(PHONES[customer_id]):
        try:
            await ws.send_json(payload)
        except Exception:
            PHONES[customer_id].discard(ws)


async def notify_demo_customer(problem_id: str, affected: int):
    # TODO(Platform): read the offer from the approved card / notifications table instead of this fixed text
    NOTIFIED[problem_id] += affected
    await push_notification(DEMO_CUSTOMER, {
        "title_ar": "طلبتوا وسوّينا",
        "body_ar": "باقة شهر كامل ٣٠ يوم، ١٥ جيجا بـ ٧٥ ريال",
        "offer": {"plan_id": "prepaid_30_15gb", "price_sar": 75},
    })


async def _hold(ws: WebSocket, group: set[WebSocket]):
    await ws.accept()
    group.add(ws)
    try:
        while True:
            await asyncio.sleep(30)
            await ws.send_json({"type": "ping"})
    except (WebSocketDisconnect, RuntimeError):
        group.discard(ws)


@router.websocket("/feed")
async def feed(ws: WebSocket):
    await _hold(ws, FEED_SUBSCRIBERS)


@router.websocket("/customer/{customer_id}/notifications")
async def phone(ws: WebSocket, customer_id: str):
    await _hold(ws, PHONES[customer_id])


@router.get("/customer/{customer_id}/notifications/latest")
def latest_notification(customer_id: str):
    """Newest stored notification for the customer, or null. The phone view reads it after a reconnect."""
    from backend import repo
    return repo.latest_notification(customer_id)
