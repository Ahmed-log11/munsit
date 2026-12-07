// Light / dark theme (Figma "Color" collection modes). Sets <html data-theme>, remembered in localStorage.
import { createContext, useContext, useEffect, useState } from "react";

const KEY = "munsit.theme";
const Ctx = createContext({ theme: "light", setTheme: () => {} });

function initial() {
  try { const s = localStorage.getItem(KEY); if (s === "light" || s === "dark") return s; } catch { /* ignore */ }
  return "light";
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(initial);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(KEY, theme); } catch { /* ignore */ }
  }, [theme]);
  return <Ctx.Provider value={{ theme, setTheme }}>{children}</Ctx.Provider>;
}

export const useTheme = () => useContext(Ctx);
