"""Generate simulated operator data in the docs/contract.md formats.

Run from the repo root:  python -m data.simulate.make_sim
Seed is fixed (42), so every run writes exactly the same files:
  data/customers.csv, data/recharges.csv, data/outages.csv

Standard library only. Definition of "affected by p_validity_28" is in data/simulate/README.md.
"""
import csv
import json
import random
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

SEED = 42
N_CUSTOMERS = 5000
DEMO_ID = "c_0001"

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
PLAN_CATALOG = DATA / "fixtures" / "plan_catalog.json"

# Fixed dates (not "today") so the output never changes.
LAST_CYCLE_END = date(2026, 12, 5)        # renewals end around here
OUTAGE_WINDOW_END = datetime(2026, 12, 5, 23, 59)
OUTAGE_WINDOW_DAYS = 30

CYCLE_DAYS = 28
N_CYCLES = 3
EARLY_RUNOUT_MAX_DAY = 23                 # "ran out early" = day <= 23

SEGMENTS = {"student": 0.25, "driver": 0.15, "visitor": 0.10, "family": 0.30, "other": 0.20}
AREAS = {
    "Riyadh": 0.35, "Jeddah": 0.20, "Dammam": 0.12, "Makkah": 0.10,
    "Madinah": 0.08, "Abha": 0.05, "Tabuk": 0.05, "Qassim": 0.05,
}
CONSENT_RATE = 0.85

# Share of customers on the bigger 28-day plan, by segment (the rest are on the 10GB plan).
SHARE_ON_25GB = {"student": 0.25, "driver": 0.35, "visitor": 0.20, "family": 0.45, "other": 0.35}

# Chance that a single cycle runs out early (day 17-23), by segment, on the 10GB plan.
EARLY_RUNOUT_P = {"student": 0.65, "driver": 0.62, "visitor": 0.40, "family": 0.12, "other": 0.12}
BIG_PLAN_FACTOR = 0.6                     # the 25GB plan runs out early less often

# Outages: mostly in Abha, Tabuk, Qassim; a couple of short ones elsewhere.
OUTAGE_AREAS = ["Abha", "Abha", "Tabuk", "Tabuk", "Qassim", "Qassim", "Jeddah", "Dammam"]


def weighted_choice(rng: random.Random, weights: dict) -> str:
    return rng.choices(list(weights), weights=list(weights.values()), k=1)[0]


def load_plans() -> dict:
    plans = {p["id"]: p for p in json.loads(PLAN_CATALOG.read_text(encoding="utf-8"))}
    for needed in ("prepaid_28_10gb", "prepaid_28_25gb", "prepaid_30_15gb"):
        assert needed in plans, f"{needed} missing from {PLAN_CATALOG}"
    return plans


def make_customers(rng: random.Random) -> list[dict]:
    customers = []
    for i in range(1, N_CUSTOMERS + 1):
        segment = weighted_choice(rng, SEGMENTS)
        plan = "prepaid_28_25gb" if rng.random() < SHARE_ON_25GB[segment] else "prepaid_28_10gb"
        customers.append({
            "customer_id": f"c_{i:04d}",
            "segment": segment,
            "plan": plan,  # nobody is on prepaid_30_15gb: it is the proposed plan
            "area": weighted_choice(rng, AREAS),
            "consent_contact": rng.random() < CONSENT_RATE,
        })
    # The demo customer: a Riyadh student on the 10GB 28-day plan who agreed to be contacted.
    customers[0].update(segment="student", plan="prepaid_28_10gb", area="Riyadh", consent_contact=True)
    return customers


def runout_day(rng: random.Random, segment: str, plan_id: str) -> int:
    p = EARLY_RUNOUT_P[segment] * (BIG_PLAN_FACTOR if plan_id == "prepaid_28_25gb" else 1.0)
    if rng.random() < p:
        low = 17 if segment in ("student", "driver") else 19
        return rng.randint(low, EARLY_RUNOUT_MAX_DAY)
    # Lasted (almost) the full cycle.
    return CYCLE_DAYS if rng.random() < 0.7 else rng.randint(24, CYCLE_DAYS - 1)


def make_recharges(rng: random.Random, customers: list[dict], plans: dict) -> list[dict]:
    rows = []
    for c in customers:
        is_demo = c["customer_id"] == DEMO_ID
        # Each customer renews on their own day; their 3rd cycle ends between 2026-11-08 and 2026-12-05.
        offset = 0 if is_demo else rng.randint(0, CYCLE_DAYS - 1)
        first_start = LAST_CYCLE_END - timedelta(days=N_CYCLES * CYCLE_DAYS + offset)
        demo_runouts = [19, 21, 18]  # demo customer is clearly affected
        for k in range(N_CYCLES):
            start = first_start + timedelta(days=k * CYCLE_DAYS)
            rows.append({
                "customer_id": c["customer_id"],
                "date": start.isoformat(),
                "amount": plans[c["plan"]]["price_sar"],
                "data_runout_day": demo_runouts[k] if is_demo else runout_day(rng, c["segment"], c["plan"]),
            })
    return rows


def make_outages(rng: random.Random, customers: list[dict]) -> list[dict]:
    per_area = Counter(c["area"] for c in customers)
    window_start = OUTAGE_WINDOW_END - timedelta(days=OUTAGE_WINDOW_DAYS)
    rows = []
    for area in OUTAGE_AREAS:
        start = window_start + timedelta(minutes=rng.randint(0, (OUTAGE_WINDOW_DAYS - 1) * 24 * 60))
        start = start.replace(second=0, microsecond=0)
        end = start + timedelta(hours=rng.randint(2, 6), minutes=rng.choice([0, 15, 30, 45]))
        rows.append({
            "area": area,
            "start": start.isoformat(timespec="minutes"),
            "end": end.isoformat(timespec="minutes"),
            "affected_customers": int(per_area[area] * rng.uniform(0.2, 0.6)),
        })
    rows.sort(key=lambda r: r["start"])
    return [{"id": f"o_{i:02d}", **r} for i, r in enumerate(rows, 1)]


def affected_ids(customers: list[dict], recharges: list[dict], plans: dict) -> set[str]:
    """Affected by p_validity_28: on a 28-day plan AND ran out by day 23 in >= 2 of 3 cycles."""
    on_28 = {c["customer_id"] for c in customers if plans[c["plan"]]["validity_days"] == 28}
    early = Counter(r["customer_id"] for r in recharges if r["data_runout_day"] <= EARLY_RUNOUT_MAX_DAY)
    return {cid for cid in on_28 if early[cid] >= 2}


def write_csv(path: Path, rows: list[dict]) -> None:
    def fmt(v):
        return ("true" if v else "false") if isinstance(v, bool) else v

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: fmt(v) for k, v in r.items()} for r in rows)
    print(f"wrote {path.relative_to(ROOT)} ({len(rows)} rows)")


def main() -> None:
    rng = random.Random(SEED)
    plans = load_plans()
    customers = make_customers(rng)
    recharges = make_recharges(rng, customers, plans)
    outages = make_outages(rng, customers)

    write_csv(DATA / "customers.csv", customers)
    write_csv(DATA / "recharges.csv", recharges)
    write_csv(DATA / "outages.csv", outages)

    affected = affected_ids(customers, recharges, plans)
    by_segment = Counter(c["segment"] for c in customers)
    affected_by_segment = Counter(c["segment"] for c in customers if c["customer_id"] in affected)
    affected_consent = sum(1 for c in customers if c["customer_id"] in affected and c["consent_contact"])

    print("\nsegment     customers  affected")
    for seg in SEGMENTS:
        print(f"{seg:<10} {by_segment[seg]:>10} {affected_by_segment[seg]:>9}")
    print(f"{'total':<10} {len(customers):>10} {len(affected):>9}")
    print(f"\naffected with consent_contact = true: {affected_consent}")
    print(f"demo customer {DEMO_ID} affected: {DEMO_ID in affected}")


if __name__ == "__main__":
    main()
