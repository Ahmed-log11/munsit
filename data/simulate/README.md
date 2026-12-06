# Simulated data (Platform track)

`make_sim.py` (to write) generates, in the contract formats:
- `data/customers.csv`: customer_id, segment, plan, area, consent_contact
- `data/recharges.csv`: customer_id, date, amount, data_runout_day (students/drivers run out early)
- `data/outages.csv`: id, area, start, end, affected_customers
- `data/x_sim.csv`: only as a top-up if real X posts are too few for a visible 28-day spike
