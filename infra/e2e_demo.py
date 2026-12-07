"""End-to-end check of the Munsit frontend in a real browser (Playwright, Chromium, headless).

    python -m infra.e2e_demo --frontend-url http://localhost:5173 --api-url http://localhost:8000
    python -m infra.e2e_demo --frontend-url https://munsit.vercel.app --api-url https://munsit.up.railway.app

Steps (pick with --steps, default "screens,story,ask"):
  screens  every screen x {ar, en} x {desktop 1440x900, phone 390x844}: screenshot, console errors,
           failed requests, visible "undefined"/"NaN"/"null"/raw i18n keys, RTL/LTR, horizontal overflow
  story    the demo story once (radar spike -> problem -> agents run -> card -> persona -> phone ->
           approve -> notification -> impact), timed, with story-<n>.png screenshots and number checks
  ask      the cached Ask Munsit suggestions, the morning briefing, and one new question
  offline  run with the BACKEND STOPPED: radar must still list the problems with the offline chip and
           every other screen must show a message, not a blank page

The story does a real approval: run `python -m infra.reset` and restart the backend afterwards.
Needs: pip install playwright && python -m playwright install chromium. Exit code 0 = all checks pass.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
I18N = {lang: json.loads((ROOT / "frontend" / "src" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in ("ar", "en")}
PROBLEM = "p_validity_28"
CUSTOMER = "c_0001"
SCREENS = [
    ("landing", "/"),
    ("radar", "/radar"),
    ("problem", f"/problems/{PROBLEM}"),
    ("posts", f"/problems/{PROBLEM}/posts"),
    ("agents", f"/agents/{PROBLEM}"),
    ("persona", f"/persona/{PROBLEM}/student"),
    ("decisions", "/decisions"),
    ("phone", f"/phone/{CUSTOMER}"),
    ("impact", f"/impact/{PROBLEM}"),
    ("ask", "/ask"),
]
SIZES = {"desktop": {"width": 1440, "height": 900}, "phone": {"width": 390, "height": 844}}
STORY_NUMBERS = ["154", "1,374", "1,182", "-3.8%"]
# The questions the backend has cached. Kept here (not imported from frontend/ or agents/) so the script runs
# against a deployed site; keep in sync with agents/try_persona.py DEMO_QUESTIONS and frontend Radar.jsx.
PERSONA_QUESTIONS = [
    "لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟",
    "متى يخلص نتك عادة؟",
    "وش أكثر شي يزعجك؟",
]
ASK_SUGGESTIONS = [
    "What is the biggest problem and which operator has it most?",
    "وش نسبة اللي يبون يحولون بسبب الشبكة؟",
]
NEW_QUESTION = "كم شكوى عن الفواتير في الرياض الأسبوع هذا؟"   # not cached: must answer gracefully


def tr(lang: str, key: str, **kw) -> str:
    node = I18N[lang]
    for part in key.split("."):
        node = node[part]
    for k, v in kw.items():
        node = node.replace("{" + k + "}", str(v))
    return node


def _flat(d, prefix=""):
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            yield from _flat(v, key)
        else:
            yield key


I18N_KEYS = set(_flat(I18N["en"]))
DYNAMIC_KEY = re.compile(r"\b(?:source|segment|segment_plural|rootcause|agent|agent_code|agents\.status|agents\.stand|"
                         r"decision\.status|decision\.done|level|phone\.tab)\.[a-z_]+\b")
BAD_WORDS = re.compile(r"\b(undefined|NaN|null)\b")
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٬٫٪−", "0123456789,.%-")


def normalise(text: str) -> str:
    """Arabic-Indic digits / separators / minus -> Western, so numbers can be matched in either script."""
    return text.translate(ARABIC_DIGITS).replace("‏", "").replace("‎", "").replace("؜", "")


def has_number(text: str, number: str) -> bool:
    t = normalise(text)
    if number.startswith("-"):  # Arabic may write the minus after the number: 3.8%-
        core = number[1:]
        return bool(re.search(rf"-\s?{re.escape(core)}|{re.escape(core)}\s?-", t))
    return bool(re.search(rf"(?<![\d,.]){re.escape(number)}(?![\d])", t))


class Recorder:
    """Console errors, page errors, failed requests and HTTP >= 400 for one page."""

    def __init__(self, page, api_url):
        self.console, self.failed, self.http = [], [], []
        page.on("console", lambda m: m.type == "error" and self.console.append(m.text[:300]))
        page.on("pageerror", lambda e: self.console.append(f"pageerror: {str(e)[:300]}"))
        page.on("requestfailed", lambda r: self.failed.append(f"{r.method} {r.url} {r.failure}"))
        page.on("response", lambda r: r.status >= 400 and self.http.append(f"{r.status} {r.request.method} {r.url}"))

    def reset(self):
        self.console.clear(), self.failed.clear(), self.http.clear()


def settle(page, timeout=15000):
    try:
        page.wait_for_load_state("networkidle", timeout=timeout)
    except Exception:
        pass
    try:  # Spinner has role=status
        page.wait_for_function("() => !document.querySelector('[role=status] .animate-spin')", timeout=timeout)
    except Exception:
        pass
    page.evaluate("document.fonts && document.fonts.ready")
    page.wait_for_timeout(600)


def page_checks(page, lang, expect_dir, container_only=False):
    text = page.inner_text("body")
    out = {}
    out["bad_words"] = sorted(set(BAD_WORDS.findall(text)))
    raw = {w for w in re.findall(r"\b[a-z_]+(?:\.[a-z_]+)+\b", text) if w in I18N_KEYS}
    raw |= set(DYNAMIC_KEY.findall(text))
    out["raw_keys"] = sorted(raw)
    d = page.evaluate("""() => ({doc: document.documentElement.dir,
        body: getComputedStyle(document.querySelector('#root > *') || document.body).direction,
        lang: document.documentElement.lang,
        overflow: document.documentElement.scrollWidth})""")
    out["dir"] = f"{d['doc']}/{d['body']}"
    # the phone view forces RTL on its own container whatever the app language
    out["dir_ok"] = d["body"] == expect_dir and (container_only or d["doc"] == expect_dir)
    # vs the configured width: mobile emulation widens innerWidth to fit overflowing content
    out["overflow_px"] = d["overflow"] - page.viewport_size["width"]
    out["blank"] = len(text.strip()) < 20
    return out, text


def new_context(browser, lang, size):
    ctx = browser.new_context(viewport=SIZES[size], is_mobile=size == "phone", has_touch=size == "phone",
                              device_scale_factor=1, locale="ar-SA" if lang == "ar" else "en-US")
    ctx.add_init_script(f"try {{ localStorage.setItem('munsit.lang', '{lang}') }} catch (e) {{}}")
    return ctx


# ---------------------------------------------------------------- screens
def run_screens(browser, args, results, suffix=""):
    rows = []
    for lang in ("ar", "en"):
        for size in SIZES:
            ctx = new_context(browser, lang, size)
            page = ctx.new_page()
            rec = Recorder(page, args.api_url)
            for name, path in SCREENS:
                rec.reset()
                page.goto(args.frontend_url + path, wait_until="domcontentloaded")
                settle(page)
                expect = "rtl" if (lang == "ar" or name == "phone") else "ltr"
                chk, _ = page_checks(page, lang, expect, container_only=name == "phone")
                shot = args.out_dir / f"{name}{suffix}-{lang}-{size}.png"
                page.screenshot(path=str(shot), full_page=True)
                failed = [f for f in rec.failed if "ERR_ABORTED" not in f]
                row = {"screen": name + suffix, "lang": lang, "size": size, **chk, "console": list(rec.console),
                       "failed": failed, "http_errors": list(rec.http), "shot": shot.name}
                row["ok"] = (chk["dir_ok"] and not chk["bad_words"] and not chk["raw_keys"] and not chk["blank"]
                             and not row["console"] and not failed and not row["http_errors"] and chk["overflow_px"] <= 1)
                rows.append(row)
                print(f"  {'PASS' if row['ok'] else 'FAIL'}  {name + suffix:<16} {lang} {size:<7} dir={chk['dir']:<8} "
                      f"overflow={chk['overflow_px']:>4}px console={len(row['console'])} failed={len(failed)} "
                      f"http={len(row['http_errors'])} bad={chk['bad_words']} keys={chk['raw_keys']}")
            if not suffix:  # the old /welcome link must land on the landing page at /
                page.goto(args.frontend_url + "/welcome", wait_until="domcontentloaded")
                settle(page)
                ok = urlparse(page.url).path == "/" and page.locator("#how").count() == 1
                rows.append({"screen": "welcome-redirect", "lang": lang, "size": size, "ok": ok, "url": page.url})
                print(f"  {'PASS' if ok else 'FAIL'}  welcome-redirect {lang} {size:<7} -> {page.url}")
            ctx.close()
    results["screens" + suffix] = rows
    return all(r["ok"] for r in rows)


# ---------------------------------------------------------------- story
def run_story(browser, args, results):
    lang, F = args.story_lang, args.frontend_url
    steps, timings, n = [], {}, [0]
    seen_text = {}

    def shot(page, label, ok=True, detail=""):
        n[0] += 1
        path = args.out_dir / f"story-{n[0]}.png"
        page.screenshot(path=str(path), full_page=False)
        steps.append({"n": n[0], "step": label, "ok": ok, "detail": detail, "shot": path.name})
        print(f"  {'PASS' if ok else 'FAIL'}  story-{n[0]:<2} {label}  {detail}")
        seen_text[n[0]] = normalise(page.inner_text("body"))

    api = httpx.Client(base_url=args.api_url, timeout=30)
    problem = api.get(f"/problems/{PROBLEM}").json()
    name = problem["name_ar"] if lang == "ar" else problem["name_en"]

    ctx = new_context(browser, lang, "desktop")
    page = ctx.new_page()
    rec = Recorder(page, args.api_url)

    # 1. Radar: p_validity_28 is a spike
    page.goto(F + "/radar", wait_until="domcontentloaded")
    settle(page)
    spike_title = tr(lang, "radar.spike_title", name=name)
    banner = page.locator("div", has_text=spike_title).filter(has=page.locator(f'a[href="/problems/{PROBLEM}"]')).last
    ok = banner.count() > 0 and banner.is_visible()
    shot(page, "radar shows the spike", ok, spike_title)

    # 2. open the problem from the spike banner
    banner.get_by_role("link", name=tr(lang, "radar.open_problem")).click()
    page.wait_for_url(f"**/problems/{PROBLEM}")
    settle(page)
    txt = normalise(page.inner_text("body"))
    shot(page, "problem tree", has_number(txt, "154") and has_number(txt, "1,374"), "154 posts, 1,374 affected")

    # 3. start the agents and wait for the decision card
    t0 = time.monotonic()
    page.get_by_role("link", name=tr(lang, "problem.send_agents")).first.click()
    page.wait_for_url(f"**/agents/{PROBLEM}*")
    page.wait_for_timeout(4000)
    shot(page, "agents meeting running")
    build = page.get_by_role("button", name=tr(lang, "agents.build_card"))
    try:
        build.wait_for(state="visible")
        page.wait_for_function("(b) => !b.disabled", arg=build.element_handle(), timeout=args.run_timeout * 1000)
        timings["agents_run_s"] = round(time.monotonic() - t0, 1)
        shot(page, "agents finished, card ready", True, f"{timings['agents_run_s']} s")
    except Exception as exc:
        shot(page, "agents finished, card ready", False, f"timeout: {exc}")
        return _finish(results, steps, timings, seen_text, ctx)

    # 4. the decision card
    build.click()
    page.wait_for_url("**/decisions*")
    settle(page)
    txt = normalise(page.inner_text("body"))
    shot(page, "decision card", has_number(txt, "1,374") and has_number(txt, "-3.8%"), "1,374 affected, -3.8% margin")

    # 5. persona interview: the cached demo questions (agents/try_persona.DEMO_QUESTIONS)
    page.get_by_role("link", name=tr(lang, "decision.ev_persona")).first.click()
    page.wait_for_url(f"**/persona/{PROBLEM}/student")
    settle(page)
    persona_times = []
    for q in PERSONA_QUESTIONS:
        t1 = time.monotonic()
        page.get_by_role("button", name=q, exact=True).click()
        thinking = tr(lang, "persona.thinking")
        page.wait_for_timeout(150)
        page.wait_for_function("(t) => !document.body.innerText.includes(t)", arg=thinking, timeout=60000)
        persona_times.append(round(time.monotonic() - t1, 1))
        page.wait_for_timeout(400)
        bubbles = page.locator("p.whitespace-pre-line").all_inner_texts()
        answer = bubbles[-1] if bubbles else ""
        fallback = "زي ما قال واحد مثلي" in answer
        shot(page, f"persona: {q}", bool(answer) and not fallback and answer != q,
             f"{persona_times[-1]} s, {'FALLBACK' if fallback else 'cached answer'}: {answer[:60]}")
    timings["persona_answers_s"] = persona_times

    # 6. phone in a second page
    pctx = new_context(browser, "ar", "phone")
    phone = pctx.new_page()
    prec = Recorder(phone, args.api_url)
    phone.goto(F + f"/phone/{CUSTOMER}", wait_until="domcontentloaded")
    try:
        phone.get_by_text(tr("ar", "phone.connected"), exact=True).wait_for(timeout=15000)
        shot(phone, "phone connected, no notification yet", True)
    except Exception:
        shot(phone, "phone connected, no notification yet", False, "never showed 'connected'")

    # 7. approve the card
    page.goto(F + "/decisions", wait_until="domcontentloaded")
    settle(page)
    t2 = time.monotonic()
    page.get_by_role("button", name=tr(lang, "decision.approve")).first.click()
    try:
        phone.locator("h2", has_text="طلبتوا وسوّينا").wait_for(timeout=args.notify_timeout * 1000)
        timings["notification_s"] = round(time.monotonic() - t2, 1)
        phone.wait_for_timeout(500)
        shot(phone, "phone shows the notification", True, f"{timings['notification_s']} s after approve")
    except Exception:
        shot(phone, "phone shows the notification", False, "no notification")
    try:
        page.get_by_role("dialog").wait_for(timeout=15000)
        page.wait_for_timeout(500)
    except Exception:
        pass
    txt = normalise(page.inner_text("body"))
    shot(page, "approved overlay", has_number(txt, "1,182") and has_number(txt, "1,374"), "1,182 of 1,374 notified")

    # 8. impact
    page.get_by_role("dialog").get_by_role("link", name=tr(lang, "decision.see_impact")).click()
    page.wait_for_url(f"**/impact/{PROBLEM}")
    settle(page)
    txt = normalise(page.inner_text("body"))
    shot(page, "impact", has_number(txt, "1,182"), "notified 1,182")

    results["story_console"] = rec.console + [f"phone: {c}" for c in prec.console]
    results["story_failed"] = [f for f in rec.failed + prec.failed if "ERR_ABORTED" not in f]
    pctx.close()
    return _finish(results, steps, timings, seen_text, ctx)


def _finish(results, steps, timings, seen_text, ctx):
    all_text = " ".join(seen_text.values())
    numbers = {num: has_number(all_text, num) for num in STORY_NUMBERS}
    results["story"] = {"steps": steps, "timings": timings, "numbers_seen": numbers}
    print(f"  timings: {timings}")
    print(f"  numbers seen during the story: {numbers}")
    ctx.close()
    return all(s["ok"] for s in steps) and all(numbers.values())


# ---------------------------------------------------------------- ask
def run_ask(browser, args, results):
    rows = []
    for lang in ("ar", "en"):
        ctx = new_context(browser, lang, "desktop")
        page = ctx.new_page()
        rec = Recorder(page, args.api_url)
        page.goto(args.frontend_url + "/radar", wait_until="domcontentloaded")
        settle(page)
        title = tr(lang, "radar.briefing_title", n=3)
        items = page.locator("section", has_text=title).locator("a")
        ok = items.count() == 3
        page.locator("section", has_text=title).screenshot(path=str(args.out_dir / f"briefing-{lang}.png")) if ok else None
        rows.append({"what": "briefing", "lang": lang, "ok": ok, "detail": items.all_inner_texts()})
        for i, q in enumerate(ASK_SUGGESTIONS + [NEW_QUESTION]):
            rec.reset()
            page.goto(args.frontend_url + "/radar", wait_until="domcontentloaded")
            settle(page)
            t0 = time.monotonic()
            if q in ASK_SUGGESTIONS:  # the chip on the radar, as on stage
                page.get_by_role("button", name=q, exact=True).click()
            else:
                page.get_by_role("textbox").first.fill(q)
                page.keyboard.press("Enter")
            page.wait_for_url("**/ask?q=*")
            try:
                page.wait_for_function("(ts) => ts.some((t) => document.body.innerText.includes(t))",
                                       arg=[tr(lang, "ask.answer_title"), tr(lang, "ask.error")], timeout=60000)
                secs = round(time.monotonic() - t0, 1)
            except Exception:
                secs = None
            settle(page)
            body = page.inner_text("body")
            answered = tr(lang, "ask.answer_title") in body
            errored = tr(lang, "ask.error") in body
            chart = page.locator("ul li .rounded-full, svg.recharts-surface").count() > 0
            shot = args.out_dir / f"ask-{i + 1}-{lang}.png"
            page.screenshot(path=str(shot), full_page=True)
            answer = page.locator("p.text-\\[20px\\]").first.inner_text() if answered else ""
            row = {"what": "new question" if q == NEW_QUESTION else "suggestion", "lang": lang, "question": q,
                   "ok": answered and not errored and secs is not None and not rec.console, "seconds": secs,
                   "chart": chart, "answer": answer[:160], "console": list(rec.console), "shot": shot.name}
            rows.append(row)
        ctx.close()
    for r in rows:
        print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['what']:<12} {r['lang']} {r.get('question', '')[:50]:<50} "
              f"{r.get('seconds', '')} s chart={r.get('chart', '')} {str(r.get('answer', r.get('detail')))[:90]}")
    results["ask"] = rows
    return all(r["ok"] for r in rows)


# ---------------------------------------------------------------- offline
def run_offline(browser, args, results):
    rows = []
    for lang in ("ar", "en"):
        ctx = new_context(browser, lang, "desktop")
        page = ctx.new_page()
        for name, path in SCREENS:
            page.goto(args.frontend_url + path, wait_until="domcontentloaded")
            settle(page, timeout=8000)
            body = page.inner_text("body")
            shot = args.out_dir / f"offline-{name}-{lang}.png"
            page.screenshot(path=str(shot), full_page=True)
            offline_chip = tr(lang, "nav.offline") in body
            message = any(tr(lang, k) in body for k in ("common.error", "nav.offline", "phone.offline")) or \
                tr("ar", "phone.offline") in body
            spinner = page.locator("[role=status] .animate-spin").count() > 0
            problems_listed = name == "radar" and body.count("%") >= 5
            ok = len(body.strip()) > 20 and not spinner and (message or name == "landing")
            if name == "radar":
                ok = ok and offline_chip and problems_listed
            rows.append({"screen": name, "lang": lang, "ok": ok, "offline_chip": offline_chip, "message": message,
                         "spinner_stuck": spinner, "shot": shot.name})
            print(f"  {'PASS' if ok else 'FAIL'}  offline {name:<10} {lang} chip={offline_chip} message={message} "
                  f"spinner={spinner}")
        ctx.close()
    results["offline"] = rows
    return all(r["ok"] for r in rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frontend-url", default="http://localhost:5173")
    ap.add_argument("--api-url", default="http://localhost:8000")
    ap.add_argument("--steps", default="screens,story,ask", help="comma list of screens,story,after,ask,offline")
    ap.add_argument("--out-dir", default=str(ROOT / "docs" / "reviews" / "screens"))
    ap.add_argument("--story-lang", default="ar", choices=["ar", "en"])
    ap.add_argument("--run-timeout", type=int, default=180, help="seconds to wait for the decision card")
    ap.add_argument("--notify-timeout", type=int, default=30, help="seconds to wait for the phone notification")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    args.frontend_url = args.frontend_url.rstrip("/")
    args.api_url = args.api_url.rstrip("/")
    args.out_dir = Path(args.out_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    steps = [s.strip() for s in args.steps.split(",") if s.strip()]

    results, ok = {"frontend_url": args.frontend_url, "api_url": args.api_url}, {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        for step in steps:
            print(f"\n== {step}")
            if step == "screens":
                ok[step] = run_screens(browser, args, results)
            elif step == "after":   # decisions / impact / agents after the story's approval
                global SCREENS
                keep = SCREENS
                SCREENS = [s for s in keep if s[0] in ("decisions", "impact")]
                ok[step] = run_screens(browser, args, results, suffix="-after")
                SCREENS = keep
            elif step == "story":
                ok[step] = run_story(browser, args, results)
            elif step == "ask":
                ok[step] = run_ask(browser, args, results)
            elif step == "offline":
                ok[step] = run_offline(browser, args, results)
        browser.close()

    out = args.out_dir / f"e2e_results_{'_'.join(steps)}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + "=" * 60)
    for step, passed in ok.items():
        print(f"{step:<10} {'PASS' if passed else 'FAIL'}")
    print(f"results: {out}")
    return 0 if ok and all(ok.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
