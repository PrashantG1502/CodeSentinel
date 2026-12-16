import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell.tsx';
import { DashboardPage } from './pages/DashboardPage.tsx';
import { NewRunPage } from './pages/NewRunPage.tsx';
import { RepositoriesPage } from './pages/RepositoriesPage.tsx';
import { RunDetailPage } from './pages/RunDetailPage.tsx';
import { SettingsPage } from './pages/SettingsPage.tsx';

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
  return 'Dashboard';
}

export function App() {
  const location = useLocation();
  const pageTitle = resolvePageTitle(location.pathname);

  return (
    <AppShell pageTitle={pageTitle}>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/run/new" element={<NewRunPage />} />
        <Route path="/run/:runId" element={<RunDetailPage />} />
        <Route path="/repositories" element={<RepositoriesPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}
