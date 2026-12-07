// 6 · Decision inbox (Figma 14:410) with the Modify, Reject and Approved overlays.
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { PostCard, PostRef } from "../components/PostCard.jsx";
import { AgentAvatar, Arrow, Button, Chip, Empty, ErrorState, Overlay, Spinner } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { focusProblem, useAppData } from "../lib/AppData.jsx";
import { num, pct } from "../lib/format.js";
import { usePostLookup } from "../lib/posts.js";
import { useApi } from "../lib/useApi.js";

const STATUS_TONE = { waiting: "voice", approved: "fixed", modified: "accent", rejected: "spike" };
const REJECT_REASONS = ["cost", "segment", "evidence"];

function HeaderStat({ value, label }) {
  return (
    <div className="flex flex-col gap-0.5 min-w-[120px]">
      <span className="num text-[28px] leading-9 font-bold text-on-accent">{value}</span>
      <span className="text-small text-on-band-muted">{label}</span>
    </div>
  );
}

function EvidenceLink({ to, children }) {
  return (
    <Link to={to} className="inline-flex items-center gap-2 rounded-full bg-tint px-3 py-1.5 text-small font-semibold text-on-tint hover:bg-tint-2">
      {children} <Arrow />
    </Link>
  );
}

function Evidence({ ids, problemId }) {
  const posts = usePostLookup(ids, problemId);
  if (!ids?.length) return null;
  return (
    <div className="grid gap-2 md:grid-cols-2 mt-3">
      {ids.map((id) => (posts[id] ? <PostCard key={id} post={posts[id]} compact /> : <PostRef key={id} id={id} />))}
    </div>
  );
}

function DecisionCard({ card, highlight, onDecided }) {
  const { t, pick } = useT();
  const [overlay, setOverlay] = useState(null); // modify | reject | done
  const [note, setNote] = useState("");
  const [reasons, setReasons] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [result, setResult] = useState(null);

  async function decide(decision) {
    setBusy(true); setError(false);
    const parts = decision === "reject" ? [...reasons.map((r) => t(`decision.reject_reason.${r}`)), note.trim()] : [note.trim()];
    const text = parts.filter(Boolean).join(" · ");
    try {
      const updated = await api.approve(card.id, decision, text || null);
      setResult(updated);
      setOverlay("done");
      onDecided?.(updated);
    } catch { setError(true); } finally { setBusy(false); }
  }
  const open = (kind) => { setNote(""); setReasons([]); setError(false); setOverlay(kind); };

  const c = result || card;
  const waiting = c.status === "waiting";
  const depts = [...new Set((c.actions || []).map((a) => a.department))];
  const financeNote = pick(c, "finance_note");
  return (
    <article className={`bg-surface rounded-xl border overflow-hidden fade-up ${highlight ? "border-accent ring-4 ring-tint-2" : "border-line"}`}>
      <header className="bg-band px-6 py-6 flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-caption font-semibold tracking-wide uppercase text-on-band-muted">
            {t("decision.eyebrow", { n: depts.length })}{financeNote ? ` · ${t("decision.finance_checked")}` : ""}
          </p>
          <Chip tone={STATUS_TONE[c.status]}>{t(`decision.status.${c.status}`)}</Chip>
        </div>
        <h2 className="text-[26px] sm:text-[32px] leading-tight font-bold text-on-accent" dir="auto">{pick(c, "title")}</h2>
        <div>
          <p className="text-small font-semibold text-on-band-muted mb-2">{t("decision.if_approve")}</p>
          <div className="flex flex-wrap gap-x-10 gap-y-3">
            <HeaderStat value={`~${num(c.est_kept)}`} label={t("decision.kept")} />
            <HeaderStat value={num(c.affected_customers)} label={t("decision.affected")} />
            <HeaderStat value={pct(c.margin_impact_pct)} label={t("decision.margin")} />
          </div>
        </div>
      </header>

      <div className="p-6 flex flex-col gap-6">
        <div className="grid gap-6 md:grid-cols-2">
          <section>
            <h3 className="text-label font-semibold text-ink-3 uppercase mb-2">{t("decision.why")}</h3>
            <p className="text-body text-ink-2" dir="auto">{pick(c, "reason")}</p>
          </section>
          {financeNote && (
            <section>
              <h3 className="text-label font-semibold text-ink-3 uppercase mb-2">{t("decision.finance_note")}</h3>
              <div className="flex gap-3">
                <AgentAvatar agent="finance" size={32} />
                <p className="text-body text-ink-2 min-w-0" dir="auto">{financeNote}</p>
              </div>
            </section>
          )}
        </div>

        <section>
          <h3 className="text-label font-semibold text-ink-3 uppercase mb-2">{t("decision.actions", { n: c.actions?.length || 0 })}</h3>
          <ul className="flex flex-col divide-y divide-line border border-line rounded-lg">
            {(c.actions || []).map((a, i) => (
              <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3">
                <AgentAvatar agent={a.department} size={32} />
                <p dir="auto" className="flex-1 min-w-0 text-small text-ink">{pick(a, "action")}</p>
                <span className="num text-caption text-ink-3 shrink-0 max-sm:basis-full max-sm:ps-11">{t("decision.cost_per_user", { n: a.cost_per_user })}</span>
              </li>
            ))}
          </ul>
        </section>

        <section>
          <h3 className="text-label font-semibold text-ink-3 uppercase mb-2">{t("decision.evidence_title")}</h3>
          <div className="flex flex-wrap gap-2">
            <EvidenceLink to={`/problems/${c.problem_id}`}>{t("decision.ev_tree", { n: c.evidence_post_ids?.length || 0 })}</EvidenceLink>
            <EvidenceLink to={`/agents/${c.problem_id}`}>{t("decision.ev_agents")}</EvidenceLink>
            <EvidenceLink to={`/persona/${c.problem_id}/student`}>{t("decision.ev_persona")}</EvidenceLink>
          </div>
          <Evidence ids={c.evidence_post_ids} problemId={c.problem_id} />
        </section>

        {c.note && <p className="text-small text-ink-2"><b>{t("decision.note")}:</b> <span dir="auto">{c.note}</span></p>}
      </div>

      {waiting ? (
        <footer className="border-t border-line px-6 py-4 flex flex-wrap items-center gap-3">
          <Button onClick={() => decide("approve")} disabled={busy}>{busy ? t("common.sending") : t("decision.approve")}</Button>
          <Button variant="secondary" onClick={() => open("modify")} disabled={busy}>{t("decision.modify")}</Button>
          <button type="button" onClick={() => open("reject")} disabled={busy} className="px-3 py-2 text-body font-semibold text-spike-ink hover:underline disabled:opacity-40">{t("decision.reject")}</button>
          {error && !overlay && <span className="text-small text-spike-ink">{t("common.error")}</span>}
        </footer>
      ) : c.status === "approved" && (
        <footer className="border-t border-line px-6 py-4 flex flex-wrap gap-3">
          <Button variant="secondary" to="/phone/c_0001">{t("decision.see_phone")}</Button>
          <Button to={`/impact/${c.problem_id}`}>{t("decision.see_impact")} <Arrow /></Button>
        </footer>
      )}

      <Overlay open={overlay === "modify"} onClose={() => setOverlay(null)} title={t("decision.modify_title")} subtitle={pick(c, "title")}
        footer={<>
          <Button variant="secondary" onClick={() => setOverlay(null)}>{t("common.cancel")}</Button>
          <Button disabled={busy || !note.trim()} onClick={() => decide("modify")}>{t("decision.modify_send")}</Button>
        </>}>
        <label className="block text-small font-semibold text-ink-2 mb-2" htmlFor={`m-${c.id}`}>{t("decision.modify_hint")}</label>
        <textarea id={`m-${c.id}`} value={note} onChange={(e) => setNote(e.target.value)} rows={4} dir="auto"
          className="w-full rounded-md border border-line-strong bg-surface text-ink p-3 text-body focus:outline-2 focus:outline-accent" />
        {error && <p className="text-small text-spike-ink mt-2">{t("common.error")}</p>}
      </Overlay>

      <Overlay open={overlay === "reject"} onClose={() => setOverlay(null)} title={t("decision.reject_title")} subtitle={pick(c, "title")}
        footer={<>
          <Button variant="secondary" onClick={() => setOverlay(null)}>{t("common.cancel")}</Button>
          <Button variant="danger" disabled={busy || (!note.trim() && !reasons.length)} onClick={() => decide("reject")}>{t("decision.reject_send")}</Button>
        </>}>
        <p className="text-small font-semibold text-ink-2 mb-2">{t("decision.reject_why")}</p>
        <div className="flex flex-col gap-2 mb-4">
          {REJECT_REASONS.map((r) => (
            <label key={r} className="flex items-center gap-3 rounded-md border border-line px-3 py-2 text-body text-ink cursor-pointer has-[:checked]:border-accent has-[:checked]:bg-tint">
              <input type="checkbox" className="accent-[var(--accent)] size-4" checked={reasons.includes(r)}
                onChange={(e) => setReasons((rs) => (e.target.checked ? [...rs, r] : rs.filter((x) => x !== r)))} />
              {t(`decision.reject_reason.${r}`)}
            </label>
          ))}
        </div>
        <label className="block text-small font-semibold text-ink-2 mb-2" htmlFor={`r-${c.id}`}>{t("decision.reject_hint")}</label>
        <textarea id={`r-${c.id}`} value={note} onChange={(e) => setNote(e.target.value)} rows={3} dir="auto"
          className="w-full rounded-md border border-line-strong bg-surface text-ink p-3 text-body focus:outline-2 focus:outline-accent" />
        {error && <p className="text-small text-spike-ink mt-2">{t("common.error")}</p>}
      </Overlay>

      <Overlay open={overlay === "done"} onClose={() => setOverlay(null)}
        footer={c.status === "approved" ? <>
          <Button variant="secondary" to="/phone/c_0001">{t("decision.see_phone")}</Button>
          <Button to={`/impact/${c.problem_id}`}>{t("decision.see_impact")} <Arrow /></Button>
        </> : <Button onClick={() => setOverlay(null)}>{t("common.close")}</Button>}>
        <div className="flex flex-col items-center text-center gap-3 py-2">
          <span className={`size-16 rounded-full grid place-items-center text-[28px] font-bold ${c.status === "approved" ? "bg-fixed-bg text-fixed-ink" : c.status === "rejected" ? "bg-spike-bg text-spike-ink" : "bg-tint-2 text-on-tint"}`} aria-hidden>
            {c.status === "rejected" ? "✕" : "✓"}
          </span>
          <h2 className="text-[22px] font-bold text-ink">{t(`decision.done.${c.status}`)}</h2>
          {c.status === "approved" ? (
            c.notified != null
              ? <p className="text-body text-ink-2">{t("decision.notified", { n: num(c.notified), total: num(c.affected_customers) })}</p>
              : <p className="text-body text-ink-2">{t("decision.notifying")}</p>
          ) : <p className="text-body text-ink-2">{t("decision.done_hint")}</p>}
        </div>
      </Overlay>
    </article>
  );
}

export default function Decisions() {
  const { t } = useT();
  const [params] = useSearchParams();
  const highlight = params.get("highlight");
  const { problems, refresh } = useAppData();
  const [dept, setDept] = useState(null);
  const [status, setStatus] = useState("waiting");
  const { data, error, loading, reload } = useApi(() => api.decisions(), []);
  if (loading && !data) return <Spinner />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  const all = data || [];
  const focus = focusProblem(problems);
  const deptCounts = {};
  all.forEach((c) => (c.actions || []).forEach((a) => { deptCounts[a.department] = (deptCounts[a.department] || 0) + 1; }));
  const statusCounts = {};
  all.forEach((c) => { statusCounts[c.status] = (statusCounts[c.status] || 0) + 1; });
  const statuses = ["waiting", "approved", "modified", "rejected"].filter((s) => statusCounts[s] || s === "waiting");
  const shown = all
    .filter((c) => (statusCounts[status] ? c.status === status : true))
    .filter((c) => !dept || (c.actions || []).some((a) => a.department === dept));

  return (
    <>
      <header className="flex flex-col gap-1 mb-6">
        <h1 className="text-h1 font-bold text-ink">{t("decision.title")}</h1>
        <p className="text-body text-ink-3">{t("decision.subtitle")}</p>
      </header>

      {all.length === 0 ? (
        <section className="bg-surface border border-line rounded-xl"><Empty title={t("decision.empty_title")}>
          <p>{t("decision.empty_hint")}</p>
          {focus && <Button className="mt-4" to={`/agents/${focus.id}?start=1`}>{t("problem.send_agents")} <Arrow /></Button>}
        </Empty></section>
      ) : (
        <>
          {Object.keys(deptCounts).length > 0 && (
            <div className="flex flex-wrap gap-2 mb-4">
              {Object.entries(deptCounts).map(([d, n]) => (
                <button key={d} type="button" onClick={() => setDept(dept === d ? null : d)} aria-pressed={dept === d}
                  className={`rounded-full border px-3 py-1.5 text-small font-semibold ${dept === d ? "bg-accent text-on-accent border-accent" : "bg-surface text-ink-2 border-line-strong hover:border-accent"}`}>
                  {t(`agent.${d}`)} <span className="num opacity-80">{n}</span>
                </button>
              ))}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2 mb-6">
            <span className="text-small font-semibold text-ink-3">{t("decision.waiting_for_you")}</span>
            {statuses.map((s) => (
              <button key={s} type="button" onClick={() => setStatus(s)} aria-pressed={status === s}
                className={`rounded-md px-3 py-1.5 text-small font-semibold ${status === s ? "bg-tint-2 text-on-tint" : "text-ink-3 hover:bg-tint"}`}>
                {t(`decision.status.${s}`)} <span className="num">{statusCounts[s] || 0}</span>
              </button>
            ))}
          </div>
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px] items-start">
            <div className="flex flex-col gap-6 min-w-0">
              {shown.length === 0 && <section className="bg-surface border border-line rounded-xl"><Empty title={t("decision.none_here")} /></section>}
              {shown.map((c) => <DecisionCard key={c.id} card={c} highlight={c.id === highlight} onDecided={refresh} />)}
            </div>
            <aside className="rounded-xl bg-voice-bg border border-voice-border p-5 text-small text-ink-2">
              <p className="font-semibold text-voice-ink mb-1">{t("decision.on_approval_title")}</p>
              <p>{t("decision.on_approval_body")}</p>
            </aside>
          </div>
        </>
      )}
    </>
  );
}
