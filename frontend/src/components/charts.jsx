// Charts in the Figma style, colors from the theme tokens (work in light and dark).
// Time always runs left to right in both languages.
import { Area, AreaChart, CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis } from "recharts";
import { useT } from "../i18n/index.jsx";
import { num, pct, shortDate } from "../lib/format.js";

const AXIS = { fontSize: 12, fill: "var(--ink-3)" };
const tooltip = { contentStyle: { borderRadius: 12, border: "1px solid var(--line)", background: "var(--surface)", color: "var(--ink)", fontSize: 13 } };
const OPERATOR_NAMES = { stc: "stc", mobily: "Mobily", zain: "Zain", virgin: "Virgin Mobile" };

export function DailyChart({ data, height = 220 }) {
  const { t, lang } = useT();
  if (!data?.length) return null;
  const avg = data.reduce((s, d) => s + d.count, 0) / data.length;
  return (
    <div dir="ltr" style={{ height }}>
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 8, right: 4, left: -24, bottom: 0 }}>
          <XAxis dataKey="date" tick={AXIS} tickFormatter={(d) => shortDate(d, lang)} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis tick={AXIS} allowDecimals={false} tickLine={false} axisLine={false} />
          <Tooltip {...tooltip} labelFormatter={(d) => shortDate(d, lang)} formatter={(v) => [num(v), t("chart.posts")]} />
          <ReferenceLine y={avg} stroke="var(--chart-400)" strokeDasharray="4 4" />
          <Area type="linear" dataKey="count" stroke="var(--accent)" strokeWidth={2.5} fill="var(--tint-2)" fillOpacity={1}
            dot={false} activeDot={{ r: 4, fill: "var(--accent)" }} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

// Before (real) vs after (projected / simulated). Shaded "after" zone with the approval marker, as in Figma.
export function ImpactChart({ before, after, markerLabel, height = 260 }) {
  const { t, lang } = useT();
  const rows = [
    ...(before || []).map((d) => ({ date: d.date, before: d.count })),
    ...(after || []).map((d) => ({ date: d.date, after: d.count })),
  ];
  if (before?.length && after?.length) rows[before.length - 1].after = before[before.length - 1].count;
  if (!rows.length) return null;
  const start = before?.length ? before[before.length - 1].date : after?.[0]?.date;
  const end = rows[rows.length - 1].date;
  return (
    <div dir="ltr" style={{ height }}>
      <ResponsiveContainer>
        <LineChart data={rows} margin={{ top: 28, right: 4, left: -24, bottom: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="date" tick={AXIS} tickFormatter={(d) => shortDate(d, lang)} tickLine={false} axisLine={false} minTickGap={28} />
          <YAxis tick={AXIS} allowDecimals={false} tickLine={false} axisLine={false} />
          <Tooltip {...tooltip} labelFormatter={(d) => shortDate(d, lang)}
            formatter={(v, k) => [num(v), k === "before" ? t("impact.before") : t("impact.after_label")]} />
          {after?.length > 0 && <ReferenceArea x1={start} x2={end} fill="var(--tint)" fillOpacity={1} />}
          {after?.length > 0 && (
            <ReferenceLine x={start} stroke="var(--accent)" strokeWidth={2}
              label={markerLabel ? { value: markerLabel, position: "top", fill: "var(--accent)", fontSize: 12, fontWeight: 600 } : undefined} />
          )}
          <Line type="monotone" dataKey="before" stroke="var(--accent)" strokeWidth={2.5} dot={false} connectNulls={false} />
          <Line type="monotone" dataKey="after" stroke="var(--accent)" strokeWidth={2.5} strokeDasharray="6 5" dot={false} connectNulls={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

// Ask Munsit chart spec {type, x, y, data}. Bars render as the Figma labelled bar list; lines as a line chart.
export function SpecChart({ chart, height = 240 }) {
  const { lang } = useT();
  if (!chart?.data?.length) return null;
  const isDate = chart.x === "date";
  const isPct = /pct|percent/.test(chart.y);
  const fmtX = (v) => (isDate ? shortDate(v, lang) : chart.x === "operator" ? (OPERATOR_NAMES[v] || String(v)) : String(v));
  const fmtY = (v) => (isPct ? pct(v) : num(v));
  if (chart.type !== "line") {
    const rows = [...chart.data].sort((a, b) => b[chart.y] - a[chart.y]);
    const max = Math.max(...rows.map((r) => r[chart.y]), 1);
    const fills = ["bg-accent", "bg-chart-400", "bg-chart-300", "bg-chart-300"];
    return (
      <ul className="flex flex-col gap-4">
        {rows.map((r, i) => (
          <li key={i} className="flex flex-col gap-2">
            <div className="flex justify-between gap-3 text-small">
              <span className="text-ink-2" dir="auto">{fmtX(r[chart.x])}</span>
              <span className="font-semibold text-ink num">{fmtY(r[chart.y])}</span>
            </div>
            <div className="h-2.5 rounded-full bg-surface overflow-hidden">
              <div className={`h-full rounded-full ${fills[Math.min(i, fills.length - 1)]}`} style={{ width: `${Math.max(2, (r[chart.y] / max) * 100)}%` }} />
            </div>
          </li>
        ))}
      </ul>
    );
  }
  return (
    <div dir="ltr" style={{ height }}>
      <ResponsiveContainer>
        <LineChart data={chart.data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey={chart.x} tick={AXIS} tickFormatter={fmtX} tickLine={false} axisLine={false} minTickGap={20} />
          <YAxis tick={AXIS} tickFormatter={fmtY} tickLine={false} axisLine={false} />
          <Tooltip {...tooltip} labelFormatter={fmtX} formatter={(v) => [fmtY(v), chart.y]} />
          <Line type="monotone" dataKey={chart.y} stroke="var(--accent)" strokeWidth={2.5} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
