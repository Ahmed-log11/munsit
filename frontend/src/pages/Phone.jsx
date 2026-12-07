// Customer phone (Figma 19:467), opened on a real phone at the demo: Arabic and right-to-left whatever the app
// language, 360-430px wide. Notifications arrive live over WS /customer/{id}/notifications.
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, subscribe } from "../api.js";
import { LogoEar, TabIcons } from "../components/icons.jsx";
import { ThemeToggle } from "../components/ui.jsx";
import ar from "../i18n/ar.json";

const t = (key) => key.split(".").reduce((n, k) => n?.[k], ar) ?? key;
const toArabicDigits = (s) => String(s).replace(/\d/g, (d) => "٠١٢٣٤٥٦٧٨٩"[d]);
const clock = (d) => toArabicDigits(d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }));

export default function Phone() {
  const { customerId } = useParams();
  const [notes, setNotes] = useState([]);
  const [renewed, setRenewed] = useState(false);
  const [conn, setConn] = useState("offline"); // offline (before the first connect) | connected | reconnecting
  const connected = conn === "connected";
  const [now, setNow] = useState(() => new Date());

  useEffect(() => { const id = setInterval(() => setNow(new Date()), 30000); return () => clearInterval(id); }, []);
  useEffect(() => {
    document.documentElement.lang = "ar";
    document.documentElement.dir = "rtl";
    let alive = true; // ignore the close of a socket this effect already replaced
    // Id of the newest stored notification already seen (or older than this page): after a reconnect, only a
    // newer one is shown, i.e. one pushed while the socket was down.
    let seenId;
    const markSeen = () => api.latestNotification(customerId).then((n) => { seenId = n?.id ?? null; }).catch(() => {});
    const close = subscribe(`/customer/${customerId}/notifications`,
      (n) => { if (!alive) return; setNotes((prev) => [{ ...n, at: new Date() }, ...prev]); markSeen(); },
      {
        reconnect: true,
        onOpen: (again) => {
          if (!alive) return;
          setConn("connected");
          if (!again) { markSeen(); return; }
          api.latestNotification(customerId).then((n) => {
            if (!alive || !n?.id || seenId === undefined || n.id === seenId) return;
            seenId = n.id;
            setNotes((prev) => [{ ...n, at: n.sent_at ? new Date(n.sent_at) : new Date() }, ...prev]);
          }).catch(() => {});
        },
        onReconnecting: () => alive && setConn("reconnecting"),
        onClose: () => alive && setConn("offline"),
      });
    return () => { alive = false; close(); };
  }, [customerId]);

  const latest = notes[0];
  const hour = now.getHours();
  const greeting = hour < 12 ? t("phone.morning") : hour < 18 ? t("phone.afternoon") : t("phone.evening");
  return (
    <div dir="rtl" lang="ar" className="min-h-screen bg-band-deep flex justify-center sm:py-8">
      <div className="w-full max-w-[430px] min-h-screen sm:min-h-[820px] sm:rounded-[40px] bg-bg overflow-hidden flex flex-col sm:border-8 sm:border-black/80">
        <div className="px-6 pt-3 pb-1 flex items-center justify-between text-caption font-semibold text-ink">
          <span className="num">{clock(now)}</span>
          <span className="flex items-center gap-1.5 text-ink-3">
            <span className={`size-2 rounded-full ${connected ? "bg-voice live-dot" : "bg-line-strong"}`} />
            {connected ? t("phone.connected") : conn === "reconnecting" ? t("phone.reconnecting") : t("phone.offline")}
          </span>
        </div>

        <header className="px-5 pt-4 pb-2 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <LogoEar size={36} />
            <div>
              <h1 className="text-[22px] leading-7 font-bold text-ink">{greeting}</h1>
              <p className="text-small text-ink-3">{t("phone.subtitle")}</p>
            </div>
          </div>
          <ThemeToggle />
        </header>

        <main className="flex-1 px-4 py-4 flex flex-col gap-4">
          {!latest && (
            <div className="m-auto text-center text-ink-3 px-6">
              <p className="font-semibold text-ink-2">{t("phone.empty_title")}</p>
              <p className="text-small mt-1">{t("phone.empty_hint")}</p>
            </div>
          )}

          {latest && (
            <article className="rounded-2xl bg-surface border-2 border-voice p-5 shadow-lg fade-up">
              <p className="flex items-center gap-2 text-small font-semibold text-voice-ink">
                <span className="size-2 rounded-full bg-voice" aria-hidden />{t("phone.heard_you")}
                <span className="ms-auto text-caption font-normal text-ink-3 num">{clock(latest.at)}</span>
              </p>
              <h2 className="mt-2 text-[30px] leading-10 font-bold text-ink">{latest.title_ar}</h2>
              <p className="mt-2 text-body text-ink-2">{latest.body_ar}</p>
              {latest.offer?.price_sar != null && (
                <div className="mt-4 rounded-xl bg-tint p-4 flex items-center justify-between gap-3">
                  <span className="text-small font-semibold text-on-tint">{t("phone.bundle")}</span>
                  <span className="rounded-md bg-surface px-3 py-2 text-[24px] font-bold text-ink num">
                    {toArabicDigits(latest.offer.price_sar)} <span className="text-small font-medium text-ink-3">{t("phone.sar")}</span>
                  </span>
                </div>
              )}
              {latest.offer?.plan_id && (renewed ? (
                <div className="mt-4 rounded-xl bg-fixed-bg text-fixed-ink p-4 text-center font-semibold fade-up">{t("phone.renewed")}</div>
              ) : (
                <button type="button" onClick={() => setRenewed(true)}
                  className="mt-4 w-full h-14 rounded-xl bg-voice text-on-voice font-bold text-lead active:opacity-90">
                  {t("phone.renew")}
                </button>
              ))}
              <p className="mt-3 text-caption text-ink-3 text-center">{t("phone.footer")}</p>
            </article>
          )}

          {notes.slice(1).map((n, i) => (
            <div key={i} className="rounded-xl bg-surface border border-line p-4 text-small text-ink-2">
              <b className="text-ink">{n.title_ar}</b> — {n.body_ar}
            </div>
          ))}
        </main>

        <nav aria-hidden className="border-t border-line bg-surface px-4 py-3 grid grid-cols-4 text-caption text-ink-3">
          {["home", "plans", "support", "account"].map((k, i) => {
            const Icon = TabIcons[k];
            return (
              <span key={k} className={`flex flex-col items-center gap-1 ${i === 0 ? "text-brand font-semibold" : ""}`}>
                <Icon />{t(`phone.tab.${k}`)}
              </span>
            );
          })}
        </nav>
      </div>
    </div>
  );
}
