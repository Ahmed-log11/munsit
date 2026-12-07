// Landing page at "/" (docs/design/landing-figma.png). The console (Radar) lives at /radar.
// The hero shows REAL screenshots of the app (assets/landing/, taken with Playwright from the running demo).
// Logical properties only, so Arabic mirrors the whole page.
import { Brand } from "../components/Layout.jsx";
import { Arrow, Button, LanguageToggle, ThemeToggle } from "../components/ui.jsx";
import { useT } from "../i18n/index.jsx";
import radarShot from "../assets/landing/radar-en.webp";
import phoneShot from "../assets/landing/phone-ar.webp";

const STEPS = ["listen", "understand", "propose", "decide", "close"];
const TEAMS = ["network", "product", "marketing", "care"];
const STATS = ["coverage", "second_sim", "portability"];
const WRAP = "max-w-[1440px] mx-auto px-6 sm:px-10 lg:px-20";

function TopBar() {
  const { t } = useT();
  return (
    <header className={`${WRAP} py-6 flex items-center gap-4`}>
      <Brand to="/" />
      <nav aria-label={t("landing.nav_aria")} className="hidden md:flex flex-1 justify-center gap-10 text-body text-ink-2">
        <a href="#how" className="hover:text-link">{t("landing.nav_how")}</a>
        <a href="#teams" className="hover:text-link">{t("landing.nav_teams")}</a>
        <a href="#why" className="hover:text-link">{t("landing.nav_why")}</a>
      </nav>
      <div className="ms-auto md:ms-0 flex items-center gap-2 sm:gap-3">
        <LanguageToggle />
        <span className="hidden sm:contents"><ThemeToggle /></span>
        <Button to="/radar" className="max-sm:px-4">{t("landing.open_console")}</Button>
      </div>
    </header>
  );
}

// Browser window with the real Radar, the real phone overlapping its end edge, and the spike chip.
function HeroVisual() {
  const { t } = useT();
  return (
    <div className="relative pe-[12%] pb-[9%]">
      <figure className="rounded-xl bg-surface border border-line shadow-[0_30px_60px_-20px_rgba(25,21,43,0.25)] overflow-hidden">
        <div className="flex items-center gap-1.5 px-4 h-9 border-b border-line bg-tint" aria-hidden>
          <span className="size-2.5 rounded-full bg-[#e0443e]" />
          <span className="size-2.5 rounded-full bg-[#dea123]" />
          <span className="size-2.5 rounded-full bg-[#1aab29]" />
          <span dir="ltr" className="flex-1 text-center font-mono text-caption text-ink-3 pe-10">munsit.app/radar</span>
        </div>
        <img src={radarShot} alt={t("landing.shot_radar")} width={1800} height={1125}
          className="block w-full aspect-[517/446] object-cover object-left-top" />
      </figure>

      <div className="absolute end-0 top-[9%] w-[37%] rounded-[16%/7.4%] bg-band-deep p-[2.6%] shadow-[0_30px_60px_-15px_rgba(25,21,43,0.45)] ring-1 ring-black/10">
        <div className="relative overflow-hidden rounded-[13%/6%] bg-bg">
          <span aria-hidden className="absolute top-[1.6%] left-1/2 -translate-x-1/2 w-[34%] h-[3.2%] rounded-full bg-band-deep" />
          <img src={phoneShot} alt={t("landing.shot_phone")} width={780} height={1688} className="block w-full h-auto" />
        </div>
      </div>

      <p className="absolute bottom-[17%] start-3 lg:-start-6 inline-flex items-center gap-3 rounded-full bg-spike-bg border border-spike-border
        px-4 py-2.5 shadow-[0_12px_30px_-10px_rgba(201,42,62,0.35)] text-small sm:text-body font-semibold text-ink whitespace-nowrap">
        <span aria-hidden className="size-2.5 rounded-full bg-spike ring-4 ring-spike-ring" />
        {t("landing.spike_chip")}
      </p>
    </div>
  );
}

function Hero() {
  const { t } = useT();
  return (
    <section className={`${WRAP} pt-12 lg:pt-24 pb-16 lg:pb-20 grid gap-12 lg:gap-14 lg:grid-cols-2 items-center`}>
      <div>
        <span className="inline-flex items-center gap-2 rounded-full bg-tint-2 text-on-tint px-4 py-1.5 text-small font-semibold">
          <span aria-hidden className="size-2 rounded-full bg-voice" />{t("landing.kicker")}
        </span>
        <h1 className="mt-8 font-bold tracking-tight leading-[1.08] text-[clamp(38px,1.4rem+3.2vw,62px)]">
          <span className="block text-ink">{t("landing.headline_1")}</span>
          <span className="block text-brand">{t("landing.headline_2")}</span>
        </h1>
        <p className="mt-8 text-lead text-ink-2 max-w-[600px]">{t("landing.lead")}</p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Button to="/radar">{t("landing.cta_demo")} <Arrow /></Button>
          <Button variant="secondary" onClick={() => { history.replaceState(null, "", "#how"); document.getElementById("how")?.scrollIntoView({ behavior: "smooth" }); }}>
            {t("landing.cta_how")}
          </Button>
        </div>
      </div>
      <HeroVisual />
    </section>
  );
}

function HowItWorks() {
  const { t } = useT();
  return (
    <section id="how" className={`${WRAP} py-16 scroll-mt-4`}>
      <p className="text-small font-semibold uppercase tracking-wide text-link">{t("landing.how_label")}</p>
      <h2 className="mt-2 text-[clamp(26px,1rem+1.4vw,36px)] leading-tight font-bold">{t("landing.how_title")}</h2>
      <ol className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {STEPS.map((s, i) => {
          const last = i === STEPS.length - 1;
          return (
            <li key={s} className={`rounded-xl border p-6 min-h-[200px] ${last ? "bg-accent border-accent text-on-accent" : "bg-surface border-line"}`}>
              <span className={`grid place-items-center size-10 rounded-md text-body font-semibold num ${last ? "bg-surface text-link" : "bg-tint-2 text-on-tint"}`}>{i + 1}</span>
              <h3 className="mt-6 text-[19px] leading-7 font-semibold">{t(`landing.step.${s}.title`)}</h3>
              <p className={`mt-3 text-body ${last ? "text-on-band-muted" : "text-ink-3"}`}>{t(`landing.step.${s}.body`)}</p>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Teams() {
  const { t } = useT();
  return (
    <section id="teams" className={`${WRAP} py-16 scroll-mt-4`}>
      <h2 className="text-[clamp(26px,1rem+1.4vw,36px)] leading-tight font-bold">{t("landing.teams_title")}</h2>
      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {TEAMS.map((d) => (
          <div key={d} className="rounded-xl bg-surface border border-line p-6 min-h-[140px]">
            <span aria-hidden className="block w-8 h-1 rounded-full bg-accent" />
            <h3 className="mt-5 text-[19px] leading-7 font-semibold">{t(`landing.team.${d}.title`)}</h3>
            <p className="mt-2 text-body text-ink-2">{t(`landing.team.${d}.body`)}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function Why() {
  const { t } = useT();
  return (
    <section id="why" aria-label={t("landing.why_title")} className={`${WRAP} py-16 scroll-mt-4`}>
      <div className="rounded-2xl bg-band text-on-accent px-8 sm:px-12 py-12 sm:py-14 grid gap-10 md:grid-cols-3">
        {STATS.map((s) => (
          <div key={s}>
            <p className="font-bold leading-none tracking-tight text-[clamp(48px,2rem+2.4vw,72px)]">{t(`landing.stat.${s}.value`)}</p>
            <p className="mt-4 text-lead text-on-band-muted">{t(`landing.stat.${s}.label`)}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

export default function Landing() {
  const { t } = useT();
  return (
    <div className="min-h-screen bg-bg text-ink overflow-x-clip">
      <TopBar />
      <main>
        <Hero />
        <HowItWorks />
        <Teams />
        <Why />
      </main>
      <footer className={`${WRAP} pt-8 pb-10`}>
        <div className="border-t border-line pt-8 flex flex-wrap items-center justify-between gap-3 text-body text-ink-3">
          <span>{t("landing.footer")}</span>
          <span>{t("landing.team_name")}</span>
        </div>
      </footer>
    </div>
  );
}
