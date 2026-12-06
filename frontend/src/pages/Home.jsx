import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import Placeholder from "../components/Placeholder.jsx";

export default function Home() {
  const [problems, setProblems] = useState([]);
  useEffect(() => { api.problems().then(setProblems); }, []);

  return (
    <Placeholder
      title="Home"
      items={["Live map from WS /feed", "Spike alert", "Top problems", "Sources", "Ask Munsit box + chart", "Morning briefing"]}
    >
      {problems.map((p) => (
        <Link key={p.id} to={`/problems/${p.id}`} className="block border rounded p-3 mb-2">
          {p.name_ar} · {p.post_count} · {p.spike ? "spike" : ""}
        </Link>
      ))}
    </Placeholder>
  );
}
