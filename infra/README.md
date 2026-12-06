# Demo infrastructure (Platform track)

## Rehearsal cycle (run from the repo root, .venv active)
```powershell
# 1. stop the backend (Ctrl+C in its window)
python -m infra.reset                      # clears runs, trace_events, decisions, notifications
# 2. start the backend again (clears the in-memory cards / runs / LangGraph MemorySaver)
$env:LLM_CACHE_ONLY="true"; uvicorn backend.main:app --port 8001
# 3. in another window
python -m infra.smoke_demo --base-url http://localhost:8001
```
The smoke test runs a real approval, so run step 1-2 again before going on stage.

- `reset.py`: puts the system back to the demo starting state. Never touches posts, problems,
  customers, recharges, outages, embeddings or the LLM cache. `--dry-run` shows the counts;
  `--yes-remote` is needed when `DATABASE_URL` is not localhost (Railway).
- `smoke_demo.py --base-url URL [--server-log FILE]`: walks the whole demo path
  (problems → run → trace → card → approve → notified → phone → impact), prints a PASS/FAIL
  table, exit code 0/1. Works with `https://` (uses `wss://`). With `--server-log` it also lists
  LLM cache misses from the backend log.
- `replay.py` (to write): replays the 28-day spike posts over `WS /feed` on a timer, for the stage.
- Backup: record the demo video on the last evening; deploy one copy online.
