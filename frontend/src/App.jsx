import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import { Empty } from "./components/ui.jsx";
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
import RadarPage from "./pages/Radar.jsx";

function NotFound() {
  const { t } = useT();
  return <Empty title={t("common.not_found")} />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/welcome" element={<Landing />} />
      <Route path="/phone/:customerId" element={<Phone />} />
      <Route element={<Layout />}>
        <Route index element={<RadarPage />} />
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
