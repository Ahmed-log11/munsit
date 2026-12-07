import { Link, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import { BackArrow, Empty } from "./components/ui.jsx";
import { useT } from "./i18n/index.jsx";
import Agents from "./pages/Agents.jsx";
import Ask from "./pages/Ask.jsx";
import Decisions from "./pages/Decisions.jsx";
import Impact from "./pages/Impact.jsx";
import Landing from "./pages/Landing.jsx";
import Persona from "./pages/Persona.jsx";
import Phone from "./pages/Phone.jsx";
import Posts from "./pages/Posts.jsx";
import Problem from "./pages/Problem.jsx";
import ProblemsList from "./pages/ProblemsList.jsx";
import RadarPage from "./pages/Radar.jsx";

function NotFound() {
  const { t } = useT();
  return (
    <Empty title={t("common.not_found")}>
      <Link to="/radar" className="inline-flex items-center gap-1 font-semibold text-link hover:underline"><BackArrow /> {t("nav.radar")}</Link>
    </Empty>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/welcome" element={<Navigate to="/" replace />} />
      <Route path="/phone/:customerId" element={<Phone />} />
      <Route element={<Layout />}>
        <Route path="/radar" element={<RadarPage />} />
        <Route path="/problems" element={<ProblemsList />} />
        <Route path="/problems/:id" element={<Problem />} />
        <Route path="/problems/:id/posts" element={<Posts />} />
        <Route path="/agents/:id" element={<Agents />} />
        <Route path="/persona/:id/:segment" element={<Persona />} />
        <Route path="/decisions" element={<Decisions />} />
        <Route path="/impact/:id" element={<Impact />} />
        <Route path="/ask" element={<Ask />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
