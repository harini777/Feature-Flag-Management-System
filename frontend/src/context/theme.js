import { createContext, useContext, useLayoutEffect, useState } from "react";

const ThemeContext = createContext(null);
const preferenceKey = "appearance";
const systemDarkQuery = "(prefers-color-scheme: dark)";

function readPreference() {
  const saved = localStorage.getItem(preferenceKey);
  return saved === "light" || saved === "dark" ? saved : "system";
}

export function ThemeProvider({ children }) {
  const [preference, setPreference] = useState(readPreference);

  useLayoutEffect(() => {
    const system = window.matchMedia?.(systemDarkQuery);
    const applyPreference = () => {
      const dark = preference === "dark" || (preference === "system" && system?.matches);
      const root = document.documentElement;
      root.dataset.theme = dark ? "dark" : "light";
      const color = getComputedStyle(root).getPropertyValue("--background").trim();
      if (color) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
    };
    const syncPreference = (event) => {
      if (event.key === preferenceKey || event.key === null) setPreference(readPreference());
    };

    applyPreference();
    system?.addEventListener?.("change", applyPreference);
    window.addEventListener("storage", syncPreference);
    return () => {
      system?.removeEventListener?.("change", applyPreference);
      window.removeEventListener("storage", syncPreference);
    };
  }, [preference]);

  const changePreference = (value) => {
    localStorage.setItem(preferenceKey, value);
    setPreference(value);
  };

  return <ThemeContext.Provider value={{ preference, changePreference }}>{children}</ThemeContext.Provider>;
}

export const useTheme = () => useContext(ThemeContext);
