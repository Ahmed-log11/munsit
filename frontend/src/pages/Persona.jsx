// 5 · Persona interview (Figma 14:297). Answers come from POST /personas/{id}/{segment}/ask and cite real post ids.
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useParams } from "react-router-dom";
import { api } from "../api.js";
import { PostCard, PostRef } from "../components/PostCard.jsx";
import { Button, Chip } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import { usePostLookup } from "../lib/posts.js";
import { useApi } from "../lib/useApi.js";
import { PERSONA_SEGMENTS } from "./Problem.jsx";

// The persona questions the backend has cached (answered instantly at the venue). Asked in Arabic in both UI
// languages because the persona speaks Saudi dialect.
const SUGGESTED = [
  "لو نسوي باقة شهر كامل بنفس السعر، تبقى معنا؟",
  "متى يخلص نتك عادة؟",
  "وش أكثر شي يزعجك؟",
];

const chats = {}; // per problem + segment, for the session

function Citations({ ids, problemId }) {
  const { t } = useT();
  const posts = usePostLookup(ids, problemId);
  const [open, setOpen] = useState(null);
  if (!ids?.length) return null;
  return (
    <div className="mt-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-caption text-ink-3">{t("persona.based_on_label")}</span>
        {ids.map((pid, i) => (
          <button key={pid} type="button" onClick={() => setOpen(open === pid ? null : pid)} aria-expanded={open === pid}
            className={`rounded-full px-3 py-1 text-caption font-semibold ${open === pid ? "bg-accent text-on-accent" : "bg-tint-2 text-on-tint hover:bg-tint-max"}`}>
            {t("persona.post_n", { n: i + 1 })}
          </button>
        ))}
      </div>
      {open && <div className="mt-2">{posts[open] ? <PostCard post={posts[open]} compact /> : <PostRef id={open} />}</div>}
    </div>
  );
}

export default function Persona() {
  const { id, segment } = useParams();
  const { t, pick } = useT();
  const problem = useApi(() => api.problem(id), [id]);
  const key = `${id}/${segment}`;
  const [messages, setMessages] = useState(() => chats[key] || []);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);

  useEffect(() => { setMessages(chats[key] || []); }, [key]);
  useEffect(() => { chats[key] = messages; end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [messages, key]);

  async function ask(question) {
    const text = question.trim();
    if (!text || busy) return;
    setQ("");
    setBusy(true);
    setMessages((m) => [...m, { role: "manager", text }]);
    try {
      const r = await api.askPersona(id, segment, text);
      setMessages((m) => [...m, { role: "persona", text: r.answer, post_ids: r.post_ids }]);
    } catch {
      setMessages((m) => [...m, { role: "error", text: t("persona.error") }]);
    } finally {
      setBusy(false);
    }
  }

  const asked = new Set(messages.filter((m) => m.role === "manager").map((m) => m.text));
  const who = t(`segment.${segment}`);
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4 mb-6 max-w-[920px]">
        <div className="flex flex-col gap-1 min-w-0">
          <h1 className="text-h1 font-bold text-ink">{t("persona.title")}</h1>
          <p className="text-body text-ink-3">
            {t("persona.subtitle")}{" · "}{t("persona.problem")}{" "}
            <Link to={`/problems/${id}`} className="text-link hover:underline" dir="auto">{problem.data ? pick(problem.data, "name") : id}</Link>
          </p>
        </div>
        <nav className="flex flex-wrap gap-2" role="tablist">
          {PERSONA_SEGMENTS.map((s) => (
            <NavLink key={s} to={`/persona/${id}/${s}`} role="tab"
              className={({ isActive }) => `rounded-full px-4 py-2 text-small font-semibold border ${isActive ? "bg-accent text-on-accent border-accent" : "bg-surface text-ink-2 border-line-strong hover:border-accent"}`}>
              {t(`segment.${s}`)}
            </NavLink>
          ))}
        </nav>
      </header>

      <section className="bg-surface border border-line rounded-xl overflow-hidden flex flex-col min-h-[560px] max-w-[920px]">
        <header className="bg-tint px-6 py-4 flex items-center gap-4">
          <span className="size-12 rounded-full bg-accent text-on-accent grid place-items-center text-h3 font-bold shrink-0" aria-hidden>{who.slice(0, 1)}</span>
          <div className="flex-1 min-w-0">
            <p className="text-body font-semibold text-ink">{t("persona.persona_name", { who })}</p>
            <p className="text-small text-ink-3">{t("persona.built_from")}</p>
          </div>
          <Chip tone="accent">{t("persona.ai_chip")}</Chip>
        </header>

        <div className="flex-1 p-6 flex flex-col gap-4 overflow-y-auto max-h-[60vh]">
          {messages.length === 0 && (
            <p className="m-auto text-center max-w-sm text-small text-ink-3">{t("persona.empty_hint")}</p>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`flex ${m.role === "manager" ? "justify-end" : "justify-start"} fade-up`}>
              <div className={`max-w-[80%] rounded-lg px-4 py-3 ${m.role === "manager" ? "bg-accent text-on-accent" : m.role === "error" ? "bg-spike-bg text-spike-ink" : "bg-surface border border-line text-ink"}`}>
                <p dir="auto" className="text-body whitespace-pre-line">{m.text}</p>
                {m.role === "persona" && <Citations ids={m.post_ids} problemId={id} />}
              </div>
            </div>
          ))}
          {busy && (
            <div className="flex items-center gap-2 text-small text-ink-3">
              <span className="typing flex gap-1" aria-hidden><span className="size-1.5 rounded-full bg-accent" /><span className="size-1.5 rounded-full bg-accent" /><span className="size-1.5 rounded-full bg-accent" /></span>
              {t("persona.thinking")}
            </div>
          )}
          <div ref={end} />
        </div>

        <div className="border-t border-line p-4 flex flex-col gap-3">
          <div className="flex flex-wrap gap-2">
            {SUGGESTED.filter((s) => !asked.has(s)).map((s) => (
              <button key={s} type="button" disabled={busy} onClick={() => ask(s)} dir="rtl"
                className="rounded-full border border-tint-border bg-tint px-3 py-1.5 text-small text-on-tint hover:border-accent disabled:opacity-50">
                {s}
              </button>
            ))}
          </div>
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
            <input value={q} onChange={(e) => setQ(e.target.value)} dir="auto" placeholder={t("persona.placeholder", { who })}
              aria-label={t("persona.placeholder", { who })}
              className="flex-1 min-w-0 h-12 rounded-md border border-line-strong bg-surface text-ink px-4 text-body focus:outline-2 focus:outline-accent" />
            <Button type="submit" disabled={!q.trim() || busy}>{t("persona.send")}</Button>
          </form>
        </div>
      </section>
    </>
  );
}
