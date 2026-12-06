import { useState } from "react";
import { useParams } from "react-router-dom";
import { api, subscribe } from "../api.js";
import Placeholder from "../components/Placeholder.jsx";

export default function Agents() {
  const { id } = useParams();
  const [events, setEvents] = useState([]);

  async function run() {
    setEvents([]);
    const { run_id } = await api.startRun(id);
    subscribe(`/runs/${run_id}/trace`, (e) => setEvents((prev) => [...prev, e]));
  }

  return (
    <Placeholder title="Agents" items={["Coordinator", "5 department agents", "Finance critic pushing back", "Live trace"]}>
      <button onClick={run} className="border rounded px-4 py-2 mb-4">Run agents</button>
      <ol className="space-y-1 text-sm" dir="ltr">
        {events.map((e, i) => (
          <li key={i}><b>{e.agent}</b> · {e.type} · {e.message}</li>
        ))}
      </ol>
    </Placeholder>
  );
}
