// Ask Munsit (Figma 185:311). POST /ask answers from the labeled posts and cites them.
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { SpecChart } from "../components/charts.jsx";
import { LogoEar } from "../components/icons.jsx";
import { PostCard, PostRef } from "../components/PostCard.jsx";
import { BackArrow, Button, Empty, Spinner } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { useAppData } from "../lib/AppData.jsx";
import { num } from "../lib/format.js";
import { usePostLookup } from "../lib/posts.js";
import { ASK_SUGGESTIONS } from "./Radar.jsx";

function Quotes({ ids }) {
  const { t } = useT();
  const posts = usePostLookup(ids);
  if (!ids?.length) return null;
  return (
    <section className="flex flex-col gap-3 min-w-0">
      <h3 className="text-label font-semibold text-ink-3 uppercase tracking-wide">{t("ask.in_their_words")}</h3>
      {ids.map((id) => (posts[id] ? <PostCard key={id} post={posts[id]} compact /> : <PostRef key={id} id={id} />))}
    </section>
  );
}

export default function Ask() {
  const { t } = useT();
  const { stats } = useAppData();
  const [params, setParams] = useSearchParams();
  const q = params.get("q") || "";
  const [input, setInput] = useState(q);
  const [state, setState] = useState({ loading: false, data: null, error: false });

  useEffect(() => {
    setInput(q);
    if (!q) { setState({ loading: false, data: null, error: false }); return undefined; }
    let alive = true;
    setState({ loading: true, data: null, error: false });
    api.ask(q).then((data) => alive && setState({ loading: false, data, error: false }),
      () => alive && setState({ loading: false, data: null, error: true }));
    return () => { alive = false; };
  }, [q]);

  const hasChart = state.data?.chart?.data?.length > 0;
  return (
    <>
      <Link to="/radar" className="inline-flex items-center gap-2 text-small font-semibold text-link hover:underline mb-2"><BackArrow /> {t("nav.radar")}</Link>
      <header className="flex flex-col gap-1 mb-6">
        <h1 className="text-h1 font-bold text-ink">{t("ask.title")}</h1>
        {stats?.posts_total != null && <p className="text-body text-ink-3">{t("ask.subtitle_n", { n: num(stats.posts_total) })}</p>}
      </header>

      <form className="flex flex-wrap gap-3 mb-6 items-center" onSubmit={(e) => { e.preventDefault(); if (input.trim()) setParams({ q: input.trim() }); }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} dir={input ? "auto" : undefined} placeholder={t("radar.ask_placeholder")}
          aria-label={t("ask.title")}
          className="flex-1 min-w-[240px] h-14 rounded-lg border-[1.5px] border-accent bg-surface text-ink px-5 text-body focus:outline-none focus:ring-4 focus:ring-tint-2" />
        <Button type="submit" className="h-14" disabled={!input.trim() || state.loading}>{t("radar.ask_button")}</Button>
        {q && <Button variant="secondary" type="button" className="h-14" onClick={() => { setInput(""); setParams({}); }}>{t("ask.new_question")}</Button>}
      </form>

      {!q && (
        <div className="flex flex-wrap gap-2">
          {ASK_SUGGESTIONS.map((e) => <Link key={e} to={`/ask?q=${encodeURIComponent(e)}`} dir="auto"
            className="rounded-full border border-tint-border bg-tint px-3 py-1.5 text-small text-on-tint hover:border-accent">{e}</Link>)}
        </div>
      )}
      {state.loading && <Spinner label={t("ask.thinking")} />}
      {state.error && <section className="bg-surface border border-line rounded-xl"><Empty title={t("ask.error")} /></section>}
      {state.data && (
        <section className="bg-surface border border-line rounded-xl p-6 flex flex-col gap-6">
          <header className="flex items-center gap-3">
            <LogoEar size={36} />
            <div>
              <p className="text-body font-semibold text-ink">{t("ask.answer_title")}</p>
              {state.data.post_ids?.length > 0 && <p className="text-caption text-ink-3">{t("ask.based_on", { n: state.data.post_ids.length })}</p>}
            </div>
          </header>
          <p dir="auto" className="text-[20px] leading-8 font-semibold text-ink">{state.data.answer}</p>
          <div className={`grid gap-6 ${hasChart ? "lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]" : ""}`}>
            {hasChart && <div className="rounded-lg bg-tint p-5 min-w-0"><SpecChart chart={state.data.chart} /></div>}
            <Quotes ids={state.data.post_ids} />
          </div>
        </section>
      )}
    </>
  );
}
