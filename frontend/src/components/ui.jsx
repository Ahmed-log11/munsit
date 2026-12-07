// Shared components, built from the Figma "Brand & Design System" components (Button, Chip, Nav item,
// Theme toggle, Language toggle, Spike alert…). Logical properties only (ms/me/ps/pe/start/end).
import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { useT } from "../i18n/index.jsx";
import { useTheme } from "../lib/theme.jsx";
import { MoonIcon, SunIcon } from "./icons.jsx";

const BTN = {
  primary: "bg-accent text-on-accent hover:bg-accent-hover",
  secondary: "bg-surface text-ink border border-line-strong hover:border-accent",
  danger: "text-spike-ink hover:bg-spike-bg",
  spike: "bg-spike text-on-accent hover:opacity-90",
  white: "bg-surface text-ink border border-line hover:border-accent",
};

// Figma Button: radius 8, 24/12 padding, 15px semibold. States: default, hover, disabled (40% opacity).
export function Button({ variant = "primary", size = "md", className = "", to, ...props }) {
  const cls = `inline-flex items-center justify-center gap-2 rounded-sm font-semibold transition-colors whitespace-nowrap
    focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-40 disabled:pointer-events-none
    ${size === "sm" ? "px-4 py-2 text-small" : "px-6 py-3 text-body"} ${BTN[variant]} ${className}`;
  if (to) return <Link to={to} className={cls} {...props} />;
  return <button type="button" className={cls} {...props} />;
}

export const Arrow = () => <span aria-hidden className="inline-block rtl:-scale-x-100">→</span>;
export const BackArrow = () => <span aria-hidden className="inline-block rtl:-scale-x-100">←</span>;

export function Card({ title, action, className = "", children, padded = true }) {
  return (
    <section className={`bg-surface border border-line rounded-xl ${padded ? "p-6" : ""} ${className}`}>
      {(title || action) && (
        <header className={`flex items-center justify-between gap-3 ${padded ? "mb-4" : "px-6 pt-6 mb-4"}`}>
          {title && <h2 className="text-h3 font-semibold text-ink">{title}</h2>}
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

// Figma Chip: pill, 12/4 padding, 13px semibold. Tones: Tint, Neutral, Spike, Fixed, Voice, Accent.
export function Chip({ children, tone = "tint", className = "" }) {
  const tones = {
    tint: "bg-tint-2 text-on-tint",
    neutral: "bg-surface text-ink border border-line-strong",
    spike: "bg-spike-bg text-spike-ink",
    fixed: "bg-fixed-bg text-fixed-ink",
    voice: "bg-voice-bg text-voice-ink",
    accent: "bg-accent text-on-accent",
  };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-label font-semibold whitespace-nowrap ${tones[tone]} ${className}`}>
      {children}
    </span>
  );
}

export function LevelBadge({ level }) {
  const { t } = useT();
  if (!level) return null;
  if (level === "spike") return <Chip tone="spike">▲ {t("level.spike")}</Chip>;
  if (level === "rising") return <Chip tone="voice">▲ {t("level.rising")}</Chip>;
  return <Chip tone="neutral">{t("level.normal")}</Chip>;
}

// Agent avatar from the Agents room: rounded square with a 2-letter code.
const AVATAR = {
  coordinator: "bg-accent text-on-accent",
  finance: "bg-voice text-on-voice",
};
export function AgentAvatar({ agent, size = 40, muted = false }) {
  const { t } = useT();
  return (
    <span aria-hidden className={`inline-grid place-items-center rounded-md font-semibold shrink-0 text-label
      ${muted ? "bg-bg text-ink-3" : AVATAR[agent] || "bg-tint-2 text-on-tint"}`} style={{ width: size, height: size }}>
      {t(`agent_code.${agent}`)}
    </span>
  );
}

export function SourceLabel({ source }) {
  const { t } = useT();
  return <span>{t(`source.${source || "unknown"}`)}</span>;
}

export function Spinner({ label }) {
  const { t } = useT();
  return (
    <div className="flex items-center gap-3 text-ink-3 text-small py-10 justify-center" role="status">
      <span className="size-4 rounded-full border-2 border-tint-border border-t-accent animate-spin" />
      {label || t("common.loading")}
    </div>
  );
}

export function ErrorState({ error, onRetry }) {
  const { t } = useT();
  const notFound = error?.status === 404;
  return (
    <div className="text-center py-12 text-ink-2">
      <p className="font-semibold">{notFound ? t("common.not_found") : t("common.error")}</p>
      {!notFound && onRetry && <Button variant="secondary" size="sm" className="mt-3" onClick={onRetry}>{t("common.retry")}</Button>}
    </div>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="text-center py-12 px-4 text-ink-3">
      <p className="font-semibold text-ink-2">{title}</p>
      {children && <div className="mt-2 text-small">{children}</div>}
    </div>
  );
}

export function Overlay({ open, onClose, title, subtitle, children, footer, width = 520 }) {
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose?.();
    document.addEventListener("keydown", onKey);
    ref.current?.querySelector("input, textarea, button")?.focus();
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 bg-black/70" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : undefined}
        className="w-full bg-surface rounded-xl border border-line shadow-2xl p-6 fade-up" style={{ maxWidth: width }}>
        {title && <h2 className="text-[22px] leading-8 font-semibold text-ink">{title}</h2>}
        {subtitle && <p className="text-small text-ink-2 mt-2">{subtitle}</p>}
        <div className="mt-5">{children}</div>
        {footer && <div className="flex flex-wrap justify-end items-center gap-2 mt-6">{footer}</div>}
      </div>
    </div>
  );
}

export function PageHeader({ title, subtitle, back, actions, children }) {
  return (
    <header className="mb-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 flex flex-col gap-1">
          {back && <Link to={back.to} className="text-small font-semibold text-link hover:underline mb-1 inline-flex gap-1"><BackArrow /> {back.label}</Link>}
          <h1 className="text-h1 font-bold text-ink" dir="auto">{title}</h1>
          {subtitle && <div className="text-body text-ink-3">{subtitle}</div>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
      {children}
    </header>
  );
}

export function Bar({ value, max, className = "bg-accent", track = "bg-tint-2" }) {
  const w = max ? Math.max(2, Math.round((value / max) * 100)) : 0;
  return (
    <div className={`h-2 rounded-full ${track} overflow-hidden`}>
      <div className={`h-full rounded-full ${className}`} style={{ width: `${w}%` }} />
    </div>
  );
}

// Live dot with its soft ring (voice = listening, spike = alert).
export function Dot({ tone = "voice", size = 8, pulse = false }) {
  const c = tone === "spike" ? "bg-spike ring-spike-ring" : tone === "accent" ? "bg-accent ring-tint-2" : "bg-voice ring-voice-ring";
  return <span aria-hidden className={`inline-block rounded-full shrink-0 ring-4 ${c} ${pulse ? "live-dot" : ""}`} style={{ width: size, height: size }} />;
}

// Figma Theme toggle: sun / moon in a tint pill; the active side follows the theme.
export function ThemeToggle() {
  const { t } = useT();
  const { theme, setTheme } = useTheme();
  const side = (mode) => `size-9 grid place-items-center rounded-full border transition-colors
    ${theme === mode ? "bg-surface border-line text-link" : "bg-transparent border-transparent text-ink-3 hover:text-ink"}`;
  return (
    <div className="flex gap-1 p-1 rounded-full bg-tint-2" role="group" aria-label={t("nav.theme")}>
      <button type="button" className={side("light")} onClick={() => setTheme("light")} aria-pressed={theme === "light"} aria-label={t("nav.light")}><SunIcon /></button>
      <button type="button" className={side("dark")} onClick={() => setTheme("dark")} aria-pressed={theme === "dark"} aria-label={t("nav.dark")}><MoonIcon /></button>
    </div>
  );
}

// Figma Language toggle: shows the language you can switch TO (English UI shows "AR").
export function LanguageToggle() {
  const { t, lang, toggleLang } = useT();
  return (
    <button type="button" onClick={toggleLang} aria-label={t("nav.switch_language")}
      className="p-1 rounded-full bg-tint-2">
      <span className="grid place-items-center h-9 min-w-9 px-2 rounded-full bg-surface border border-accent text-small font-semibold text-brand">
        {lang === "ar" ? "EN" : "AR"}
      </span>
    </button>
  );
}
