// 3 · Problem tree (Figma 130:1309). "In one line" banner hidden: no backend field yet.
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { DailyChart } from "../components/charts.jsx";
import { Arrow, Bar, Button, Chip, ErrorState, PageHeader, Spinner } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { num, pct, shortDate } from "../lib/format.js";
import { rememberPosts } from "../lib/posts.js";
import { useApi } from "../lib/useApi.js";

export const PERSONA_SEGMENTS = ["student", "driver", "visitor"];
export const OPERATORS = { stc: "stc", mobily: "Mobily", zain: "Zain", virgin: "Virgin Mobile" };

function Tree({ problem }) {
  const { t, pick } = useT();
  const subs = [...(problem.sub_causes || [])].sort((a, b) => b.post_count - a.post_count);
  const max = Math.max(...subs.map((s) => s.post_count), 1);
  const cols = Math.min(subs.length, 3);
  return (
    <div className="flex flex-col items-center">
      <div className="bg-accent text-on-accent rounded-md px-6 py-3 text-h3 font-semibold text-center max-w-full" dir="auto">{pick(problem, "name")}</div>
      {subs.length > 0 && (
        <>
          <div aria-hidden className="w-px h-6 bg-tint-border" />
          <div className="w-full grid gap-4" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {subs.map((s, i) => (
              <div key={s.cluster_id || s.name_en} className="relative pt-6">
                <span aria-hidden className="absolute top-0 start-1/2 w-px h-6 bg-tint-border" />
                {i < cols && <span aria-hidden className={`absolute top-0 h-px bg-tint-border ${i === 0 ? "start-1/2 end-[-8px]" : i === cols - 1 ? "start-[-8px] end-1/2" : "start-[-8px] end-[-8px]"}`} />}
                <div className={`rounded-md border p-4 h-full flex flex-col gap-3 ${s.level === "spike" ? "bg-tint border-accent" : "bg-surface border-tint-border"}`}>
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-body font-semibold text-ink" dir="auto">{pick(s, "name")}</span>
                    {s.level === "spike" && <Chip tone="spike">▲</Chip>}
                  </div>
                  <Bar value={s.post_count} max={max} />
                  <span className="text-small text-ink-2">
                    {t("problem.posts_n", { n: num(s.post_count) })}
                    {s.switch_intent_pct != null && ` · ${t("problem.may_leave", { n: pct(s.switch_intent_pct) })}`}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

export default function Problem() {
  const { id } = useParams();
  const { t, pick, lang } = useT();
  const { data: p, error, loading, reload } = useApi(() => api.problem(id).then((x) => { rememberPosts(x.example_posts); return x; }), [id]);
  if (loading && !p) return <Spinner />;
  if (error) return <ErrorState error={error} onRetry={reload} />;

  const segments = Object.entries(p.segments || {}).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
  const days = p.daily_counts?.length || 0;
  const voices = (p.example_posts || []).slice(0, 3);

  return (
    <>
      <PageHeader title={pick(p, "name")} back={{ to: "/radar", label: t("nav.radar") }}
        actions={<Button to={`/agents/${id}?start=1`}>{t("problem.send_agents")} <Arrow /></Button>}>
        <div className="mt-3 flex flex-wrap gap-2">
          <Chip tone="neutral">{t("problem.posts_n", { n: num(p.post_count) })}</Chip>
          {p.trend_pct != null && <Chip tone={p.trend_pct > 0 ? "spike" : "fixed"}>{p.trend_pct > 0 ? "▲" : "▼"} {t("problem.trend", { n: pct(Math.abs(p.trend_pct)) })}</Chip>}
          {p.level === "spike" && <Chip tone="spike">▲ {t("level.spike")}</Chip>}
          {p.level === "rising" && <Chip tone="voice">▲ {t("level.rising")}</Chip>}
          {p.switch_intent_pct != null && <Chip tone="neutral">{t("problem.may_leave", { n: pct(p.switch_intent_pct) })}</Chip>}
        </div>
      </PageHeader>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px] items-start">
        <div className="flex flex-col gap-6 min-w-0">
          <section className="bg-surface border border-line rounded-xl p-6">
            <h2 className="text-h3 font-semibold text-ink mb-6">{t("problem.tree_title")}</h2>
            <Tree problem={p} />
          </section>
          {days > 0 && (
            <section className="bg-surface border border-line rounded-xl p-6">
              <div className="flex flex-wrap items-baseline justify-between gap-2 mb-4">
                <h2 className="text-h3 font-semibold text-ink">{t("problem.chart_title", { n: days })}</h2>
                <span className="text-caption text-ink-3">{t("problem.chart_hint", { n: days })}</span>
              </div>
              <DailyChart data={p.daily_counts} />
            </section>
          )}
        </div>

        <div className="flex flex-col gap-6">
          {voices.length > 0 && (
            <section className="bg-surface border border-line rounded-xl p-6 flex flex-col gap-3">
              <h2 className="text-h3 font-semibold text-ink mb-1">{t("problem.voices_title")}</h2>
              {voices.map((v) => (
                <div key={v.id} className="bg-tint rounded-md p-4 flex flex-col gap-2">
                  <p dir="auto" className="text-body text-ink line-clamp-4">{v.text}</p>
                  <span className="text-caption text-ink-3">
                    {t(`source.${v.source}`)}{OPERATORS[v.operator] ? ` · ${OPERATORS[v.operator]}` : ""}{v.date ? ` · ${shortDate(v.date, lang)}` : ""}
                    {v.switch_intent ? ` · ${t("post.switch")}` : ""}
                  </span>
                </div>
              ))}
              <Link to={`/problems/${id}/posts`} className="text-small font-semibold text-link hover:underline">
                {t("problem.see_all", { n: num(p.post_count) })}
              </Link>
            </section>
          )}

          <section className="bg-surface border border-line rounded-xl p-6 flex flex-col gap-3">
            <h2 className="text-h3 font-semibold text-ink">{t("problem.affected_title")}</h2>
            {p.silent_customers != null && (
              <p className="text-small text-ink-2"><span className="font-semibold text-ink num">{num(p.silent_customers)}</span> {t("problem.silent_hint")}</p>
            )}
            {segments.map(([seg, share]) => (
              <div key={seg} className="flex flex-col gap-2">
                <div className="flex justify-between text-small">
                  <span className="text-ink">{t(`segment_plural.${seg}`)}</span>
                  <span className="font-semibold text-ink num">{pct(share * 100, 0)}</span>
                </div>
                <Bar value={share} max={1} />
              </div>
            ))}
            <Button variant="secondary" className="mt-2 w-full" to={`/persona/${id}/${PERSONA_SEGMENTS.find((s) => p.segments?.[s] > 0) || "student"}`}>
              {t("problem.talk_to_customers")} <Arrow />
            </Button>
          </section>
        </div>
      </div>
    </>
  );
}
