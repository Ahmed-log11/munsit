import { useT } from "../i18n/index.jsx";
import { shortDate } from "../lib/format.js";
import { Chip } from "./ui.jsx";

const OPERATORS = { stc: "stc", mobily: "Mobily", zain: "Zain", virgin: "Virgin Mobile" };

// A real customer post (Figma "In their words" / evidence quote card).
export function PostCard({ post, compact = false }) {
  const { t, lang } = useT();
  if (!post) return null;
  const meta = [t(`source.${post.source}`), OPERATORS[post.operator], post.date && shortDate(post.date, lang)].filter(Boolean).join(" · ");
  return (
    <article className={`rounded-lg bg-tint ${compact ? "p-3" : "p-4"}`}>
      <p dir="auto" className={`text-ink ${compact ? "text-small" : "text-body"} whitespace-pre-line break-words`}>{post.text}</p>
      <footer className="mt-2 flex flex-wrap items-center gap-2">
        <span className="text-caption text-ink-3">{meta}</span>
        {post.switch_intent && <Chip tone="spike">{t("post.may_leave")}</Chip>}
      </footer>
    </article>
  );
}

// A post we only know by id (not in what the API returned): show the source, never invent text.
export function PostRef({ id }) {
  const { t } = useT();
  const source = id.startsWith("x_") ? "x_api" : id.startsWith("gp_") ? "google_play" : id.startsWith("as_") ? "app_store" : id.startsWith("yt_") ? "youtube" : "unknown";
  return (
    <div className="border border-dashed border-line-strong rounded-lg p-3 text-caption text-ink-3 flex gap-2">
      <span>{t(`source.${source}`)}</span><span className="num truncate">{id}</span>
    </div>
  );
}

export { OPERATORS };
