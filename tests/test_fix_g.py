"""Fix G: latest notification for the phone's reconnect, Ask Munsit's cache-miss answer, the morning briefing.

Run from the repo root:  python -m pytest tests -q
Nothing here writes to the DB or calls an LLM (LLM_CACHE_ONLY=true: answers come from cache/ or the fallback).
"""
import asyncio
import json

from fastapi.testclient import TestClient

from backend import repo
from backend.main import app

client = TestClient(app)


def _db_down(monkeypatch):
    def down(*_a, **_k):
        raise repo.DBUnavailable("forced down by test")
    monkeypatch.setattr(repo, "_query", down)


def test_latest_notification_files(monkeypatch, tmp_path):
    _db_down(monkeypatch)
    path = tmp_path / "notifications.jsonl"
    rows = [{"customer_id": "c_0001", "payload": {"title_ar": "قديم", "body_ar": "", "offer": {}}, "sent_at": "2026-12-07T08:00:00+00:00"},
            {"customer_id": "c_0002", "payload": {"title_ar": "غيره", "body_ar": "", "offer": {}}, "sent_at": "2026-12-07T09:00:00+00:00"},
            {"customer_id": "c_0001", "payload": {"title_ar": "طلبتوا وسوّينا", "body_ar": "x", "offer": {"price_sar": 75}},
             "sent_at": "2026-12-07T10:00:00+00:00"}]
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    monkeypatch.setattr(repo, "NOTIFICATIONS_JSONL", path)
    r = client.get("/customer/c_0001/notifications/latest")
    assert r.status_code == 200
    body = r.json()
    assert body["title_ar"] == "طلبتوا وسوّينا" and body["offer"]["price_sar"] == 75 and body["id"] == "f_2"
    assert client.get("/customer/c_9999/notifications/latest").json() is None


def test_ask_cache_miss_answers_in_the_question_language(monkeypatch):
    monkeypatch.setenv("LLM_CACHE_ONLY", "true")
    from agents import talk
    ar = asyncio.run(talk.ask_munsit("كم شكوى عن الفواتير في الرياض الأسبوع هذا؟ (test G)"))
    en = asyncio.run(talk.ask_munsit("How many billing complaints in Riyadh this week? (test G)"))
    for out in (ar, en):
        assert out["chart"] is None and out["post_ids"] == []
        assert all(q in out["answer"] for q in talk.DEMO_QUESTIONS)
    assert ar["answer"].startswith("هذا السؤال ليس من أسئلة العرض")
    assert en["answer"].startswith("This question isn't one of the prepared demo questions")


def test_briefing_headline_is_the_demo_spike(monkeypatch):
    monkeypatch.setenv("LLM_CACHE_ONLY", "true")
    from agents import talk
    items = asyncio.run(talk.briefing())
    assert len(items) == 3 and len({i["problem_id"] for i in items}) == 3
    head = items[0]
    assert head["problem_id"] == "p_validity_28"
    for key in ("title_en", "title_ar"):
        assert "154" in head[key] and "1,374" in head[key] and "3" in head[key]
