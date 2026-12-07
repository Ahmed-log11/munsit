// App shell = Figma "Sidebar" component (248px, white surface) + main column (40/32 padding).
// Below 1024px the sidebar becomes a drawer opened from a top bar.
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useT } from "../i18n/index.jsx";
import { focusProblem, useAppData } from "../lib/AppData.jsx";
import { num } from "../lib/format.js";
import { LogoEar, Wordmark } from "./icons.jsx";
import { Dot, LanguageToggle, ThemeToggle } from "./ui.jsx";

export function Brand({ to = "/radar" }) {
  return (
    <Link to={to} className="flex items-center gap-3 px-2 text-brand" aria-label="منصت">
      <LogoEar size={36} />
      <Wordmark className="h-4 w-auto" />
    </Link>
  );
}

function NavItem({ to, label, count, end, match }) {
  const location = useLocation();
  return (
    <NavLink to={to} end={end}
      className={({ isActive }) => {
        const active = match ? match(location.pathname) : isActive;
        return `group flex items-center gap-3 p-3 rounded-md transition-colors ${active ? "bg-tint-2 active" : "hover:bg-tint"}`;
      }}>
      {({ isActive }) => {
        const active = match ? match(location.pathname) : isActive;
        return (
          <>
            <span aria-hidden className={`size-2 rounded-full ${active ? "bg-accent" : "bg-chart-300"}`} />
            <span className={`flex-1 text-small font-semibold ${active ? "text-on-tint" : "text-ink-2"}`}>{label}</span>
            {count != null && <span className="text-caption text-ink-3 num">{num(count)}</span>}
          </>
        );
      }}
    </NavLink>
  );
}

function SidebarContent() {
  const { t } = useT();
  const { stats, problems, status } = useAppData();
  const focus = focusProblem(problems);
  const sources = stats?.posts_total_by_source ? Object.keys(stats.posts_total_by_source).length : null;
  const fid = focus?.id;
  return (
    <div className="flex flex-col h-full gap-6 px-4 py-6">
      <Brand />
      {sources != null && (
        <div className="flex items-center gap-3 p-3 rounded-md bg-tint">
          <Dot pulse />
          <span className="text-label font-semibold text-on-tint">{t("nav.listening", { n: sources })}</span>
        </div>
      )}
      <nav className="flex flex-col gap-1" aria-label={t("nav.aria")}>
        <NavItem to="/radar" end label={t("nav.radar")} match={(p) => p === "/radar" || p.startsWith("/ask")} />
        {fid && <NavItem to={`/problems/${fid}`} label={t("nav.problems")} count={stats?.open_problems ?? problems?.length}
          match={(p) => p.startsWith("/problems")} />}
        {fid && <NavItem to={`/agents/${fid}`} label={t("nav.agents")} match={(p) => p.startsWith("/agents")} />}
        {fid && <NavItem to={`/persona/${fid}/student`} label={t("nav.personas")} match={(p) => p.startsWith("/persona")} />}
        <NavItem to="/decisions" label={t("nav.decisions")} count={stats?.decisions_waiting || null} />
        {fid && <NavItem to={`/impact/${fid}`} label={t("nav.impact")} match={(p) => p.startsWith("/impact")} />}
      </nav>
      <div className="flex-1" />
      {status.online === false && (
        <div className="rounded-md bg-spike-bg text-spike-ink text-caption px-3 py-2">{t("nav.offline")}</div>
      )}
      <div className="flex items-center justify-between px-3">
        <span className="text-small text-ink-3">{t("nav.language")}</span>
        <LanguageToggle />
      </div>
      <div className="flex items-center justify-between px-3">
        <span className="text-small text-ink-3">{t("nav.theme")}</span>
        <ThemeToggle />
      </div>
    </div>
  );
}

export default function Layout() {
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);

  return (
    <div className="min-h-screen bg-bg lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
      <aside className="hidden lg:block sticky top-0 h-screen overflow-y-auto bg-surface border-e border-line">
        <SidebarContent />
      </aside>

      <div className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 h-16 bg-surface border-b border-line">
        <Brand />
        <button type="button" onClick={() => setOpen(true)} aria-label={t("nav.open_menu")}
          className="size-10 grid place-items-center rounded-md text-ink hover:bg-tint">
          <span aria-hidden className="text-xl">☰</span>
        </button>
      </div>
      {open && (
        <div className="lg:hidden fixed inset-0 z-40 bg-black/50" onClick={() => setOpen(false)}>
          <aside className="absolute inset-y-0 start-0 w-[280px] bg-surface" onClick={(e) => e.stopPropagation()}>
            <SidebarContent />
          </aside>
        </div>
      )}

      <main className="min-w-0 px-4 sm:px-6 lg:px-10 py-6 lg:py-8 max-w-[1280px] w-full">
        <Outlet />
      </main>
    </div>
  );
}
