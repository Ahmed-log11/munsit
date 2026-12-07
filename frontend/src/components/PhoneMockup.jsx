// Phone mockup for the landing hero: an iPhone-style device (titanium rim, black bezel, Dynamic Island, side
// buttons) showing the customer's home screen from the Figma (docs/design/landing-figma.png): balance card +
// the "طلبتوا وسوّينا" message. Built in code, not a screenshot: it stays sharp and follows the theme.
// Laid out at the real device size (390x844 screen) and scaled to the width of its parent.
// Always Arabic and right-to-left, like the real phone page (pages/Phone.jsx).
import { useLayoutEffect, useRef, useState } from "react";
import ar from "../i18n/ar.json";
import { MoonIcon, SunIcon, TabIcons } from "./icons.jsx";

const t = (key) => key.split(".").reduce((n, k) => n?.[k], ar) ?? key;
const p = (key) => t(`landing.phone.${key}`);

const RIM = 6;        // titanium rim
const BEZEL = 12;     // black glass border
const SCREEN_W = 390;
const SCREEN_H = 844;
const DEVICE_W = SCREEN_W + 2 * (RIM + BEZEL);
const DEVICE_H = SCREEN_H + 2 * (RIM + BEZEL);

function StatusBar() {
  return (
    <div className="relative h-[54px] px-8 flex items-center justify-between text-[16px] font-semibold text-ink">
      <span className="w-14 num">9:41</span>
      <span className="absolute left-1/2 top-[11px] -translate-x-1/2 w-[122px] h-[35px] rounded-full bg-black" />
      <span className="flex items-center gap-1.5" dir="ltr">
        <svg width="18" height="12" viewBox="0 0 18 12" fill="currentColor"><rect x="0" y="8" width="3" height="4" rx="1" /><rect x="5" y="5.5" width="3" height="6.5" rx="1" /><rect x="10" y="3" width="3" height="9" rx="1" /><rect x="15" y="0" width="3" height="12" rx="1" /></svg>
        <svg width="27" height="13" viewBox="0 0 27 13" fill="none"><rect x="0.5" y="0.5" width="23" height="12" rx="3.5" stroke="currentColor" opacity=".4" /><rect x="2" y="2" width="20" height="9" rx="2" fill="currentColor" /><path d="M25 4.5v4c.8-.3 1.3-1.1 1.3-2s-.5-1.7-1.3-2z" fill="currentColor" opacity=".45" /></svg>
      </span>
    </div>
  );
}

function Screen() {
  return (
    <div dir="rtl" lang="ar" className="relative flex flex-col bg-bg text-ink text-start" style={{ width: SCREEN_W, height: SCREEN_H }}>
      <StatusBar />

      <header className="px-5 pt-2 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="grid place-items-center size-12 rounded-full bg-tint-2 text-brand text-[22px] font-bold">{p("initial")}</span>
          <div>
            <p className="text-[13px] leading-5 text-ink-3">{p("greeting")}</p>
            <p className="text-[20px] leading-7 font-bold">{p("name")}</p>
          </div>
        </div>
        <span className="flex gap-1 p-1 rounded-full bg-tint-2">
          <span className="size-9 grid place-items-center rounded-full bg-surface border border-line text-link"><SunIcon /></span>
          <span className="size-9 grid place-items-center rounded-full text-ink-3"><MoonIcon /></span>
        </span>
      </header>

      <section className="mx-4 mt-4 rounded-[22px] bg-band text-on-accent px-5 pt-4 pb-4">
        <p className="text-[13px] text-on-band-muted">{p("balance_label")}</p>
        <div className="mt-1 flex items-center justify-between">
          <p className="text-[38px] leading-[48px] font-bold">{p("balance")}</p>
          <span className="rounded-full bg-white text-[#5529c2] px-5 py-2 text-[14px] font-semibold">{p("top_up")}</span>
        </div>
        <div className="mt-3 border-t border-white/15 pt-3 flex items-center justify-between text-[13px] text-on-band-muted">
          <span>{p("data_label")}</span>
          <span>{p("data_left")}</span>
        </div>
        <div className="mt-2.5 h-2 rounded-full bg-white/10 flex overflow-hidden">
          <span className="h-full w-[10%] bg-voice" />
          <span className="h-full w-[90%] bg-accent" />
        </div>
        <span className="mt-3 inline-flex items-center gap-2 rounded-full bg-voice-bg text-voice-ink px-3 py-1 text-[13px] font-semibold">
          <span className="size-2 rounded-full bg-voice" />{p("expires")}
        </span>
      </section>

      <section className="mx-4 mt-3 rounded-[22px] bg-surface border-2 border-voice-border px-5 pt-4 pb-5">
        <p className="flex items-center gap-2 text-[13px] font-semibold text-voice-ink">
          <span className="size-2 rounded-full bg-voice" />{p("heard")}
        </p>
        <p className="mt-1.5 text-[34px] leading-[46px] font-bold">{p("title")}</p>
        <p className="mt-1 text-[14px] leading-6 text-ink-2">{p("body")}</p>
        <div className="mt-3 rounded-2xl bg-tint p-3">
          <div className="flex items-center justify-between">
            <p className="text-[17px] font-bold">{p("plan")}</p>
            <span className="rounded-full bg-tint-2 text-brand px-2.5 py-0.5 text-[12px] font-semibold">{p("new")}</span>
          </div>
          <div className="mt-2.5 grid grid-cols-3 gap-2">
            {["validity", "data", "price"].map((k) => (
              <div key={k} className="rounded-xl bg-surface py-2 text-center">
                <p className="text-[15px] font-semibold">{p(`${k}_value`)}</p>
                <p className="text-[12px] text-ink-3">{p(k)}</p>
              </div>
            ))}
          </div>
        </div>
        <p className="mt-3 h-[52px] grid place-items-center rounded-2xl bg-voice text-on-voice text-[17px] font-bold">{p("renew")}</p>
      </section>

      <nav className="mt-auto border-t border-line bg-surface pt-2.5 pb-8 grid grid-cols-4 text-[12px] text-ink-2">
        {["home", "plans", "support", "account"].map((k) => {
          const Icon = TabIcons[k];
          return <span key={k} className="flex flex-col items-center gap-1 text-ink"><Icon /><span className="text-ink-2">{t(`phone.tab.${k}`)}</span></span>;
        })}
      </nav>
      <span className="absolute bottom-2 left-1/2 -translate-x-1/2 w-[134px] h-[5px] rounded-full bg-ink" />
    </div>
  );
}

export default function PhoneMockup({ label, className = "relative" }) {
  const ref = useRef(null);
  const [scale, setScale] = useState(0.5);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const fit = () => setScale(el.clientWidth / DEVICE_W);
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <div ref={ref} role="img" aria-label={label} className={className} style={{ height: DEVICE_H * scale }}>
      <div aria-hidden className="absolute top-0 left-0 origin-top-left" style={{ width: DEVICE_W, height: DEVICE_H, transform: `scale(${scale})` }}>
        {/* side buttons: action + volume on the left, power on the right */}
        <span className="absolute -left-[3px] top-[150px] w-[4px] h-[34px] rounded-l-sm bg-[#3b3842]" />
        <span className="absolute -left-[3px] top-[210px] w-[4px] h-[64px] rounded-l-sm bg-[#3b3842]" />
        <span className="absolute -left-[3px] top-[288px] w-[4px] h-[64px] rounded-l-sm bg-[#3b3842]" />
        <span className="absolute -right-[3px] top-[240px] w-[4px] h-[100px] rounded-r-sm bg-[#3b3842]" />
        {/* titanium rim → black bezel → screen */}
        <div className="absolute inset-0 rounded-[66px] bg-gradient-to-b from-[#4a4652] via-[#2b2830] to-[#4a4652]
          shadow-[0_40px_80px_-20px_rgba(25,21,43,0.55),0_0_0_1px_rgba(0,0,0,0.25)]" style={{ padding: RIM }}>
          <div className="h-full rounded-[60px] bg-[#0b0a0f]" style={{ padding: BEZEL }}>
            <div className="h-full rounded-[48px] overflow-hidden">
              <Screen />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
