// 10 · Customer posts (Figma 185:554). The source filter really filters what the API returned.
import { useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api.js";
import { Arrow, Button, Chip, Empty, ErrorState, PageHeader, Spinner } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { num, pct, shortDate } from "../lib/format.js";
import { rememberPosts } from "../lib/posts.js";
import { useApi } from "../lib/useApi.js";
import { OPERATORS } from "./Problem.jsx";

const LIMIT = 100;

export function PostTile({ post }) {
  const { t, lang } = useT();
  return (
    <article className="bg-surface border border-line rounded-xl p-6 flex flex-col gap-4">
      <p dir="auto" className="text-lead text-ink break-words">{post.text}</p>
      <div className="flex flex-wrap items-center justify-between gap-2 mt-auto">
        <div className="flex flex-wrap gap-2">
          {(post.root_causes || []).slice(0, 2).map((rc) => <Chip key={rc}>{t(`rootcause.${rc}`)}</Chip>)}
          {post.switch_intent && <Chip tone="spike">{t("post.may_leave")}</Chip>}
        </div>
        <span className="text-caption text-ink-3">
          {t(`source.${post.source}`)}{OPERATORS[post.operator] ? ` · ${OPERATORS[post.operator]}` : ""}{post.date ? ` · ${shortDate(post.date, lang)}` : ""}
        </span>
      </div>
    </article>
  );
}

export default function Posts() {
  const { id } = useParams();
  const { t } = useT();
  const problem = useApi(() => api.problem(id), [id]);
  const posts = useApi(() => api.posts(id, LIMIT).then((x) => { rememberPosts(x); return x; }), [id]);
  const [source, setSource] = useState("all");

  if (posts.loading && !posts.data) return <Spinner />;
  if (posts.error) return <ErrorState error={posts.error} onRetry={posts.reload} />;
  const list = posts.data || [];
  const sources = [...new Set(list.map((p) => p.source))];
  const shown = source === "all" ? list : list.filter((p) => p.source === source);
  const pr = problem.data;

  return (
    <>
      <PageHeader title={t("posts.title")} subtitle={t("posts.subtitle")} back={{ to: `/problems/${id}`, label: t("nav.problem_tree") }}
        actions={sources.length > 1 && (
          <label className="relative">
            <span className="sr-only">{t("posts.filter")}</span>
            <select value={source} onChange={(e) => setSource(e.target.value)}
              className="appearance-none bg-surface border border-line-strong rounded-sm ps-6 pe-10 py-3 text-body font-semibold text-ink cursor-pointer hover:border-accent">
              <option value="all">{t("posts.all_sources")}</option>
              {sources.map((s) => <option key={s} value={s}>{t(`source.${s}`)}</option>)}
            </select>
            <span aria-hidden className="pointer-events-none absolute end-4 top-1/2 -translate-y-1/2 text-[10px] text-ink">▾</span>
          </label>
        )}>
        {pr && (
          <div className="mt-4 flex flex-wrap gap-2">
            <Chip tone="neutral">{t("posts.count", { n: num(pr.post_count) })}</Chip>
            {pr.switch_intent_pct != null && <Chip tone="spike">{t("problem.may_leave", { n: pct(pr.switch_intent_pct) })}</Chip>}
          </div>
        )}
      </PageHeader>

      {shown.length === 0 ? <Empty title={t("posts.empty")} /> : (
        <div className="grid gap-4 md:grid-cols-2">{shown.map((p) => <PostTile key={p.id} post={p} />)}</div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <span className="text-caption text-ink-3">
          {t("posts.showing", { n: num(shown.length), total: num(pr?.post_count ?? list.length) })}
        </span>
        <Button to={`/agents/${id}?start=1`}>{t("problem.send_agents")} <Arrow /></Button>
      </div>
    </>
  );
}
