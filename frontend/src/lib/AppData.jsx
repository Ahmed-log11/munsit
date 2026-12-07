// Shared, refreshed data for the shell: stats (nav counts, sources) and the problem list.
import { createContext, useContext, useEffect, useState } from "react";
import { api, getStatus, onStatus } from "../api.js";

const Ctx = createContext({ stats: null, problems: null, status: getStatus(), refresh: () => {} });

export function AppDataProvider({ children }) {
  const [stats, setStats] = useState(null);
  const [problems, setProblems] = useState(null);
  const [status, setStatus] = useState(getStatus());
  const [tick, setTick] = useState(0);

  useEffect(() => onStatus(setStatus), []);
  useEffect(() => {
    let alive = true;
    api.stats().then((s) => alive && setStats(s)).catch(() => {});
    api.problems().then((p) => alive && setProblems(p)).catch(() => {});
    const id = setInterval(() => api.stats().then((s) => alive && setStats(s)).catch(() => {}), 8000);
    return () => { alive = false; clearInterval(id); };
  }, [tick]);

  return <Ctx.Provider value={{ stats, problems, status, refresh: () => setTick((n) => n + 1) }}>{children}</Ctx.Provider>;
}

export const useAppData = () => useContext(Ctx);

// The problem the demo story follows: the spiking one, else the biggest.
export function focusProblem(problems) {
  if (!problems?.length) return null;
  return problems.find((p) => p.level === "spike") || [...problems].sort((a, b) => b.post_count - a.post_count)[0];
}
