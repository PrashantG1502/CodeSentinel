import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { useTheme } from "./hooks/useTheme";
import { DashboardPage } from "./pages/DashboardPage";
import { NewRunPage } from "./pages/NewRunPage";
import { RepositoriesPage } from "./pages/RepositoriesPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SignInNoticePage } from "./pages/SignInNoticePage";

export function AppRoutes() {
  const { preference, resolved, setPreference, cycleTheme } = useTheme();

  return (
    <AppShell
      themePreference={preference}
      resolvedTheme={resolved}
      onCycleTheme={cycleTheme}
    >
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/run/new" element={<NewRunPage />} />
        <Route path="/run/:id" element={<RunDetailPage />} />
        <Route path="/repositories" element={<RepositoriesPage />} />
        <Route
          path="/settings"
          element={
            <SettingsPage
              themePreference={preference}
              resolvedTheme={resolved}
              onChangeTheme={setPreference}
            />
          }
        />
        <Route
          path="/settings/theme"
          element={
            <SettingsPage
              themePreference={preference}
              resolvedTheme={resolved}
              onChangeTheme={setPreference}
            />
          }
        />
        <Route path="/signin" element={<SignInNoticePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

export function App() {
  return <AppRoutes />;
}

export default App;
