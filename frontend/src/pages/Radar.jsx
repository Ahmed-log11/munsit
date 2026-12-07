// 2 · Pain radar (Figma 11:115): Ask Munsit, Live listening radar with the spike alert, Top problems,
// Morning briefing, Listening-to bar. Every number from /problems, /stats, /briefing.
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { LogoEar, SendIcon } from "../components/icons.jsx";
import { Arrow, Button, Chip, Dot, ErrorState, Spinner } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { focusProblem, useAppData } from "../lib/AppData.jsx";
import { num, pct, signedPct } from "../lib/format.js";
import { useApi } from "../lib/useApi.js";

export const ASK_SUGGESTIONS = [
  "What is the biggest problem and which operator has it most?",
  "وش نسبة اللي يبون يحولون بسبب الشبكة؟",
];
const SOURCE_ORDER = ["google_play", "app_store", "youtube", "x_api"];

function AskCard() {
  const { t } = useT();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const go = (text) => text.trim() && navigate(`/ask?q=${encodeURIComponent(text.trim())}`);
  return (
    <section className="bg-surface border border-tint-border rounded-2xl p-6 flex flex-col gap-3">
      <form className="flex items-center gap-4" onSubmit={(e) => { e.preventDefault(); go(q); }}>
        <span className="max-sm:hidden"><LogoEar size={48} /></span>
        <div className="flex-1 min-w-0 flex items-center gap-2 bg-bg border-[1.5px] border-accent rounded-lg ps-4 sm:ps-6 pe-3 py-3">
          <input value={q} onChange={(e) => setQ(e.target.value)} dir={q ? "auto" : undefined} placeholder={t("radar.ask_placeholder")}
            aria-label={t("radar.ask_title")}
            className="flex-1 min-w-0 bg-transparent text-body sm:text-lead text-ink placeholder:text-ink-3 outline-none" />
          <button type="submit" aria-label={t("radar.ask_button")} disabled={!q.trim()}
            className="size-12 grid place-items-center rounded-md bg-accent text-on-accent hover:bg-accent-hover disabled:opacity-40 shrink-0">
            <SendIcon />
          </button>
        </div>
      </form>
      <div className="flex flex-wrap gap-2 sm:ps-16">
        {ASK_SUGGESTIONS.map((s) => (
          <button key={s} type="button" onClick={() => go(s)} dir="auto"><Chip className="max-sm:whitespace-normal max-sm:text-start">{s}</Chip></button>
        ))}
      </div>
    </section>
  );
}

const BUBBLE_FILLS = ["var(--chart-500)", "var(--chart-400)", "var(--chart-300)", "var(--accent-deep)"];

function LiveRadar({ problems, focus, quotes }) {
  const { t, pick } = useT();
  const navigate = useNavigate();
  const size = 600, c = 300, maxR = 280;
  const maxPct = Math.max(...problems.map((p) => p.switch_intent_pct || 0), 1);
  const scale = Math.ceil(maxPct / 2) * 2 + 2;
  const maxPosts = Math.max(...problems.map((p) => p.post_count || 0), 1);
  const sorted = [...problems].sort((a, b) => b.post_count - a.post_count);
  const pos = sorted.map((p, i) => {
    const angle = (-90 + 40 + (360 / sorted.length) * i) * (Math.PI / 180);
    const dist = 40 + (maxR - 70) * (1 - Math.min(1, (p.switch_intent_pct || 0) / scale)); // closer = more may leave
    const r = 14 + 26 * Math.sqrt(p.post_count / maxPosts);
    return { p, x: c + dist * Math.cos(angle), y: c + dist * Math.sin(angle), r, fill: BUBBLE_FILLS[i % BUBBLE_FILLS.length] };
  });
  const toPct = (v) => `${(v / size) * 100}%`;
  return (
    <div className="relative w-full aspect-square max-w-[600px] mx-auto" dir="ltr">
      <svg viewBox={`0 0 ${size} ${size}`} className="absolute inset-0 w-full h-full" role="img" aria-label={t("radar.aria")}>
        {[300, 220, 150, 80].map((r) => <circle key={r} cx={c} cy={c} r={r} fill="none" stroke="var(--band)" strokeWidth="1.5" />)}
        <line x1={c} y1="0" x2={c} y2={size} stroke="var(--band)" />
        <line x1="0" y1={c} x2={size} y2={c} stroke="var(--band)" />
        {pos.map(({ p, x, y, r, fill }) => {
          const spike = p.level === "spike";
          return (
            <g key={p.id} className="cursor-pointer" tabIndex={0} role="link" aria-label={pick(p, "name")}
              onClick={() => navigate(`/problems/${p.id}`)} onKeyDown={(e) => e.key === "Enter" && navigate(`/problems/${p.id}`)}>
              <title>{`${pick(p, "name")} · ${num(p.post_count)} · ${pct(p.switch_intent_pct)}`}</title>
              {spike && <circle cx={x} cy={y} r={r + 22} fill="var(--spike-bg)" />}
              {spike && <circle cx={x} cy={y} r={r + 12} fill="none" stroke="var(--spike)" strokeWidth="2" className="live-dot" />}
              <circle cx={x} cy={y} r={r} fill={spike ? "var(--accent)" : fill} />
            </g>
          );
        })}
      </svg>
      {pos.map(({ p, x, y, r }) => (p.level === "spike" ? (
        <Link key={p.id} to={`/problems/${p.id}`} className="absolute bg-spike text-on-accent rounded-md px-3 py-2 max-sm:px-2 max-sm:py-1 flex flex-col gap-1 max-w-[46%] z-10 shadow-lg"
          style={{ left: toPct(Math.min(x + r + 14, size * 0.54)), top: toPct(Math.max(y - r - 50, 4)) }}>
          <span className="text-label font-semibold max-sm:text-caption max-sm:truncate" dir="auto">{pick(p, "name")}<span className="max-sm:hidden"> · {t("radar.may_leave", { n: pct(p.switch_intent_pct) })}</span></span>
          <span className="text-caption max-sm:hidden">▲ {p.trend_pct != null ? `${signedPct(p.trend_pct)} · ` : ""}{t("radar.spiking_now")}</span>
        </Link>
      ) : (
        <span key={p.id} className="absolute text-caption text-on-band-muted whitespace-nowrap truncate max-w-[26%] pointer-events-none rounded px-1 bg-band-deep/70 max-sm:hidden" dir="auto"
          style={x > size * 0.55 ? { right: toPct(size - x + r + 6), top: toPct(y - 8) } : { left: toPct(x + r + 6), top: toPct(y - 8) }}>
          {pct(p.switch_intent_pct)} · {pick(p, "short") || pick(p, "name")}
        </span>
      )))}
      {quotes.map((q, i) => (
        <Link key={q.id} to={`/problems/${focus.id}`} className="absolute bg-surface rounded-full px-3 py-2 flex items-center gap-2 max-w-[44%] shadow"
          style={{ left: "1%", top: i === 0 ? "16%" : "44%" }}>
          <Dot size={8} />
          <span dir="auto" className="text-label text-ink truncate">{q.text}</span>
        </Link>
      ))}
    </div>
  );
}

export default function RadarPage() {
  const { t, pick } = useT();
  const { stats } = useAppData();
  const problems = useApi(() => api.problems(), []);
  const briefing = useApi(() => api.briefing(), []);
  const list = problems.data || [];
  const focus = list.find((p) => p.level === "spike") ? focusProblem(list) : null;
  const focusFull = useApi(() => (focus ? api.problem(focus.id) : Promise.resolve(null)), [focus?.id]);

  if (problems.loading && !problems.data) return <Spinner />;
  if (problems.error) return <ErrorState error={problems.error} onRetry={problems.reload} />;

  const top = [...list].sort((a, b) => b.post_count - a.post_count);
  const byId = Object.fromEntries(list.map((p) => [p.id, p]));
  const quotes = (focusFull.data?.example_posts || []).filter((p) => p.text.length <= 70).slice(0, 2);
  const sources = stats?.posts_total_by_source
    ? [...SOURCE_ORDER.filter((s) => s in stats.posts_total_by_source), ...Object.keys(stats.posts_total_by_source).filter((s) => !SOURCE_ORDER.includes(s))]
    : [];

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-h1 font-bold text-ink">{t("radar.title")}</h1>
        {stats?.posts_total != null && (
          <div className="flex items-center gap-2 text-body text-ink-3"><Dot />{t("radar.status", { n: num(stats.posts_total) })}</div>
        )}
      </header>

      <AskCard />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px] items-start">
        <section className="bg-band-deep rounded-2xl p-6 flex flex-col gap-4 overflow-hidden">
          <div className="flex flex-col gap-1">
            <h2 className="text-h3 font-semibold text-on-accent">{t("radar.live_title")}</h2>
            <p className="text-caption text-on-band-muted">{t("radar.live_hint")}</p>
          </div>
          <LiveRadar problems={list} focus={focus} quotes={focus ? quotes : []} />
          {list.filter((p) => p.level === "spike").map((p) => (
            <div key={p.id} className="bg-spike-bg border border-spike-border rounded-lg px-6 py-4 flex flex-wrap items-center gap-4">
              <Dot tone="spike" size={12} pulse />
              <div className="flex-1 min-w-[200px] flex flex-col gap-1">
                <span className="text-body font-semibold text-ink" dir="auto">{t("radar.spike_title", { name: pick(p, "name") })}</span>
                <span className="text-small text-ink-2">{t("radar.spike_detail", { posts: num(p.post_count), pct: pct(p.switch_intent_pct) })}</span>
              </div>
              <Button variant="spike" size="sm" to={`/problems/${p.id}`}>{t("radar.open_problem")} <Arrow /></Button>
            </div>
          ))}
        </section>

        <div className="flex flex-col gap-6">
          <section className="bg-surface border border-line rounded-xl px-6 pt-6 pb-4 flex flex-col gap-1">
            <div className="flex items-center justify-between mb-2">
              <h2 className="text-h3 font-semibold text-ink">{t("radar.top_title")}</h2>
              <span className="text-caption text-ink-3">{t("radar.top_meta")}</span>
            </div>
            {top.slice(0, 5).map((p, i) => (
              <Link key={p.id} to={`/problems/${p.id}`} className={`flex gap-3 p-3 rounded-md ${i === 0 ? "bg-tint" : "hover:bg-tint"}`}>
                <span className={`size-6 shrink-0 rounded-full grid place-items-center text-caption num ${i === 0 ? "bg-accent text-on-accent" : "bg-tint-2 text-on-tint"}`}>{i + 1}</span>
                <div className="flex-1 min-w-0 flex flex-col gap-1">
                  <span className={`text-small text-ink ${i === 0 ? "font-semibold" : ""}`} dir="auto">{pick(p, "name")}</span>
                  <span className="flex flex-wrap gap-2 text-caption">
                    <span className="text-ink-3 num">{num(p.post_count)} · {pct(p.switch_intent_pct)}</span>
                    {p.trend_pct != null && (
                      <span className={`num ${p.trend_pct > 0 ? "text-spike-ink" : "text-fixed-ink"}`}>{p.trend_pct > 0 ? "▲" : "▼"} {pct(Math.abs(p.trend_pct))}</span>
                    )}
                    {p.level === "spike" && <span className="text-spike-ink font-semibold">▲ {t("level.spike")}</span>}
                  </span>
                </div>
              </Link>
            ))}
          </section>

          {briefing.data?.length > 0 && (
            <section className="bg-band rounded-xl p-6 flex flex-col gap-3">
              <span className="text-label font-semibold text-chart-300 uppercase">{t("radar.briefing_label")}</span>
              <h2 className="text-h3 font-semibold text-on-accent">{t("radar.briefing_title", { n: briefing.data.length })}</h2>
              {briefing.data.map((b, i) => (
                <Link key={i} to={`/problems/${b.problem_id}`} className="flex gap-2 items-start group">
                  <span aria-hidden className="size-2 rounded-full bg-voice mt-2 shrink-0" />
                  <span className="text-small text-on-band-muted group-hover:text-on-accent" dir="auto">
                    {pick(b, "title")}{byId[b.problem_id] ? "" : ""}
                  </span>
                </Link>
              ))}
            </section>
          )}
        </div>
      </div>

      {stats && (
        <section className="bg-surface border border-line rounded-lg px-6 py-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-label font-semibold text-ink-3">{t("radar.listening_title")}</span>
            {sources.map((s) => (
              <Chip key={s} tone="neutral">{t(`source.${s}`)} <span className="num">{num(stats.posts_total_by_source[s])}</span></Chip>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {stats.open_problems != null && <Chip>{t("radar.open_problems", { n: num(stats.open_problems) })}</Chip>}
            {stats.switch_pct != null && <Chip>{t("radar.may_leave_all", { n: pct(stats.switch_pct) })}</Chip>}
            <Button to="/decisions">{t("radar.decisions_waiting", { n: num(stats.decisions_waiting || 0) })} <Arrow /></Button>
          </div>
        </section>
      )}
    </div>
  );
}
