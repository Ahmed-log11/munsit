# Simulated data (Platform track)

Regenerate (from the repo root, same output every time, seed 42):

```powershell
python -m data.simulate.make_sim
```

`make_sim.py` writes, in the `docs/contract.md` formats:

| File | Columns | What's in it |
|---|---|---|
| `data/customers.csv` | customer_id, segment, plan, area, consent_contact | 5,000 prepaid customers `c_0001`..`c_5000` |
| `data/recharges.csv` | customer_id, date, amount, data_runout_day | 3 renewals per customer, every 28 days |
| `data/outages.csv` | id, area, start, end, affected_customers | 8 outages, 2026-11-06 to 2026-12-05 |

- **segment**: student 25%, driver 15%, visitor 10%, family 30%, other 20%
- **plan**: everyone is on a 28-day plan (`prepaid_28_10gb` or `prepaid_28_25gb`).
  `prepaid_30_15gb` is the proposed full-month plan, so nobody is on it yet.
- **area**: Riyadh 35%, Jeddah 20%, Dammam 12%, Makkah 10%, Madinah 8%, Abha 5%, Tabuk 5%, Qassim 5%
- **consent_contact**: `true` for ~85% (written as lowercase `true` / `false`)
- **date**: the day the cycle started (renewal date). Each customer's 3rd cycle ends between
  2026-11-08 and 2026-12-05.
- **amount**: the plan price in SAR.
- **data_runout_day**: day of the 28-day cycle when data ran out; `28` = lasted the full cycle.
  Students and drivers often run out on days 17-23; families and others mostly last.
  The 25GB plan runs out early less often.
- **outages**: a few hours each, mostly in Abha, Tabuk and Qassim (plus one each in Jeddah and
  Dammam). They are not linked to the 28-day problem, which hits every area, so the network
  agent should conclude "no outage explains this".

## Demo customer

`c_0001`: student, Riyadh, `consent_contact = true`, on `prepaid_28_10gb`, ran out on days
19, 21 and 18, last cycle ending 2026-12-05. Always affected.

## Definition: affected by `p_validity_28`

A customer is **affected** when both hold:

1. their plan is a 28-day plan (`validity_days == 28` in `data/fixtures/plan_catalog.json`), and
2. `data_runout_day <= 23` in **at least 2 of their 3** cycles in `recharges.csv`.

`find_affected_customers` should use this rule. Only affected customers with
`consent_contact = true` receive "طلبتوا وسوّينا".

The script prints customers per segment, affected per segment, and how many affected customers
have consent.

## Stretch

- `data/x_sim.csv`: only as a top-up if real X posts are too few for a visible 28-day spike.
