// Number / date formatting. Digits stay Latin in both languages (as in the data and the design).
const nf = new Intl.NumberFormat("en-US");

export const num = (n) => (n == null || Number.isNaN(n) ? "–" : nf.format(n));
export const pct = (n, digits = 1) => (n == null ? "–" : `${Number(n).toFixed(digits).replace(/\.0$/, "")}%`);
export const signedPct = (n) => (n == null ? null : `${n > 0 ? "+" : ""}${Number(n).toFixed(1).replace(/\.0$/, "")}%`);
export const sar = (n) => (n == null ? "–" : `${Number(n).toFixed(2).replace(/\.00$/, "")}`);

export function shortDate(iso, lang) {
  if (!iso) return "";
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-SA-u-nu-latn-ca-gregory" : "en-GB", { day: "numeric", month: "short" }).format(d);
}

export function longDate(iso, lang) {
  if (!iso) return "";
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-SA-u-nu-latn-ca-gregory" : "en-GB", { day: "numeric", month: "long", year: "numeric" }).format(d);
}
