import { useCallback, useEffect, useState } from "react";

export type ThemePreference = "system" | "light" | "dark";

const THEME_STORAGE_KEY = "codesentinel.theme";

function readStoredTheme(): ThemePreference {
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (raw === "light" || raw === "dark" || raw === "system") {
      return raw;
    }
  } catch {
    // Ignore storage access restrictions
  }
  return "system";
}

function resolveEffectiveTheme(pref: ThemePreference): "light" | "dark" {
  if (pref === "light" || pref === "dark") return pref;
  if (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches
  ) {
    return "dark";
  }
  return "light";
}

export function useTheme() {
  const [preference, setPreference] = useState<ThemePreference>(readStoredTheme);
  const [resolved, setResolved] = useState<"light" | "dark">(() =>
    resolveEffectiveTheme(readStoredTheme())
  );

  useEffect(() => {
    const nextResolved = resolveEffectiveTheme(preference);
    setResolved(nextResolved);
    document.documentElement.setAttribute("data-theme", nextResolved);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, preference);
    } catch {
      // Ignore storage errors
    }

    if (preference !== "system" || typeof window.matchMedia !== "function") {
      return;
    }

    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = () => {
      const updated = media.matches ? "dark" : "light";
      setResolved(updated);
      document.documentElement.setAttribute("data-theme", updated);
    };
    media.addEventListener("change", listener);
    return () => media.removeEventListener("change", listener);
  }, [preference]);

  const cycleTheme = useCallback(() => {
    setPreference((prev) =>
      prev === "system" ? "light" : prev === "light" ? "dark" : "system"
    );
  }, []);

  return { preference, resolved, setPreference, cycleTheme };
}
