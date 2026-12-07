// One live agents run per problem, kept outside React so navigating away and back keeps the meeting.
import { useEffect, useState } from "react";
import { api, subscribe } from "../api.js";

const runs = {}; // problemId -> { runId, events, state: idle|starting|live|waiting|closed|error, card }
const listeners = new Set();
const emit = () => listeners.forEach((fn) => fn());

export async function startRun(problemId) {
  const cur = runs[problemId];
  if (cur && ["starting", "live"].includes(cur.state)) return;
  runs[problemId] = { runId: null, events: [], state: "starting", card: null };
  emit();
  try {
    const { run_id } = await api.startRun(problemId);
    const run = { ...runs[problemId], runId: run_id, state: "live" };
    runs[problemId] = run;
    emit();
    subscribe(`/runs/${run_id}/trace`, (e) => {
      const r = runs[problemId];
      if (!r || r.runId !== run_id) return;
      const next = { ...r, events: [...r.events, e] };
      if (e.type === "decision_card") next.card = e.card;
      if (e.type === "waiting_approval") next.state = "waiting";
      runs[problemId] = next;
      emit();
    }, {
      onClose: () => {
        const r = runs[problemId];
        if (r?.runId === run_id && r.state === "live") { runs[problemId] = { ...r, state: "closed" }; emit(); }
      },
    });
  } catch {
    runs[problemId] = { runId: null, events: [], state: "error", card: null };
    emit();
  }
}

export function useRun(problemId) {
  const [, force] = useState(0);
  useEffect(() => { const fn = () => force((n) => n + 1); listeners.add(fn); return () => listeners.delete(fn); }, []);
  return runs[problemId] || { runId: null, events: [], state: "idle", card: null };
}

// ---- derive the meeting from the trace ----
export const DEPARTMENTS = ["network", "product", "digital", "marketing", "care"];

export function routedDepartments(events) {
  const routed = events.find((e) => e.type === "routed");
  if (!routed) return null;
  const m = routed.message.match(/Routing to ([a-z_,\s]+?)(?::|$)/i);
  return m ? m[1].split(",").map((s) => s.trim().toLowerCase()).filter((d) => DEPARTMENTS.includes(d)) : [];
}

// Cost the agents put at the end of a proposal message: "... (0.25 SAR/user)"
export function splitCost(message) {
  const m = message?.match(/^(.*)\s\(([\d.]+) SAR\/user\)\s*$/s);
  return m ? { text: m[1], cost: Number(m[2]) } : { text: message, cost: null };
}

export function participantStatus(events) {
  const routed = routedDepartments(events);
  const done = events.some((e) => e.type === "decision_card");
  const status = {};
  for (const d of DEPARTMENTS) {
    const own = events.filter((e) => e.agent === d);
    const last = [...own].reverse().find((e) => ["proposal", "revise"].includes(e.type));
    if (!routed) status[d] = "waiting";
    else if (!routed.includes(d)) status[d] = "not_needed";
    else if (done && last) status[d] = "reviewed";
    else if (last?.type === "revise") status[d] = "revising";
    else if (last?.type === "proposal") status[d] = "proposed";
    else status[d] = "routed";
  }
  const fin = events.filter((e) => e.agent === "finance");
  status.finance = done ? "reviewed" : fin.some((e) => e.type === "critique") ? "pushing_back" : fin.length ? "reviewing" : "waiting";
  return status;
}
