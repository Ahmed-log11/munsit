// Landing (Figma 18:454): product story only. The Figma stats band is not shown: nothing here is backed by data.
import { Brand } from "../components/Layout.jsx";
import { LogoEar } from "../components/icons.jsx";
import { AgentAvatar, Arrow, Button, LanguageToggle, ThemeToggle } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";

const STEPS = ["listen", "understand", "route", "decide", "close"];
const TEAMS = ["network", "product", "digital", "care"];

export default function Landing() {
  const { t } = useT();
  return (
    <div className="min-h-screen bg-bg text-ink">
      <nav className="sticky top-0 z-10 bg-surface/90 backdrop-blur border-b border-line">
        <div className="max-w-[1200px] mx-auto px-6 py-4 flex items-center gap-6">
          <Brand to="/welcome" />
          <div className="hidden md:flex gap-6 text-small font-semibold text-ink-2">
            <a href="#how" className="hover:text-link">{t("landing.nav_how")}</a>
            <a href="#teams" className="hover:text-link">{t("landing.nav_teams")}</a>
          </div>
          <div className="ms-auto flex items-center gap-3">
            <LanguageToggle />
            <ThemeToggle />
            <Button size="sm" to="/">{t("landing.open_app")} <Arrow /></Button>
          </div>
        </div>
      </nav>

      <section className="max-w-[1200px] mx-auto px-6 pt-16 pb-20 grid gap-12 lg:grid-cols-[1.15fr_1fr] items-center">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full bg-tint-2 text-on-tint px-3 py-1 text-label font-semibold">
            <span className="size-2 rounded-full bg-voice live-dot" />{t("landing.kicker")}
          </span>
          <h1 className="mt-5 font-bold leading-tight text-[clamp(34px,2rem+2vw,56px)] tracking-tight">{t("landing.headline")}</h1>
          <p className="mt-5 text-lead text-ink-3 max-w-xl">{t("landing.lead")}</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button to="/">{t("landing.cta")} <Arrow /></Button>
            <Button variant="secondary" to="/phone/c_0001">{t("landing.cta_phone")}</Button>
          </div>
        </div>
        <div className="rounded-2xl bg-band-deep p-8 flex flex-col gap-4">
          <div dir="rtl" lang="ar" className="rounded-xl bg-surface border-2 border-voice p-5">
            <p className="flex items-center gap-2 text-small font-semibold text-voice-ink"><span className="size-2 rounded-full bg-voice" />سمعنا صوتك</p>
            <p className="mt-2 text-[28px] font-bold text-ink">طلبتوا وسوّينا</p>
          </div>
          <div className="flex items-center gap-3 text-on-band-muted">
            <LogoEar size={32} />
            <p className="text-small">{t("landing.promise")}</p>
          </div>
        </div>
      </section>

      <section id="how" className="bg-surface border-y border-line">
        <div className="max-w-[1200px] mx-auto px-6 py-16">
          <h2 className="text-[28px] font-bold mb-8">{t("landing.how_title")}</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {STEPS.map((s, i) => {
              const last = i === STEPS.length - 1;
              return (
                <div key={s} className={`rounded-xl p-5 border ${last ? "bg-accent border-accent text-on-accent" : "bg-bg border-line"}`}>
                  <span className={`grid place-items-center size-9 rounded-full font-semibold num ${last ? "bg-surface text-link" : "bg-tint-2 text-on-tint"}`}>{i + 1}</span>
                  <h3 className="mt-4 text-h3 font-semibold">{t(`landing.step.${s}.title`)}</h3>
                  <p className={`mt-2 text-small ${last ? "text-on-band-muted" : "text-ink-3"}`}>{t(`landing.step.${s}.body`)}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <section id="teams" className="max-w-[1200px] mx-auto px-6 py-16">
        <h2 className="text-[28px] font-bold mb-2">{t("landing.teams_title")}</h2>
        <p className="text-body text-ink-3 mb-8 max-w-2xl">{t("landing.teams_lead")}</p>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {TEAMS.map((d) => (
            <div key={d} className="rounded-xl bg-surface border border-line p-5">
              <AgentAvatar agent={d} />
              <h3 className="mt-4 text-h3 font-semibold">{t(`agent.${d}`)}</h3>
              <p className="mt-2 text-small text-ink-3">{t(`landing.team.${d}`)}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="border-t border-line">
        <div className="max-w-[1200px] mx-auto px-6 py-6 flex flex-wrap items-center justify-between gap-3 text-small text-ink-3">
          <Brand to="/welcome" />
          <span>{t("landing.footer")}</span>
        </div>
      </footer>
    </div>
  );
}
