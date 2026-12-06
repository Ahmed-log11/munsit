// API client. Falls back to fixtures when the backend is down, so screens can be built anytime.
import problemFixture from "./fixtures/p_validity_28.json";

export const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
const WS = API.replace(/^http/, "ws");

const FALLBACK = {
  "/problems": [problemFixture],
  [`/problems/${problemFixture.id}`]: { ...problemFixture, example_posts: [] },
  "/stats": { posts: problemFixture.post_count, open_problems: 1, switch_pct: problemFixture.switch_intent_pct, decisions_waiting: 0 },
  "/briefing": [],
};

async function request(path, options = {}) {
  try {
    const res = await fetch(API + path, {
      headers: { "Content-Type": "application/json" },
      ...options,
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
    if (!res.ok) throw new Error(`${res.status} ${path}`);
    return await res.json();
  } catch (err) {
    if (path in FALLBACK) return FALLBACK[path];
    throw err;
  }
}

export const api = {
  problems: () => request("/problems"),
  problem: (id) => request(`/problems/${id}`),
  posts: (id, limit = 50) => request(`/problems/${id}/posts?limit=${limit}`),
  stats: () => request("/stats"),
  startRun: (id) => request(`/problems/${id}/run`, { method: "POST" }),
  decisions: (department) => request(`/decisions${department ? `?department=${department}` : ""}`),
  approve: (decisionId, decision, note) =>
    request(`/decisions/${decisionId}/approve`, { method: "POST", body: { decision, note } }),
  askPersona: (problem_id, segment, question) =>
    request("/personas/ask", { method: "POST", body: { problem_id, segment, question } }),
  ask: (question) => request("/ask", { method: "POST", body: { question } }),
  briefing: () => request("/briefing"),
  impact: (id) => request(`/impact/${id}`),
};

// Open a WebSocket and call onMessage(json) per message. Returns a close function.
export function subscribe(path, onMessage) {
  const ws = new WebSocket(WS + path);
  ws.onmessage = (e) => {
    const data = JSON.parse(e.data);
    if (data.type !== "ping") onMessage(data);
  };
  return () => ws.close();
}
