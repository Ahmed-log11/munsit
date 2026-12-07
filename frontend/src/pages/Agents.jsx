// 4 · Agents room (Figma 13:229). Everything is derived from the live trace (WS /runs/{id}/trace).
import { useEffect, useRef } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { AgentAvatar, Arrow, Button, Chip, Dot, Empty } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { DEPARTMENTS, participantStatus, routedDepartments, splitCost, startRun, useRun } from "../lib/runs.js";
import { useApi } from "../lib/useApi.js";

const ORDER = ["coordinator", "product", "digital", "marketing", "care", "network", "finance"];
const time = (ts) => (ts ? new Date(ts).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "");

function ParticipantChip({ agent, status }) {
  const { t } = useT();
  const styles = {
    chairing: "bg-band border-band text-on-accent",
    proposed: "bg-tint border-accent-border",
    reviewed: "bg-tint border-accent-border",
    revising: "bg-surface border-accent-border border-dashed",
    reviewing: "bg-voice-bg border-voice-border",
    pushing_back: "bg-voice-bg border-voice-border",
    not_needed: "bg-bg border-transparent",
  };
  const muted = status === "not_needed" || status === "waiting";
  return (
    <span className={`flex items-center gap-3 rounded-md border ps-2 pe-4 py-2 ${styles[status] || "bg-surface border-line"}`}>
      <AgentAvatar agent={agent} size={36} muted={muted} />
      <span className="flex flex-col leading-tight">
        <span className={`text-small font-semibold ${status === "chairing" ? "text-on-accent" : muted ? "text-ink-2" : "text-ink"}`}>{t(`agent.${agent}`)}</span>
        <span className={`text-caption ${status === "chairing" ? "text-on-band-muted" : status === "revising" ? "text-voice-ink" : agent === "finance" && !muted ? "text-voice-ink" : "text-ink-3"}`}>
          {t(`agents.status.${status}`)}
        </span>
      </span>
    </span>
  );
}

function MessageRow({ agent, children, tone }) {
  const box = tone === "coordinator" ? "border-accent-border" : tone === "finance" ? "bg-voice-soft border-voice-border" : "border-line";
  return (
    <div className="flex gap-4 fade-up">
      <AgentAvatar agent={agent} />
      <article className={`flex-1 min-w-0 rounded-lg border p-4 bg-surface ${box}`}>{children}</article>
    </div>
  );
}

function TracePanel({ events, live }) {
  const { t } = useT();
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [events.length]);
  const color = (e) => (e.agent === "finance" ? "text-voice" : ["decision_card", "approved", "notified"].includes(e.type) ? "text-[#6fdc9f]" : "text-on-accent");
  return (
    <section className="bg-band-deep rounded-xl p-6 flex flex-col max-h-[460px]">
      <header className="flex items-center justify-between mb-4">
        <h2 className="text-body font-semibold text-on-accent">{t("agents.trace_title")}</h2>
        {live && <span className="flex items-center gap-2 text-caption text-on-band-muted"><Dot size={6} pulse />{t("agents.streaming")}</span>}
      </header>
      <ol dir="ltr" className="flex-1 overflow-y-auto font-mono text-[13px] leading-6 space-y-1">
        {events.map((e, i) => (
          <li key={i} className="break-words">
            <span className="text-chart-300">{time(e.ts)}</span>{"  "}
            <span className={color(e)}>{e.agent} → {e.tool ? e.tool : e.type}</span>
          </li>
        ))}
        <li ref={end} />
      </ol>
    </section>
  );
}

export default function Agents() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { t, pick } = useT();
  const problem = useApi(() => api.problem(id), [id]);
  const run = useRun(id);
  const started = useRef(false);

  useEffect(() => {
    if (params.get("start") === "1" && !started.current && run.state !== "live" && run.state !== "waiting") {
      started.current = true;
      startRun(id);
      setParams({}, { replace: true });
    }
  }, [params, id, run.state, setParams]);

  const events = run.events;
  const status = participantStatus(events);
  const routed = routedDepartments(events) || [];
  const running = run.state === "starting" || run.state === "live";
  const routedEvent = events.find((e) => e.type === "routed");
  const talk = events.filter((e) => ["proposal", "critique", "revise"].includes(e.type));
  const pushbackIdx = new Set(talk.map((e, i) => (e.agent === "finance" && talk.slice(i + 1).some((n) => n.type === "revise") ? i : -1)).filter((i) => i >= 0));
  const toolsBefore = (agent, idx) => {
    const upto = events.indexOf(talk[idx]);
    const done = new Set();
    for (let k = upto - 1; k >= 0; k--) {
      const e = events[k];
      if (e.agent === agent && ["proposal", "revise"].includes(e.type)) break;
      if (e.agent === agent && e.tool) done.add(e.tool);
    }
    return [...done].reverse();
  };
  const revised = new Set(talk.filter((e) => e.type === "revise").map((e) => e.agent));
  const latestProposal = {};
  talk.forEach((e) => { if (e.type === "proposal") latestProposal[e.agent] = e; });
  const inCard = new Set((run.card?.actions || []).map((a) => a.department));
  const lastWorker = [...events].reverse().find((e) => e.agent !== "coordinator");
  const startedAt = events[0]?.ts;

  const chipStatus = (a) => {
    if (a === "coordinator") return events.length ? "chairing" : "waiting";
    return status[a];
  };

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div className="flex flex-col gap-1 min-w-0">
          <h1 className="text-h1 font-bold text-ink">{t("agents.title")}</h1>
          <p className="text-body text-ink-3">
            {t("agents.working_on")}{" "}
            <Link to={`/problems/${id}`} className="text-link hover:underline" dir="auto">{problem.data ? pick(problem.data, "name") : id}</Link>
            {startedAt && <> · {t("agents.started_at", { time: time(startedAt).slice(0, 5) })}</>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(run.state === "idle" || run.state === "error" || run.state === "waiting" || run.state === "closed") && (
            <Button variant="secondary" onClick={() => startRun(id)}>{run.state === "idle" ? t("agents.start") : t("agents.restart")}</Button>
          )}
          <Button onClick={() => navigate(`/decisions?highlight=${run.card?.id || ""}`)} disabled={!run.card}>{t("agents.build_card")} <Arrow /></Button>
        </div>
      </header>

      <section className="bg-surface border border-line rounded-xl p-4 flex flex-wrap gap-3 mb-6">
        {ORDER.map((a) => <ParticipantChip key={a} agent={a} status={chipStatus(a)} />)}
      </section>

      {run.state === "idle" && <section className="bg-surface border border-line rounded-xl"><Empty title={t("agents.idle_title")}>{t("agents.idle_hint")}</Empty></section>}
      {run.state === "error" && <section className="bg-surface border border-line rounded-xl"><Empty title={t("common.error")} /></section>}

      {run.state !== "idle" && run.state !== "error" && (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px] items-start">
          <div className="flex flex-col gap-4 min-w-0" aria-live="polite">
            {routedEvent && (
              <MessageRow agent="coordinator" tone="coordinator">
                <h3 className="text-body font-semibold text-ink mb-1">{t("agent.coordinator")}</h3>
                <p dir="auto" className="text-body text-ink-2">{routedEvent.message.replace(/^Routing to [^:]*:\s*/, "")}</p>
                <p className="mt-1 font-mono text-[13px] text-ink-3" dir="ltr">routed: {routed.join(" · ")}</p>
              </MessageRow>
            )}
            {talk.map((e, i) => {
              if (e.agent === "finance") {
                const back = pushbackIdx.has(i);
                return (
                  <MessageRow key={i} agent="finance" tone="finance">
                    <h3 className="text-body font-semibold text-ink mb-2">{t("agents.finance_title")}</h3>
                    <div className="flex gap-3 items-start">
                      <Chip tone={back ? "spike" : "fixed"} className="mt-0.5">{back ? t("agents.sent_back") : t("agents.worth_it")}</Chip>
                      <p dir="auto" className="text-body text-ink-2 min-w-0">{e.message}</p>
                    </div>
                  </MessageRow>
                );
              }
              const { text, cost } = splitCost(e.message);
              const used = e.type === "proposal" ? toolsBefore(e.agent, i) : [];
              return (
                <MessageRow key={i} agent={e.agent}>
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                    <h3 className="text-body font-semibold text-ink">
                      {t("agents.agent_title", { name: t(`agent.${e.agent}`) })}{e.type === "revise" ? ` · ${t("agents.revising")}` : ""}
                    </h3>
                    {cost != null && <span className="text-caption text-ink-3 num">{t("agents.cost", { n: cost })}</span>}
                  </div>
                  <p dir="auto" className="text-body text-ink-2">{text}</p>
                  {used.length > 0 && <p className="mt-1 font-mono text-[13px] text-ink-3" dir="ltr">used: {used.join(" · ")}</p>}
                </MessageRow>
              );
            })}
            {running && lastWorker && (
              <div className="flex items-center gap-3 ps-14 text-small text-ink-3">
                <span className="typing flex gap-1" aria-hidden><span className="size-1.5 rounded-full bg-accent" /><span className="size-1.5 rounded-full bg-accent" /><span className="size-1.5 rounded-full bg-accent" /></span>
                {t("agents.working", { name: t(`agent.${lastWorker.agent}`) })}
              </div>
            )}
          </div>

          <div className="flex flex-col gap-4 min-w-0">
            <TracePanel events={events} live={running} />
            {Object.keys(latestProposal).length > 0 && (
              <section className="bg-surface border border-line rounded-xl p-6">
                <h2 className="text-h3 font-semibold text-ink mb-4">{t("agents.stands_title")}</h2>
                <ul className="flex flex-col gap-3">
                  {DEPARTMENTS.filter((d) => latestProposal[d]).map((d) => {
                    const state = run.card ? (inCard.has(d) ? "in" : "out") : revised.has(d) ? "revised" : "proposed";
                    const tone = { in: "text-fixed-ink", out: "text-spike-ink", revised: "text-voice-ink", proposed: "text-ink-3" }[state];
                    return (
                      <li key={d} className="flex items-center justify-between gap-3 text-small">
                        <span className="font-semibold text-ink">{t(`agent.${d}`)}</span>
                        <span className={tone}>{t(`agents.stand.${state}`)}</span>
                      </li>
                    );
                  })}
                </ul>
              </section>
            )}
          </div>
        </div>
      )}
    </>
  );
}
