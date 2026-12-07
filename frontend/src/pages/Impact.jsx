// 7 · Impact (Figma 16:401). The "after" line is a projection when the API says after_simulated, and is labelled so.
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { ImpactChart } from "../components/charts.jsx";
import { LogoEar } from "../components/icons.jsx";
import { Arrow, BackArrow, Button, Chip, ErrorState, Spinner } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { longDate, num } from "../lib/format.js";
import { useApi } from "../lib/useApi.js";

export default function Impact() {
  const { id } = useParams();
  const { t, pick, lang } = useT();
  const problem = useApi(() => api.problem(id), [id]);
  const { data, error, loading, reload } = useApi(() => api.impact(id), [id]);
  if (loading && !data) return <Spinner />;
  if (error) return <ErrorState error={error} onRetry={reload} />;

  const sum = (arr) => (arr || []).reduce((s, d) => s + d.count, 0);
  const beforeAvg = data.before?.length ? sum(data.before) / data.before.length : null;
  const afterAvg = data.after?.length ? sum(data.after) / data.after.length : null;
  const approved = !!data.approved_on;
  const drop = beforeAvg && afterAvg != null ? Math.round((1 - afterAvg / beforeAvg) * 100) : null;
  const name = problem.data ? pick(problem.data, "name") : id;

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div className="flex flex-col gap-1 min-w-0">
          <h1 className="text-h1 font-bold text-ink">{t("impact.title")}</h1>
          <p className="text-body text-ink-3">
            <Link to={`/problems/${id}`} className="text-link hover:underline" dir="auto">{name}</Link>
            {approved && <> · {t("impact.approved_on", { date: longDate(data.approved_on, lang) })}</>}
          </p>
        </div>
        {!approved && <Button to="/decisions">{t("impact.go_decide")} <Arrow /></Button>}
      </header>

      {approved && afterAvg != null && (
        <section className="rounded-xl bg-fixed-bg border border-fixed-ink/25 p-6 mb-6 flex flex-wrap items-center gap-x-10 gap-y-4">
          <div className="flex-1 min-w-[240px]">
            <div className="flex items-center gap-2 mb-1">
              <p className="text-small font-semibold text-fixed-ink">{t("impact.banner_eyebrow")}</p>
              {data.after_simulated && <Chip tone="voice">{t("impact.simulated_chip")}</Chip>}
            </div>
            <p className="text-h3 font-bold text-ink">
              {drop != null && drop > 0 ? t("impact.banner_drop", { n: drop }) : t("impact.banner_flat")}
            </p>
          </div>
          <div className="flex gap-8">
            <div className="flex flex-col"><span className="num text-[28px] leading-9 font-bold text-ink">{beforeAvg.toFixed(1)}</span><span className="text-small text-ink-3">{t("impact.before_avg")}</span></div>
            <div className="flex flex-col"><span className="num text-[28px] leading-9 font-bold text-fixed-ink">{afterAvg.toFixed(1)}</span><span className="text-small text-ink-3">{t("impact.after_avg")}</span></div>
          </div>
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px] items-start">
        <section className="bg-surface border border-line rounded-xl p-6 min-w-0">
          <header className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <h2 className="text-h3 font-semibold text-ink">{t("impact.chart_title")}</h2>
            <ul className="flex flex-wrap gap-x-5 gap-y-1 text-caption text-ink-3">
              <li className="flex items-center gap-2"><span className="w-5 border-t-2 border-accent" />{t("impact.legend_before")}</li>
              {data.after?.length > 0 && <li className="flex items-center gap-2"><span className="w-5 border-t-2 border-dashed border-accent" />{data.after_simulated ? t("impact.legend_after") : t("impact.legend_after_real")}</li>}
            </ul>
          </header>
          <ImpactChart before={data.before} after={data.after} markerLabel={approved ? t("impact.marker") : null} />
          {data.after_simulated && <p className="mt-4 text-small text-voice-ink rounded-md bg-voice-bg p-3">{t("impact.simulated_note")}</p>}
        </section>

        <section className="bg-surface border border-line rounded-xl p-6 flex flex-col gap-4">
          <div>
            <p className="num text-[32px] leading-10 font-bold text-ink">{num(data.notified)}</p>
            <p className="text-small text-ink-3">{approved ? t("impact.heard_back") : t("impact.not_approved")}</p>
          </div>
          {approved && (
            <div dir="rtl" lang="ar" className="rounded-lg border border-voice-border bg-voice-soft p-4 flex gap-3 items-start">
              <LogoEar size={32} />
              <div>
                <p className="text-body font-bold text-ink">طلبتوا وسوّينا</p>
                <p className="text-caption text-ink-3">{t("impact.preview_hint")}</p>
              </div>
            </div>
          )}
          {approved && <Button variant="secondary" to="/phone/c_0001">{t("decision.see_phone")}</Button>}
          <Link to="/radar" className="inline-flex items-center gap-2 text-small font-semibold text-link hover:underline"><BackArrow /> {t("impact.back_radar")}</Link>
        </section>
      </div>
    </>
  );
}
