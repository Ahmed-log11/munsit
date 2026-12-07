# Chat H: Landing page from the Figma, "/" = landing, Radar → "/radar"

Design: `docs/design/landing-figma.png`. Screenshots: `docs/reviews/screens-H/`.

## 1. Files changed

| File | Change |
|---|---|
| `frontend/src/pages/Landing.jsx` | Rebuilt from the Figma: top bar, hero (with real screenshots), How it works, Teams, Why Munsit stats band, footer |
| `frontend/src/assets/landing/radar-en.webp` | **New.** Real Radar screenshot (EN, 1440x900 viewport, light, 1.5x), 81 KB |
| `frontend/src/components/PhoneMockup.jsx` | **New (follow-up).** The hero phone is now a coded iPhone-style mockup (titanium rim, Dynamic Island, side buttons) with the Figma phone content: status bar 9:41, "مساء الخير / سارة", balance card ٤٥ ريال with data bar and "باقتك تنتهي بعد ٣ أيام", the "طلبتوا وسوّينا" card with the ٣٠ يوم / ٣٠ جيجا / ٧٩ ريال plan tiles, and the tab bar. It is laid out at 390x844 and scaled to fit, follows light/dark, and is always Arabic (like `/phone`). Strings are in `landing.phone.*` in both i18n files. The earlier `phone-ar.webp` screenshot was removed |
| `frontend/src/i18n/en.json`, `ar.json` | `landing.*` block replaced with the new strings. Old landing keys removed (nothing else used them). Nothing outside `landing` changed |
| `frontend/src/App.jsx` | Routes: `/` → Landing, `/radar` → Radar, `/welcome` → redirect to `/`. NotFound gets a link to `/radar` |
| `frontend/src/components/Layout.jsx` | The "Pain radar" nav item → `/radar`. The sidebar logo still goes to `/` (the landing page) |
| `frontend/src/pages/Ask.jsx`, `Impact.jsx`, `Problem.jsx` | Back links → `/radar` |
| `infra/e2e_demo.py` | Screens list: `landing` at `/` and `radar` at `/radar` (the `welcome` entry is removed). The story and ask steps now open `/radar`. New check: `/welcome` redirects to `/` |

No other page's look or behavior changed. There are no new npm packages and no LLM calls. The WebP files were encoded by headless Chromium's canvas, so Pillow was not needed.

## 2. Routing changes (every link)

| Where | Before | After |
|---|---|---|
| `App.jsx` route | `/welcome` = Landing, index `/` = Radar | `/` = Landing, `/radar` = Radar, `/welcome` → `<Navigate to="/" replace>` |
| `App.jsx` NotFound | no link | link "← Pain radar" → `/radar` |
| `Layout.jsx` `Brand` default `to` (sidebar logo and mobile top bar logo) | `/` | `/` (kept: the console logo goes back to the landing page, user request) |
| `Layout.jsx` NavItem "Pain radar" (and its active match) | `/` | `/radar` |
| `Ask.jsx` back link "← Pain radar" | `/` | `/radar` |
| `Impact.jsx` "Back to the radar →" | `/` | `/radar` |
| `Problem.jsx` PageHeader back link | `/` | `/radar` |
| `Landing.jsx` logo | `/welcome` | `/` (the landing itself) |
| `Landing.jsx` "Open console" and "See the live demo →" | `/` | `/radar` |

I searched all of `frontend/src` for `to="/"`, `navigate("/")`, `href="/"`, `"/welcome"` and `'/'`. None are left. `vercel.json` already rewrites every path to `index.html`, so `/radar` works when deployed.

## 3. Test results

- `npm run build`: **passes**. The only warning is the chunk-size one (>500 kB), which was already there.
- `python infra/e2e_demo.py --frontend-url http://localhost:5173 --api-url http://localhost:8000` (backend `LLM_CACHE_ONLY=true USE_MCP=true`, no `--reload`, run after `infra.reset` and a backend restart). Output is in `docs/reviews/screens-H/e2e/`.
  - **screens PASS**: 10 screens (landing `/`, radar `/radar`, and the other 8) × AR/EN × desktop/390 px. All have 0 console errors, 0 failed requests, 0 px overflow and the correct RTL/LTR, plus 4/4 `/welcome` → `/` redirect checks.
  - **story PASS**: 12/12. Agents took 10.8 s and the phone notification arrived 2.0 s after approval. The numbers 154, 1,374, 1,182 and -3.8% were all seen.
  - **ask PASS**: 8/8.
- My own landing check (8 variants: EN/AR × desktop/phone × light/dark): 0 px horizontal overflow and 0 console errors in every one.
- At the end: both servers stopped, `infra.reset` → `RESET OK`.

## 4. Remaining differences from the Figma

1. **The Radar screenshot is real, so its content differs from the mock.** Our Radar shows "Listening · 4 sources", 7,370 posts and its own bubble labels. The Figma mock shows 6 sources and 12,720 posts.
2. **The phone mockup copies the Figma, not our live data.** It shows the Figma offer (٧٩ ريال, ٣٠ جيجا). The real notification the demo sends is ٧٥ ريال / ١٥ جيجا. If both appear on stage, align one of them.
3. **The "▲ 24%" in the spike chip is copied from the Figma, as asked.** The Radar does not compute that number. If a judge asks, it is illustrative.
4. **The stats (41%, 37%, Free) are hard-coded text from the Figma.** They are market facts for the pitch, not data from our backend.
5. **Arabic mode keeps the English Radar screenshot** (as specified). The frame mirrors: the phone moves to the left and the spike chip to the right.
6. **Below 640 px the theme toggle in the top bar is hidden** so that the logo, AR and "Open console" fit at 360–390 px. This is the same rule as the previous landing.
7. Small sizing differences: the browser frame is slightly shorter than in the Figma, and the headline is 62 px instead of about 64 px. The "How it works" button is a `<button>` that scrolls to `#how`, because `Button` has no anchor mode. It looks the same.

## 5. WhatsApp line for Hassan

> حسان، الصفحة الرئيسية الجديدة جاهزة على "/" ومطابقة للفيقما، والرادار انتقل إلى "/radar" وكل الروابط تحدّثت. عدّلت بس Landing.jsx والراوتنق والنصوص، وباقي صفحاتك ما لمستها. الصور الحقيقية في assets/landing، والاختبارات كلها ناجحة ✅ القط في docs/reviews/screens-H
