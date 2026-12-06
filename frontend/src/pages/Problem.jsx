import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api.js";
import Placeholder from "../components/Placeholder.jsx";

export default function Problem() {
  const { id } = useParams();
  const [problem, setProblem] = useState(null);
  useEffect(() => { api.problem(id).then(setProblem); }, [id]);

  return (
    <Placeholder title={problem?.name_ar ?? "Problem"} items={["Problem tree (sub-causes)", "Real Arabic quotes with source", "Segments", "Trend"]}>
      <pre className="text-xs bg-gray-50 p-3 overflow-auto" dir="ltr">{JSON.stringify(problem, null, 2)}</pre>
    </Placeholder>
  );
}
