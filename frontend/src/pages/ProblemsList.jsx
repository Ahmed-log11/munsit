// All problems (/problems): every problem from GET /problems, spikes first, then by post count.
// Rows use the same style as the Radar's "Top problems" list; each one opens /problems/{id}.
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { ErrorState, PageHeader, Spinner } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { num, pct } from "../lib/format.js";
import { useApi } from "../lib/useApi.js";

const LEVEL_ORDER = { spike: 0, rising: 1 };

export default function ProblemsList() {
  const { t, pick } = useT();
  const problems = useApi(() => api.problems(), []);

  if (problems.loading && !problems.data) return <Spinner />;
  if (problems.error) return <ErrorState error={problems.error} onRetry={problems.reload} />;

  const list = [...(problems.data || [])].sort((a, b) =>
    (LEVEL_ORDER[a.level] ?? 2) - (LEVEL_ORDER[b.level] ?? 2) || (b.post_count || 0) - (a.post_count || 0));

  return (
    <>
      <PageHeader title={t("problems_list.title")} subtitle={t("problems_list.subtitle", { n: num(list.length) })} />
      <section className="bg-surface border border-line rounded-xl px-4 sm:px-6 pt-6 pb-4 flex flex-col gap-1 max-w-[920px]">
        <div className="flex items-center justify-between mb-2 px-3 sm:px-0">
          <h2 className="text-h3 font-semibold text-ink">{t("problems_list.list_title")}</h2>
          <span className="text-caption text-ink-3">{t("radar.top_meta")}</span>
        </div>
        {list.map((p, i) => (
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
                {p.level === "rising" && <span className="text-voice-ink font-semibold">▲ {t("level.rising")}</span>}
              </span>
            </div>
          </Link>
        ))}
      </section>
    </>
  );
}
