"""End-to-end smoke test of the live demo path (Platform track).

    python -m infra.smoke_demo --base-url http://localhost:8001
    python -m infra.smoke_demo --base-url https://munsit.up.railway.app      # wss:// is derived
    python -m infra.smoke_demo --base-url http://localhost:8001 --server-log backend.log

Walks: problems -> phone socket -> run -> trace -> decision card -> approve -> notified ->
phone notification -> impact. Prints a PASS/FAIL table; exit code 0 if all pass, else 1.
Run infra/reset.py and restart the backend first, so `notified` starts from 0.

--server-log: path to the backend's captured stdout/stderr; cache misses found there
(agents fall back silently to rule-based answers) are listed and fail the run.
"""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

import httpx
import websockets

PROBLEM = "p_validity_28"
CUSTOMER = "c_0001"
EXPECT_AFFECTED = 1374
EXPECT_MARGIN = -3.8
MARGIN_TOL = 0.15
EXPECT_NOTIFIED = 1182
FIXTURE_NUMBERS = ["2140", "2620"]
TRACE_TIMEOUT = 180
PHONE_TIMEOUT = 30
AFTER_APPROVE_TIMEOUT = 60

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}  {detail}")
    return bool(ok)


def ws_url(base: str, path: str) -> str:
    return re.sub(r"^http", "ws", base.rstrip("/")) + path   # http->ws, https->wss


def compact(ev: dict) -> str:
    tool = f" {ev['tool']}" if ev.get("tool") else ""
    msg = (ev.get("message") or "").replace("\n", " ")
    return f"    {ev.get('ts', '')[11:19]} {ev.get('agent', ''):<11} {ev.get('type', ''):<16}{tool} | {msg[:110]}"


async def phone_listener(base: str, inbox: list, ready: asyncio.Event):
    async with websockets.connect(ws_url(base, f"/customer/{CUSTOMER}/notifications"),
                                  open_timeout=15, ping_interval=20) as ws:
        ready.set()
        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("type") != "ping":
                inbox.append((time.monotonic(), msg))


async def read_until(ws, events: list, stop_types: set[str], timeout: float) -> str | None:
    """Read trace events until one of stop_types arrives; returns that type, or None on timeout/close."""
    deadline = time.monotonic() + timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=left)
        except asyncio.TimeoutError:
            return None
        except websockets.ConnectionClosed:
            return None
        ev = json.loads(raw)
        events.append(ev)
        print(compact(ev))
        if ev.get("type") in stop_types:
            return ev["type"]


async def run(base: str) -> None:
    async with httpx.AsyncClient(base_url=base, timeout=30) as http:
        # 1. problems
        print("1. GET /problems")
        r = await http.get("/problems")
        probs = r.json() if r.status_code == 200 else []
        p = next((x for x in probs if x.get("id") == PROBLEM), None)
        check("1 /problems has p_validity_28 with level", p is not None and "level" in p,
              f"status={r.status_code} level={p.get('level') if p else None} "
              f"post_count={p.get('post_count') if p else None} source={r.headers.get('x-data-source')}")

        # 2. phone socket
        print(f"2. WS /customer/{CUSTOMER}/notifications")
        inbox: list = []
        ready = asyncio.Event()
        phone = asyncio.create_task(phone_listener(base, inbox, ready))
        try:
            await asyncio.wait_for(ready.wait(), 15)
            check("2 phone socket open", True)
        except asyncio.TimeoutError:
            check("2 phone socket open", False, repr(phone.exception()) if phone.done() else "timeout")

        # 3. run + trace
        print(f"3. POST /problems/{PROBLEM}/run + WS trace")
        r = await http.post(f"/problems/{PROBLEM}/run")
        run_id = r.json().get("run_id") if r.status_code == 200 else None
        events: list[dict] = []
        t0 = time.monotonic()
        try:
            async with websockets.connect(ws_url(base, f"/runs/{run_id}/trace"),
                                          open_timeout=15, ping_interval=20) as ws:
                stop = await read_until(ws, events, {"waiting_approval"}, TRACE_TIMEOUT)
                check("3 trace reaches waiting_approval", stop == "waiting_approval",
                      f"run_id={run_id} events={len(events)} in {time.monotonic() - t0:.0f}s")

                # 4. decision card
                print("4. decision card")
                card = next((e.get("card") for e in events if e.get("type") == "decision_card"), None)
                if card is None:
                    check("4 decision card", False, "no decision_card event")
                else:
                    text = json.dumps(card, ensure_ascii=False)
                    fixtures = [n for n in FIXTURE_NUMBERS if n in text]
                    print(f"    id={card.get('id')} title={card.get('title')!r} dept={card.get('department')} "
                          f"affected={card.get('affected_customers')} est_kept={card.get('est_kept')} "
                          f"margin={card.get('margin_impact_pct')}")
                    check("4a affected_customers == 1374", card.get("affected_customers") == EXPECT_AFFECTED,
                          f"got {card.get('affected_customers')}")
                    m = card.get("margin_impact_pct")
                    check("4b margin_impact_pct ~ -3.8",
                          isinstance(m, (int, float)) and abs(m - EXPECT_MARGIN) <= MARGIN_TOL, f"got {m}")
                    check("4c no fixture numbers (2140, 2620)", not fixtures, f"found {fixtures}" if fixtures else "")

                # 5. approve -> notified
                print("5. POST /decisions/{id}/approve")
                if card:
                    t_approve = time.monotonic()
                    r = await http.post(f"/decisions/{card['id']}/approve",
                                        json={"decision": "approve", "note": None}, timeout=120)
                    status = r.json().get("status") if r.status_code == 200 else None
                    check("5a approve returns status approved", status == "approved",
                          f"http={r.status_code} status={status}")
                    stop = await read_until(ws, events, {"notified"}, AFTER_APPROVE_TIMEOUT)
                    notified_ev = next((e for e in events if e.get("type") == "notified"), None)
                    check("5b trace has approved + notified events",
                          stop == "notified" and any(e.get("type") == "approved" for e in events),
                          notified_ev["message"] if notified_ev else "no notified event")

                    # 6. phone
                    print(f"6. phone {CUSTOMER} notification")
                    deadline = t_approve + PHONE_TIMEOUT
                    while not inbox and time.monotonic() < deadline:
                        await asyncio.sleep(0.2)
                    if inbox:
                        t_got, msg = inbox[0]
                        check("6 c_0001 gets notification within 30s",
                              bool(msg.get("title_ar")), f"after {t_got - t_approve:.1f}s: {msg.get('title_ar')} | "
                              f"{msg.get('body_ar')} | {msg.get('offer')}")
                    else:
                        check("6 c_0001 gets notification within 30s", False, "nothing received")
                else:
                    check("5a approve returns status approved", False, "skipped: no card")
                    check("6 c_0001 gets notification within 30s", False, "skipped: no card")
        except Exception as exc:  # noqa: BLE001 - report any socket/HTTP failure as a FAIL
            check("3 trace socket", False, f"{type(exc).__name__}: {exc}")

        phone.cancel()

        # 7. impact
        print(f"7. GET /impact/{PROBLEM}")
        r = await http.get(f"/impact/{PROBLEM}")
        body = r.json() if r.status_code == 200 else {}
        check("7 /impact notified == 1182", body.get("notified") == EXPECT_NOTIFIED,
              f"got {body.get('notified')} approved_on={body.get('approved_on')} "
              f"source={r.headers.get('x-data-source')}")


def scan_log(path: Path, start: int) -> None:
    text = path.read_bytes()[start:].decode("utf-8", errors="replace") if path.exists() else ""
    misses = [ln.strip() for ln in text.splitlines() if "Cache miss" in ln or "LLM call failed" in ln]
    errors = [ln.strip() for ln in text.splitlines() if "Traceback" in ln or "Task exception" in ln]
    for ln in misses:
        print(f"    MISS: {ln[:220]}")
    check("LLM cache: no misses in server log", not misses, f"{len(misses)} miss(es)" if misses else "")
    check("server log: no tracebacks", not errors, f"{len(errors)} found" if errors else "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default="http://localhost:8001")
    ap.add_argument("--server-log", type=Path, help="backend log file to scan for cache misses")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Arabic on a Windows console
    log_start = args.server_log.stat().st_size if args.server_log and args.server_log.exists() else 0

    print(f"Smoke test against {args.base_url}")
    try:
        asyncio.run(run(args.base_url))
    except Exception as exc:  # noqa: BLE001
        check("smoke run", False, f"{type(exc).__name__}: {exc}")
    if args.server_log:
        time.sleep(1)  # let the server flush
        scan_log(args.server_log, log_start)

    width = max(len(n) for n, _, _ in results)
    print("\n" + "=" * (width + 60))
    print(f"{'check':<{width}}  result  detail")
    print("-" * (width + 60))
    for name, ok, detail in results:
        print(f"{name:<{width}}  {'PASS' if ok else 'FAIL':<6}  {detail[:90]}")
    failed = sum(not ok for _, ok, _ in results)
    print("=" * (width + 60))
    print(f"{len(results) - failed}/{len(results)} passed -> {'PASS' if not failed else 'FAIL'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
