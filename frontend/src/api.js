// API client. When the backend is down, the dashboard reads src/fixtures/problems.json (a copy of the real
// nlp/output/problems.json) and the UI shows an "offline" chip: never invented numbers.
import problemsFixture from "./fixtures/problems.json";

export const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
const WS = API.replace(/^http/, "ws");

const SUMMARY_FIELDS = ["id", "name_ar", "name_en", "root_cause", "post_count", "trend_pct",
  "switch_intent_pct", "spike", "level"];

function fallbackFor(path) {
  if (path === "/problems") {
    return problemsFixture.map((p) => Object.fromEntries(SUMMARY_FIELDS.map((k) => [k, p[k]])));
  }
  const one = path.match(/^\/problems\/([^/?]+)$/);
  if (one) {
    const p = problemsFixture.find((x) => x.id === one[1]);
    return p ? { ...p, example_posts: [] } : undefined;
  }
  if (path === "/stats") return { open_problems: problemsFixture.length, decisions_waiting: 0 };
  return undefined;
}

// Backend reachability, shown in the sidebar. "files" / "postgres" come from the X-Data-Source header.
let status = { online: null, source: null };
const listeners = new Set();
function setStatus(next) {
  if (next.online === status.online && next.source === status.source) return;
  status = next;
  listeners.forEach((fn) => fn(status));
}
export const getStatus = () => status;
export function onStatus(fn) { listeners.add(fn); return () => listeners.delete(fn); }

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(API + path, {
      headers: { "Content-Type": "application/json" },
      ...options,
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
  } catch (err) {
    setStatus({ online: false, source: "fixture" });
    const fb = fallbackFor(path);
    if (fb !== undefined) return fb;
    throw err;
  }
  setStatus({ online: true, source: res.headers.get("X-Data-Source") || status.source });
  if (!res.ok) {
    const error = new Error(`${res.status} ${path}`);
    error.status = res.status;
    throw error;
  }
  return res.json();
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
  latestNotification: (customerId) => request(`/customer/${customerId}/notifications/latest`),
};

// Open a WebSocket and call onMessage(json) per message. Returns a close function.
// reconnect: true reopens it after an unexpected close (1 s, 2 s, 4 s … max 10 s): onReconnecting() on each
// drop, onOpen(true) once it is back. Off by default: the trace socket replays its run from the start.
export function subscribe(path, onMessage, { onOpen, onClose, reconnect = false, onReconnecting } = {}) {
  let ws, timer, stopped = false, opened = false, attempt = 0;
  const connect = () => {
    ws = new WebSocket(WS + path);
    ws.onopen = () => { const again = opened; opened = true; attempt = 0; onOpen?.(again); };
    ws.onmessage = (e) => {
      const data = JSON.parse(e.data);
      if (data.type !== "ping") onMessage(data);
    };
    ws.onclose = (e) => {
      if (!reconnect || stopped) { onClose?.(e); return; }
      onReconnecting?.();
      timer = setTimeout(connect, Math.min(1000 * 2 ** attempt++, 10000));
    };
  };
  connect();
  return () => { stopped = true; clearTimeout(timer); ws.close(); };
}
