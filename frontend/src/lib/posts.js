// Look up post texts by id (persona citations, decision evidence, Ask Munsit). The API returns ids only in
// those places, so we index the posts the API does return: each problem's example_posts + its latest 100 posts.
import { useEffect, useState } from "react";
import { api } from "../api.js";

const index = new Map();
const loadedProblems = new Set();
let allLoading = null;

function add(posts) { (posts || []).forEach((p) => p?.id && index.set(p.id, p)); }

async function loadProblem(id) {
  if (loadedProblems.has(id)) return;
  loadedProblems.add(id);
  const [full, latest] = await Promise.allSettled([api.problem(id), api.posts(id, 100)]);
  if (full.status === "fulfilled") add(full.value.example_posts);
  if (latest.status === "fulfilled") add(latest.value);
}

async function loadAll() {
  if (!allLoading) {
    allLoading = api.problems().then((ps) => Promise.all(ps.map((p) => loadProblem(p.id)))).catch(() => {});
  }
  return allLoading;
}

// usePostLookup(ids, problemId?) -> { [id]: post } ; loads the given problem first, then everything if needed.
export function usePostLookup(ids, problemId) {
  const key = (ids || []).join(",");
  const [map, setMap] = useState({});
  useEffect(() => {
    let alive = true;
    const wanted = key ? key.split(",") : [];
    const publish = () => alive && setMap(Object.fromEntries(wanted.filter((i) => index.has(i)).map((i) => [i, index.get(i)])));
    (async () => {
      if (!wanted.length) return publish();
      if (problemId) await loadProblem(problemId).catch(() => {});
      publish();
      if (wanted.some((i) => !index.has(i))) { await loadAll(); publish(); }
    })();
    return () => { alive = false; };
  }, [key, problemId]);
  return map;
}

export function rememberPosts(posts) { add(posts); }
