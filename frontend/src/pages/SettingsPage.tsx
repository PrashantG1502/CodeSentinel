import { getApiBaseUrl } from "../api/client";
import type { ThemePreference } from "../hooks/useTheme";

interface SettingsPageProps {
  themePreference: ThemePreference;
  resolvedTheme: "light" | "dark";
  onChangeTheme: (pref: ThemePreference) => void;
}

const THEME_OPTIONS: ThemePreference[] = ["system", "light", "dark"];

export function SettingsPage({
  themePreference,
  resolvedTheme,
  onChangeTheme,
}: SettingsPageProps) {
  return (
    <div className="stack">
      <h2 style={{ margin: 0, fontSize: "1.4rem" }}>Configuration</h2>

      <div className="card stack">
        <h2 style={{ margin: 0, fontSize: "1.1rem" }}>Theme Preference</h2>
        <span className="help-text">
          Hybrid theme supports system preference or explicit light/dark override
          (currently rendering: <strong>{resolvedTheme}</strong>).
        </span>
        <div className="row">
          {THEME_OPTIONS.map((option) => (
            <button
              key={option}
              type="button"
              className={`btn ${themePreference === option ? "btn-primary" : ""}`}
              onClick={() => onChangeTheme(option)}
              aria-pressed={themePreference === option}
            >
              {option}
            </button>
          ))}
        </div>
      </div>

      <div className="card stack">
        <h2 style={{ margin: 0, fontSize: "1.1rem" }}>Backend Connection</h2>
        <div className="help-text">
          Configured API Base URL (<span className="mono">VITE_API_BASE_URL</span>):{" "}
          <span className="mono">{getApiBaseUrl()}</span>
        </div>
      </div>
    </div>
  );
}
