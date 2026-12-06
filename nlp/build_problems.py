"""build_problems() -> problems list: one problem per root cause, its clusters are the sub-causes.

Run after  python -m nlp.cluster  (reads clusters.json / clusters.csv + labeled_posts.csv):
    python -m nlp.build_problems
Writes nlp/output/problems.json, the problems table and posts.problem_id in Postgres.

- validity_plan -> "p_validity_28" (the demo problem); every other root cause -> "p_<root_cause>".
- post_count = posts with that root cause (multi-label posts count under each problem; never summed).
- daily_counts / trend_pct / level / spike use the per-root-cause sources in nlp.cluster.spike_sources().
- Names (ar + en) for problems and sub-causes come from the LLM through common/llm_cache.cached()
  (agents.llm.llm_json); without a key or on failure, names fall back to cluster keywords.
- Mostly-positive clusters (praise, e.g. "التطبيق ممتاز وسهل") are left out of sub_causes.
- p_validity_28: segments and silent_customers come from the simulated customers / recharges
  (data.simulate.make_sim.affected_ids). Simulated customers never post, so every affected
  customer is "silent". Other problems: segments = {} (too few posts carry a segment label), silent_customers = null.
"""
import csv
import json
import os
import sys
from pathlib import Path

import pandas as pd

from common import fixtures

OUT_DIR = Path(__file__).resolve().parent / "output"
OUTPUT = OUT_DIR / "problems.json"
CLUSTERS_JSON = OUT_DIR / "clusters.json"
CLUSTERS_CSV = OUT_DIR / "clusters.csv"
DATA = Path(__file__).resolve().parents[1] / "data"

DEMO_ROOT_CAUSE = "validity_plan"
DEMO_PROBLEM_ID = "p_validity_28"
# Problem names pinned for the demo (slides and script use them). Sub-cause names stay LLM-generated.
PINNED_NAMES = {
    DEMO_PROBLEM_ID: {"name_ar": "صلاحية الباقة ٢٨ يوم", "name_en": "28-day validity / data expires early"},
}
MIN_NEGATIVE_SHARE = 0.4   # a cluster with fewer negative posts than this is praise, not a sub-cause
N_EXAMPLES_PER_SUB = 2
N_NAME_EXAMPLES = 4        # example posts per cluster shown to the LLM
# posts.problem_id holds ONE problem: specific causes win over generic ones.
PRIMARY_ORDER = ["validity_plan", "coverage", "speed", "billing", "sim_esim", "pricing",
                 "app", "customer_service", "other"]

NAME_SYSTEM = (
    "You name customer-complaint clusters for a Saudi telecom dashboard. "
    "Reply with JSON only. Names are short (max 6 words), concrete, describe the complaint, "
    "never mention an operator brand. name_ar in simple Saudi-friendly Arabic, name_en in English. "
    "Never put double quotes inside a name."
)


def problem_id(root_cause: str) -> str:
    return DEMO_PROBLEM_ID if root_cause == DEMO_ROOT_CAUSE else f"p_{root_cause}"


# ---------------------------------------------------------------- naming (LLM, cached)

def _fallback_names(root_cause: str, subs: list[dict]) -> dict:
    return {
        "name_en": root_cause.replace("_", " ").capitalize(),
        "name_ar": root_cause.replace("_", " "),
        "sub_causes": [{"cluster_id": c["cluster_id"],
                        "name_en": " / ".join(c["keywords"][:3]) or c["cluster_id"],
                        "name_ar": " · ".join(c["keywords"][:3]) or c["cluster_id"]} for c in subs],
    }


def name_problem(root_cause: str, subs: list[dict], text_by_id: dict) -> dict:
    from agents.llm import llm_json
    from common.llm_cache import cached

    blocks = []
    for c in subs:
        examples = "\n".join(f"  - {str(text_by_id.get(pid, ''))[:200]}"
                             for pid in c["example_post_ids"][:N_NAME_EXAMPLES])
        blocks.append(f"cluster_id: {c['cluster_id']} ({c['post_count']} posts)\n"
                      f"keywords: {', '.join(c['keywords'][:8])}\nexamples:\n{examples}")
    prompt = (
        f"Root cause: {root_cause}\n\n" + "\n\n".join(blocks) + "\n\n"
        "Return JSON: {\"name_ar\": ..., \"name_en\": ... (the whole problem), "
        "\"sub_causes\": [{\"cluster_id\": ..., \"name_ar\": ..., \"name_en\": ...}] (one per cluster, same ids)}"
    )
    fallback = _fallback_names(root_cause, subs)
    out = llm_json("problem_names", NAME_SYSTEM, prompt, fallback)
    if out is fallback:  # bad JSON once (e.g. a stray quote): one retry with a stricter reminder
        out = llm_json("problem_names", NAME_SYSTEM, prompt + "\nValid JSON only, no line breaks "
                       "or quote marks inside values.", fallback)
        if out is not fallback:
            # store the good answer under the original prompt too, so later runs make no API call
            # (same key as llm_json: namespace "agents_problem_names", system + blank line + prompt)
            try:
                cached("agents_problem_names", f"{NAME_SYSTEM}\n\n{prompt}", lambda: out)
            except RuntimeError:  # LLM_CACHE_ONLY=true refuses new entries; the retry is cached anyway
                pass
    by_id = {s.get("cluster_id"): s for s in out.get("sub_causes", []) if isinstance(s, dict)}
    for f in fallback["sub_causes"]:  # any cluster the LLM skipped keeps its keyword name
        by_id.setdefault(f["cluster_id"], f)
    return {"name_ar": out.get("name_ar") or fallback["name_ar"],
            "name_en": out.get("name_en") or fallback["name_en"], "sub_causes": by_id}


# ---------------------------------------------------------------- simulated customers

def affected_customers() -> pd.DataFrame:
    """Customers affected by p_validity_28 (definition lives in data/simulate/make_sim.py)."""
    from data.simulate.make_sim import affected_ids

    with open(DATA / "customers.csv", encoding="utf-8", newline="") as f:
        customers = list(csv.DictReader(f))
    with open(DATA / "recharges.csv", encoding="utf-8", newline="") as f:
        recharges = [{**r, "data_runout_day": int(r["data_runout_day"])} for r in csv.DictReader(f)]
    plans = {p["id"]: p for p in fixtures.plan_catalog()}
    ids = affected_ids(customers, recharges, plans)
    return pd.DataFrame([c for c in customers if c["customer_id"] in ids])


# ---------------------------------------------------------------- build

def build_problems() -> list[dict]:
    from nlp.cluster import load_posts, switch_pct, volume_stats

    posts = load_posts()
    clusters = json.loads(CLUSTERS_JSON.read_text(encoding="utf-8"))
    assign = pd.read_csv(CLUSTERS_CSV, dtype=str)
    text_by_id = dict(zip(posts["id"], posts["text"]))
    sentiment_by_id = dict(zip(posts["id"], posts["sentiment"].str.lower()))
    end = pd.to_datetime(posts["date"], errors="coerce").max()

    problems, praise = [], []
    for rc in sorted({c["root_cause"] for c in clusters}):
        members = posts[posts["root_causes"].map(lambda r: rc in r)]
        subs = sorted((c for c in clusters if c["root_cause"] == rc), key=lambda c: -c["post_count"])
        complaint_subs = []
        for c in subs:
            ids = assign.loc[assign["cluster_id"] == c["cluster_id"], "id"]
            neg = (ids.map(sentiment_by_id) == "negative").mean() if len(ids) else 0
            (complaint_subs if neg >= MIN_NEGATIVE_SHARE else praise).append(c)
        if not complaint_subs:
            continue

        names = name_problem(rc, complaint_subs, text_by_id)
        names.update(PINNED_NAMES.get(problem_id(rc), {}))
        volume, _ = volume_stats(members, rc, end)
        sub_causes = [{
            "cluster_id": c["cluster_id"],
            "name_en": names["sub_causes"][c["cluster_id"]].get("name_en"),
            "name_ar": names["sub_causes"][c["cluster_id"]].get("name_ar"),
            "post_count": c["post_count"],
            "level": c["level"],
            "trend_pct": c["trend_pct"],
            "switch_intent_pct": c["switch_intent_pct"],
            "example_post_ids": c["example_post_ids"][:3],
        } for c in complaint_subs]

        problem = {
            "id": problem_id(rc),
            "name_ar": names["name_ar"],
            "name_en": names["name_en"],
            "root_cause": rc,
            "post_count": int(len(members)),
            "trend_pct": volume["trend_pct"],
            "switch_intent_pct": switch_pct(members),
            "level": volume["level"],
            "spike": volume["spike"],
            "daily_counts": volume["daily_counts"],
            "sub_causes": sub_causes,
            "segments": {},  # contract: {} except p_validity_28 (filled below)
            "example_post_ids": [pid for c in complaint_subs[:3]
                                 for pid in c["example_post_ids"][:N_EXAMPLES_PER_SUB]],
            "silent_customers": None,
        }
        if rc == DEMO_ROOT_CAUSE:
            affected = affected_customers()
            problem["segments"] = affected["segment"].value_counts(normalize=True).round(2).to_dict()
            problem["silent_customers"] = int(len(affected))
        problems.append(problem)

    problems.sort(key=lambda p: (p["id"] != DEMO_PROBLEM_ID, -p["post_count"]))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(problems, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_db(problems, posts)
    _print_summary(problems, praise, posts, end)
    return problems


def load_problems() -> list[dict]:
    """Read the latest output; fall back to the fixture."""
    if OUTPUT.exists():
        return json.loads(OUTPUT.read_text(encoding="utf-8"))
    return [fixtures.problem()]


# ---------------------------------------------------------------- Postgres

def _primary_problem(root_causes: list[str], built: set[str]) -> str | None:
    for rc in PRIMARY_ORDER + sorted(root_causes):
        if rc in root_causes and problem_id(rc) in built:
            return problem_id(rc)
    return None


def _write_db(problems: list[dict], posts: pd.DataFrame) -> None:
    import psycopg

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    dsn = os.getenv("DATABASE_URL", "postgresql://munsit:munsit@localhost:5432/munsit")
    try:
        conn = psycopg.connect(dsn)
    except psycopg.OperationalError as e:
        print(f"[problems] Postgres not reachable, skipped DB write ({e.__class__.__name__})")
        return
    built = {p["id"] for p in problems}
    rows = [(_primary_problem(rcs, built), pid) for pid, rcs in zip(posts["id"], posts["root_causes"])]
    with conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO problems (id, json) VALUES (%s, %s) "
            "ON CONFLICT (id) DO UPDATE SET json = EXCLUDED.json",
            [(p["id"], json.dumps(p, ensure_ascii=False)) for p in problems])
        cur.execute("UPDATE posts SET problem_id = NULL WHERE problem_id IS NOT NULL")
        cur.executemany("UPDATE posts SET problem_id = %s WHERE id = %s", rows)
        conn.commit()
        cur.execute("SELECT problem_id, count(*) FROM posts WHERE problem_id IS NOT NULL "
                    "GROUP BY 1 ORDER BY 2 DESC")
        counts = cur.fetchall()
    print(f"[problems] DB: {len(problems)} problems upserted; posts.problem_id set on "
          f"{sum(c for _, c in counts)} posts ({', '.join(f'{p}={c}' for p, c in counts)})")


# ---------------------------------------------------------------- summary

def _print_summary(problems, praise, posts, end):
    from nlp.cluster import countable, volume_stats
    from nlp.spikes import daily_counts

    print(f"\n{'problem':<22}{'posts':>6}{'switch%':>8}  {'level':<7}{'trend':>7}  top 3 sub-causes")
    for p in problems:
        trend = "-" if p["trend_pct"] is None else f"{p['trend_pct']:+.0f}%"
        subs = " | ".join(f"{s['name_en']} ({s['post_count']})" for s in p["sub_causes"][:3])
        print(f"{p['id']:<22}{p['post_count']:>6}{p['switch_intent_pct']:>8.1f}  {p['level']:<7}{trend:>7}  {subs}")
    if praise:
        print("\nleft out as praise (not complaints): "
              + ", ".join(f"{c['cluster_id']} ({c['post_count']})" for c in praise))

    # validity_plan daily table, split by source
    members = posts[posts["root_causes"].map(lambda r: DEMO_ROOT_CAUSE in r)]
    _, table = volume_stats(members, DEMO_ROOT_CAUSE, end)
    for src in ("x_topic", "google_play"):
        per = daily_counts(countable(members, {src}), start=table["date"].min(), end=end)
        table = table.merge(per.rename(columns={"count": src}), on="date", how="left")
    table["date"] = table["date"].dt.strftime("%Y-%m-%d")
    print(f"\n{DEMO_PROBLEM_ID} daily (x_topic + google_play):")
    print(table[["date", "x_topic", "google_play", "count", "baseline_mean", "baseline_std", "z", "level"]]
          .round(2).to_string(index=False))
    demo = next((p for p in problems if p["id"] == DEMO_PROBLEM_ID), None)
    if demo:
        print(f"\n{DEMO_PROBLEM_ID}: {demo['name_ar']} / {demo['name_en']} | silent_customers="
              f"{demo['silent_customers']} | segments={demo['segments']}")
        for s in demo["sub_causes"]:
            print(f"   {s['cluster_id']:<18}{s['post_count']:>4}  {s['level']:<7} {s['name_ar']} / {s['name_en']}")
    print(f"\nsaved -> {OUTPUT.relative_to(OUT_DIR.parent.parent)}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    build_problems()
