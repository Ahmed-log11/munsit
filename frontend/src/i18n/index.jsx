// Tiny i18n: <LangProvider> + useT(). Strings live in en.json / ar.json (same keys).
// t("radar.title", { n: 9 }) replaces {n}. pick(obj, "title") returns obj.title_ar in Arabic when present.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import en from "./en.json";
import ar from "./ar.json";

const DICTS = { en, ar };
const STORAGE_KEY = "munsit.lang";
const LangContext = createContext(null);

function initialLang() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "ar" || saved === "en") return saved;
  } catch { /* storage blocked: fall back to Arabic */ }
  return "ar";
}

function lookup(dict, key) {
  return key.split(".").reduce((node, part) => (node == null ? undefined : node[part]), dict);
}

export function LangProvider({ children }) {
  const [lang, setLangState] = useState(initialLang);
  const dir = lang === "ar" ? "rtl" : "ltr";

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = dir;
    try { localStorage.setItem(STORAGE_KEY, lang); } catch { /* ignore */ }
  }, [lang, dir]);

  const t = useCallback((key, vars) => {
    let s = lookup(DICTS[lang], key);
    if (s == null) s = lookup(DICTS.en, key);
    if (s == null) return key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, v);
    return s;
  }, [lang]);

  const pick = useCallback((obj, field) => {
    if (!obj) return "";
    if (lang === "ar") return obj[`${field}_ar`] || obj[field] || "";
    return obj[`${field}_en`] || obj[field] || "";
  }, [lang]);

  const value = useMemo(() => ({
    lang, dir, t, pick,
    setLang: setLangState,
    toggleLang: () => setLangState((l) => (l === "ar" ? "en" : "ar")),
  }), [lang, dir, t, pick]);

  return <LangContext.Provider value={value}>{children}</LangContext.Provider>;
}

export function useT() {
  const ctx = useContext(LangContext);
  if (!ctx) throw new Error("useT() must be used inside <LangProvider>");
  return ctx;
}
