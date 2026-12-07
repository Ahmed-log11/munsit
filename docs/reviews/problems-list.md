# /problems list page

1. New page `frontend/src/pages/ProblemsList.jsx` at `/problems`. It lists every problem from `GET /problems`: spikes first, then rising, then by post_count. Each row shows the name (picked by language), posts · switch intent, trend, and a Spike/Rising badge, and links to `/problems/{id}`. It uses a copy of the Radar's "Top problems" row style, so the Radar itself is untouched.
2. Routing: the `/problems` route was added in `App.jsx`. The sidebar "Problems" item in `components/Layout.jsx` now links to `/problems`, keeps its count, and stays active on `/problems/*`. Strings `problems_list.*` are in both `en.json` and `ar.json`. No other screen changed.
3. Checked in English at 1440 px and in Arabic (RTL) at 390 px: 0 px horizontal overflow, 0 console errors, opened from the sidebar (via the drawer on phones). Clicking a row opens the problem tree.
4. `npm run build` passes. `infra/reset.py`, then backend (`LLM_CACHE_ONLY=true`, port 8000) and frontend. `python infra/e2e_demo.py --frontend-url http://localhost:5173 --api-url http://localhost:8000` → screens PASS, story PASS, ask PASS (exit 0).
5. Both servers stopped and `infra/reset.py` run (RESET OK). `infra/e2e_demo.py` does not visit `/problems` yet, because this task was limited to `frontend/`. Adding `("problems", "/problems")` to its SCREENS list is a one-line follow-up.
