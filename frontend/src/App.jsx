import { NavLink, Route, Routes } from "react-router-dom";
import Landing from "./pages/Landing.jsx";
import Home from "./pages/Home.jsx";
import Problem from "./pages/Problem.jsx";
import Agents from "./pages/Agents.jsx";
import Persona from "./pages/Persona.jsx";
import Decision from "./pages/Decision.jsx";
import Impact from "./pages/Impact.jsx";
import Phone from "./pages/Phone.jsx";

// Dev navigation only: replace with the designer's navigation.
const LINKS = [
  ["/", "Landing"], ["/home", "Home"], ["/problems/p_validity_28", "Problem"],
  ["/agents/p_validity_28", "Agents"], ["/persona/p_validity_28", "Persona"],
  ["/decision", "Decision"], ["/impact/p_validity_28", "Impact"], ["/phone/c_0001", "Phone"],
];

export default function App() {
  return (
    <div className="min-h-screen">
      <nav className="flex gap-3 p-3 text-sm border-b" dir="ltr">
        {LINKS.map(([to, label]) => (
          <NavLink key={to} to={to} className={({ isActive }) => (isActive ? "font-bold" : "")}>
            {label}
          </NavLink>
        ))}
      </nav>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/home" element={<Home />} />
        <Route path="/problems/:id" element={<Problem />} />
        <Route path="/agents/:id" element={<Agents />} />
        <Route path="/persona/:id" element={<Persona />} />
        <Route path="/decision" element={<Decision />} />
        <Route path="/impact/:id" element={<Impact />} />
        <Route path="/phone/:customerId" element={<Phone />} />
      </Routes>
    </div>
  );
}
