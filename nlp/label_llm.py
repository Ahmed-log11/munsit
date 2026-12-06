"""LLM labeling of posts (contract: labeled posts). Steps 2-3 of docs/tasks/nlp-labeling.md.

    from nlp.label_llm import label_posts
    labeled = label_posts(posts)            # posts: dicts with id, source, operator, text[, video_title]

CLI (from the repo root):
    python -m nlp.label_llm --limit 50              # try on 50 posts
    python -m nlp.label_llm                         # all of data/posts.csv -> nlp/output/labeled_posts.csv

- Model: LABEL_MODEL from .env (falls back to LLM_MODEL). 20 posts per call, 6 calls in parallel.
- Every call goes through common.llm_cache.cached() (namespace label_<model>): re-runs are free.
- Every answer is validated: unknown labels dropped, missing ids retried once, then the post is
  marked label_error=true with empty labels. One bad batch never stops the run.
"""
import argparse
import csv
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from common.llm_cache import cached

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "data" / "posts.csv"
OUTPUT = Path(__file__).resolve().parent / "output" / "labeled_posts.csv"

ROOT_CAUSES = ["coverage", "speed", "pricing", "validity_plan", "app", "customer_service",
               "billing", "sim_esim", "other"]
OPERATORS = ["stc", "mobily", "zain", "virgin", "other", "unknown"]
SENTIMENTS = ["negative", "neutral", "positive"]
SEGMENTS = ["student", "driver", "visitor", "family", "other"]
LABEL_FIELDS = ["is_relevant", "operator", "root_causes", "switch_intent", "sentiment", "segment",
                "problem_id", "label_error"]
BATCH_SIZE = 20
WORKERS = 6

# Operator names as they may appear in posts.csv or in the text -> our values
OPERATOR_ALIASES = {
    "stc": "stc", "اس تي سي": "stc", "الاتصالات السعودية": "stc", "sawa": "stc", "سوا": "stc",
    "mobily": "mobily", "موبايلي": "mobily",
    "zain": "zain", "زين": "zain",
    "virgin": "virgin", "virgin mobile": "virgin", "فيرجن": "virgin",
    "lebara": "other", "ليبارا": "other", "salam": "other", "سلام": "other",
    "yaqoot": "other", "ياقوت": "other", "redbull": "other", "red bull": "other", "ريد بل": "other",
}

SYSTEM = """You label posts written by customers of Saudi telecom operators (mostly Saudi Arabic dialect).
For EACH input post return one JSON object with these fields:

- id: copy the post id exactly.
- is_relevant (true/false): true ONLY if a CUSTOMER talks about a telecom service: network, data,
  plans, prices, validity, the app, billing, SIM/eSIM, customer service. false for: replies written
  by the company or its agents ("هلا والله صديقنا…", "نعتذر منك…", "نسعد بخدمتك"), greetings and
  prayers to the brand, ads, contests, spam, one-word praise ("ممتاز", "👍", "حلو"), off-topic.
- operator: one of stc, mobily, zain, virgin, other, unknown. If the input has an operator, keep it.
  Otherwise infer it from the text (Yaqoot, Salam, Lebara, Red Bull Mobile -> other). unknown if not said.
- root_causes: list (one or more) from: coverage, speed, pricing, validity_plan, app,
  customer_service, billing, sim_esim, other. Empty list [] when is_relevant is false.
    coverage = no signal / no network in a place, calls drop, outage
    speed = slow or unstable internet
    pricing = prices too high, package value, offers
    validity_plan = the 28-day validity, plan duration, data running out before the period ends,
                    renewal timing / auto-renewal date
    app = the operator's app or website: login, crashes, payment inside the app, OTP
    customer_service = call center, branches, waiting, unhelpful or rude agents, complaints ignored
    billing = wrong charges, unexpected deductions, refunds, invoices, balance taken
    sim_esim = SIM card, eSIM activation, number transfer (MNP), SIM registration
    other = relevant but none of the above (e.g. roaming, home internet devices)
- switch_intent (true/false): true ONLY if the customer says they will leave, switch, move their
  number, or already switched ("بحوّل", "بنقل رقمي", "حولت لـ…", "بطلع منكم"). Otherwise false.
- sentiment: negative, neutral or positive.
- segment: student, driver, visitor, family, other, or null. ONLY if the post states or clearly
  implies it ("طالب", "جامعتي", "كابتن توصيل", "مندوب", "زائر", "معتمر", "عيالي", "أهلي", "زوجتي").
  Otherwise null. Never guess.

Reply with ONLY a JSON array, one object per input post, same order, no other text."""

FEW_SHOT_INPUT = [
    {"id": "ex_1", "source": "x_api", "operator": "stc", "text": "هلا والله صديقنا، نعتذر منك على الإزعاج، ياليت تزودنا برقم الجوال على الخاص ونخدمك"},
    {"id": "ex_2", "source": "google_play", "operator": "mobily", "text": "ممتاز"},
    {"id": "ex_3", "source": "google_play", "operator": "zain", "text": "الباقة مكتوب عليها شهرية وهي ٢٨ يوم بس، والنت يخلص قبلها بأسبوع وأضطر أشحن"},
    {"id": "ex_4", "source": "x_api", "operator": "", "text": "والله يا موبايلي إذا ما صلحتوا النت بالبيت بنقل رقمي لزين هالأسبوع"},
    {"id": "ex_5", "source": "app_store", "operator": "stc", "text": "التطبيق كل ما أدخل يقول رمز التحقق غير صحيح ولا يوصلني الكود أصلاً"},
    {"id": "ex_6", "source": "youtube", "operator": "", "text": "انا طالب والباقة ما تكفيني للمحاضرات اونلاين، سعرها غالي علينا مره"},
    {"id": "ex_7", "source": "x_api", "operator": "", "text": "شريحة ياقوت ما فيها شبكة نهائياً في البر طريق الرياض الدمام"},
    {"id": "ex_8", "source": "google_play", "operator": "virgin", "text": "كلمت خدمة العملاء ثلاث مرات وكل مرة يقولون بنرفع البلاغ وما أحد رد علي، وانسحب مني ٥٠ ريال بدون سبب"},
    {"id": "ex_9", "source": "x_api", "operator": "zain", "text": "شغال كابتن توصيل والنت يقطع علي بالطريق والطلبات تتأخر، ٥جي على الفاضي"},
    {"id": "ex_10", "source": "app_store", "operator": "mobily", "text": "الله يجزاكم خير تفعيل الشريحة الالكترونية صار سريع وسهل من التطبيق 👍"},
]
FEW_SHOT_OUTPUT = [
    {"id": "ex_1", "is_relevant": False, "operator": "stc", "root_causes": [], "switch_intent": False, "sentiment": "neutral", "segment": None},
    {"id": "ex_2", "is_relevant": False, "operator": "mobily", "root_causes": [], "switch_intent": False, "sentiment": "positive", "segment": None},
    {"id": "ex_3", "is_relevant": True, "operator": "zain", "root_causes": ["validity_plan"], "switch_intent": False, "sentiment": "negative", "segment": None},
    {"id": "ex_4", "is_relevant": True, "operator": "mobily", "root_causes": ["speed"], "switch_intent": True, "sentiment": "negative", "segment": None},
    {"id": "ex_5", "is_relevant": True, "operator": "stc", "root_causes": ["app"], "switch_intent": False, "sentiment": "negative", "segment": None},
    {"id": "ex_6", "is_relevant": True, "operator": "unknown", "root_causes": ["pricing"], "switch_intent": False, "sentiment": "negative", "segment": "student"},
    {"id": "ex_7", "is_relevant": True, "operator": "other", "root_causes": ["coverage"], "switch_intent": False, "sentiment": "negative", "segment": None},
    {"id": "ex_8", "is_relevant": True, "operator": "virgin", "root_causes": ["customer_service", "billing"], "switch_intent": False, "sentiment": "negative", "segment": None},
    {"id": "ex_9", "is_relevant": True, "operator": "zain", "root_causes": ["speed", "coverage"], "switch_intent": False, "sentiment": "negative", "segment": "driver"},
    {"id": "ex_10", "is_relevant": True, "operator": "mobily", "root_causes": ["sim_esim", "app"], "switch_intent": False, "sentiment": "positive", "segment": None},
]


# ---------- model call ----------

def label_model() -> str:
    return os.getenv("LABEL_MODEL") or os.getenv("LLM_MODEL") or "claude-haiku-5-5"


def chat(model: str, system: str, messages: list[tuple[str, str]], max_tokens: int = 4096) -> str:
    """One chat call. Provider from the model name: claude-* -> Anthropic, otherwise OpenAI-compatible."""
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise RuntimeError("LLM_API_KEY is not set in .env")
    if model.startswith("claude"):
        from langchain_anthropic import ChatAnthropic
        # no temperature: current Claude models reject it
        llm = ChatAnthropic(model=model, api_key=key, max_tokens=max_tokens, max_retries=4, timeout=120)
    else:
        from langchain_openai import ChatOpenAI
        llm = ChatOpenAI(model=model, api_key=key, temperature=0, max_tokens=max_tokens,
                         max_retries=4, timeout=120, base_url=os.getenv("LLM_BASE_URL") or None)
    reply = llm.invoke([("system", system), *messages])
    content = reply.content
    if isinstance(content, list):
        content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return content


def parse_json(text: str):
    """First JSON array/object in the reply (models sometimes wrap it in ```json fences)."""
    match = re.search(r"[\[{]", text)
    if not match:
        raise ValueError(f"no JSON in reply: {text[:200]!r}")
    value, _ = json.JSONDecoder().raw_decode(text[match.start():])  # ignores any text after the JSON
    return value


# ---------- labeling ----------

def post_input(post: dict) -> dict:
    item = {"id": post["id"], "source": post.get("source", ""), "operator": post.get("operator") or "",
            "text": (post.get("text") or "")[:1200]}
    if post.get("video_title"):
        item["video_title"] = post["video_title"][:200]
    return item


def build_messages(batch: list[dict]) -> list[tuple[str, str]]:
    return [
        ("human", json.dumps(FEW_SHOT_INPUT, ensure_ascii=False)),
        ("ai", json.dumps(FEW_SHOT_OUTPUT, ensure_ascii=False)),
        ("human", json.dumps([post_input(p) for p in batch], ensure_ascii=False)),
    ]


def call_batch(batch: list[dict], model: str) -> list:
    """Raw model answer for a batch (cached). Raises on API/JSON errors (nothing cached then)."""
    messages = build_messages(batch)
    prompt_key = SYSTEM + "\n\n" + "\n".join(content for _, content in messages)
    out = cached(f"label_{model}", prompt_key, lambda: parse_json(chat(model, SYSTEM, messages)))
    if isinstance(out, dict):  # {"labels": [...]} or similar
        out = next((v for v in out.values() if isinstance(v, list)), [])
    return out if isinstance(out, list) else []


def normalize_operator(value) -> str | None:
    v = str(value or "").strip().lower()
    if v in OPERATORS:
        return v
    return OPERATOR_ALIASES.get(v)


def as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes")


def validate(raw: dict, post: dict) -> dict:
    """Keep only allowed values; apply the rules that must always hold."""
    relevant = as_bool(raw.get("is_relevant"))
    causes = raw.get("root_causes") or []
    if isinstance(causes, str):
        causes = [c.strip() for c in causes.split(",")]
    causes = [c for c in dict.fromkeys(str(c).strip().lower() for c in causes) if c in ROOT_CAUSES]
    if relevant and not causes:
        causes = ["other"]
    given = normalize_operator(post.get("operator"))
    sentiment = str(raw.get("sentiment") or "").lower()
    segment = str(raw.get("segment") or "").lower()
    return {
        "is_relevant": relevant,
        "operator": given or normalize_operator(raw.get("operator")) or "unknown",
        "root_causes": causes if relevant else [],
        "switch_intent": as_bool(raw.get("switch_intent")) if relevant else False,
        "sentiment": sentiment if sentiment in SENTIMENTS else "neutral",
        "segment": segment if relevant and segment in SEGMENTS else None,
        "problem_id": "",
        "label_error": False,
    }


def error_labels(post: dict) -> dict:
    return {"is_relevant": False, "operator": normalize_operator(post.get("operator")) or "unknown",
            "root_causes": [], "switch_intent": False, "sentiment": "neutral", "segment": None,
            "problem_id": "", "label_error": True}


def label_batch(batch: list[dict], model: str) -> tuple[dict, list[str]]:
    """Label one batch: returns ({id: labels}, notes). Never raises."""
    notes, labels = [], {}
    by_id = {p["id"]: p for p in batch}
    todo = list(batch)
    for attempt in (1, 2):  # attempt 2 = retry of the missing ids only
        try:
            answer = call_batch(todo, model)
        except Exception as exc:
            notes.append(f"attempt {attempt}: {type(exc).__name__}: {str(exc)[:150]}")
            answer = []
        for item in answer:
            if isinstance(item, dict) and str(item.get("id")) in by_id and str(item["id"]) not in labels:
                labels[str(item["id"])] = validate(item, by_id[str(item["id"])])
        todo = [p for p in batch if p["id"] not in labels]
        if not todo:
            break
    for p in todo:
        labels[p["id"]] = error_labels(p)
    if todo:
        notes.append(f"{len(todo)} posts marked label_error")
    return labels, notes


def label_posts(posts: list[dict], model: str | None = None, workers: int = WORKERS,
                batch_size: int = BATCH_SIZE, progress: bool = True) -> list[dict]:
    """Return a copy of each post with the label fields added (same order)."""
    model = model or label_model()
    batches = [posts[i:i + batch_size] for i in range(0, len(posts), batch_size)]
    labels: dict[str, dict] = {}
    started, done = time.time(), 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(label_batch, b, model): i for i, b in enumerate(batches)}
        for fut in as_completed(futures):
            batch_labels, notes = fut.result()
            labels.update(batch_labels)
            done += 1
            for note in notes:
                print(f"[label {model}] batch {futures[fut]}: {note}", file=sys.stderr)
            if progress and (done % 10 == 0 or done == len(batches)):
                print(f"[label {model}] {done}/{len(batches)} batches, {time.time() - started:.0f}s",
                      file=sys.stderr)
    return [{**p, **labels[p["id"]]} for p in posts]


# ---------- files ----------

def load_posts(path: Path = POSTS) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"{path} not found. Get data/posts.csv (python -m data.build_posts on the "
                         f"machine with the collected data).")
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_labeled(rows: list[dict], path: Path = OUTPUT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    base = [k for k in rows[0] if k not in LABEL_FIELDS] if rows else []
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=base + LABEL_FIELDS)
        writer.writeheader()
        for r in rows:
            writer.writerow({**r, "root_causes": json.dumps(r["root_causes"]),
                             "segment": r["segment"] or "",
                             "is_relevant": str(r["is_relevant"]).lower(),
                             "switch_intent": str(r["switch_intent"]).lower(),
                             "label_error": str(r["label_error"]).lower()})


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Label posts with the LLM")
    ap.add_argument("--input", type=Path, default=POSTS)
    ap.add_argument("--out", type=Path, default=OUTPUT)
    ap.add_argument("--limit", type=int, help="label only N random posts (seed 42)")
    ap.add_argument("--model", help="default: LABEL_MODEL from .env")
    ap.add_argument("--workers", type=int, default=WORKERS)
    args = ap.parse_args()

    posts = load_posts(args.input)
    if args.limit:
        posts = random.Random(42).sample(posts, min(args.limit, len(posts)))
    rows = label_posts(posts, args.model, args.workers)
    write_labeled(rows, args.out)
    relevant = sum(r["is_relevant"] for r in rows)
    errors = sum(r["label_error"] for r in rows)
    print(f"{len(rows)} posts -> {args.out}  (relevant {relevant}, label_error {errors})")


if __name__ == "__main__":
    main()
