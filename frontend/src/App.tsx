import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { ErrorBoundary } from './components/common/ErrorBoundary.tsx';
import { AppShell } from './components/layout/AppShell.tsx';
import { useTheme } from './hooks/useTheme.ts';
import { DashboardPage } from './pages/DashboardPage.tsx';
import { NewRunPage } from './pages/NewRunPage.tsx';
import { RepositoriesPage } from './pages/RepositoriesPage.tsx';
import { RunDetailPage } from './pages/RunDetailPage.tsx';
import { SettingsPage } from './pages/SettingsPage.tsx';
import { SignInNoticePage } from './pages/SignInNoticePage.tsx';

function resolvePageTitle(pathname: string): string {
  if (pathname === '/run/new') {
    return 'New Verification Run';
  }
  if (pathname.startsWith('/run/')) {
    return 'Verification Run';
  }
  if (pathname.startsWith('/repositories')) {
    return 'Repositories';
  }
  if (pathname.startsWith('/settings')) {
    return 'Settings';
  }
  if (pathname.startsWith('/signin')) {
    return 'Account';
  }
  return 'Dashboard';
}

export function AppRoutes() {
  const location = useLocation();
  const pageTitle = resolvePageTitle(location.pathname);
  const { preference, resolved, setPreference, cycleTheme } = useTheme();

  return (
    <AppShell
      pageTitle={pageTitle}
      themePreference={preference}
      resolvedTheme={resolved}
      onCycleTheme={cycleTheme}
    >
      <ErrorBoundary resetKey={location.pathname}>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/run/new" element={<NewRunPage />} />
          <Route path="/run/:runId" element={<RunDetailPage />} />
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
      </ErrorBoundary>
    </AppShell>
  );
}

export function App() {
  return (
    <ErrorBoundary>
      <AppRoutes />
    </ErrorBoundary>
  );
}

export default App;
