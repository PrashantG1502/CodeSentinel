import type { ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth/AuthContext.tsx';
import { ErrorBoundary } from './components/common/ErrorBoundary.tsx';
import { ToastProvider } from './components/common/ToastProvider.tsx';
import { AppShell } from './components/layout/AppShell.tsx';
import { DisconnectedState } from './components/states/DisconnectedState.tsx';
import { LoadingState } from './components/states/LoadingState.tsx';
import { DemoProvider, useDemo } from './demo/DemoContext.tsx';
import { useTheme } from './hooks/useTheme.ts';
import { DashboardPage } from './pages/DashboardPage.tsx';
import { ImpactViewPage } from './pages/ImpactViewPage.tsx';
import { NewRunPage } from './pages/NewRunPage.tsx';
import { PatchReviewPage } from './pages/PatchReviewPage.tsx';
import { RepositoriesPage } from './pages/RepositoriesPage.tsx';
import { RunDetailPage } from './pages/RunDetailPage.tsx';
import { SecurityPage } from './pages/SecurityPage.tsx';
import { SettingsPage } from './pages/SettingsPage.tsx';
import { SignInNoticePage } from './pages/SignInNoticePage.tsx';
import type { ThemePreference } from './hooks/useTheme.ts';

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
  if (pathname.startsWith('/patch-review')) {
    return 'Patch Review';
  }
  if (pathname.startsWith('/impact')) {
    return 'Impact View';
  }
  if (pathname.startsWith('/security')) {
    return 'Security';
  }
  if (pathname.startsWith('/settings')) {
    return 'Settings';
  }
  return 'Dashboard';
}

function resolveSafeRedirect(raw: unknown): string {
  if (typeof raw === 'string' && raw.startsWith('/') && !raw.startsWith('//') && !raw.startsWith('/signin')) {
    return raw;
  }
  return '/';
}

function ProtectedRoute({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const demo = useDemo();
  const location = useLocation();

  if (demo.isDemoMode) {
    return <>{children}</>;
  }
  if (auth.loading) {
    return (
      <LoadingState
        title="Checking workspace session"
        description="Verifying authentication status with the CodeSentinel backend."
      />
    );
  }
  if (auth.authError && !auth.providersStatus) {
    return (
      <DisconnectedState
        title="Backend API unavailable"
        description="Unable to reach the CodeSentinel backend to verify your session."
        onRetry={() => void auth.refreshAuth()}
      />
    );
  }
  if (!auth.sessionAuthenticated) {
    const target = `${location.pathname}${location.search}`;
    return <Navigate to="/signin" replace state={{ from: target }} />;
  }
  return <>{children}</>;
}

function SignInEntryRoute({
  themePreference,
  resolvedTheme,
  onCycleTheme,
}: {
  themePreference: ThemePreference;
  resolvedTheme: 'light' | 'dark';
  onCycleTheme: () => void;
}) {
  const auth = useAuth();
  const location = useLocation();
  const state = location.state as { from?: unknown } | null;

  if (!auth.loading && auth.sessionAuthenticated) {
    return <Navigate to={resolveSafeRedirect(state?.from)} replace />;
  }
  return (
    <SignInNoticePage
      themePreference={themePreference}
      resolvedTheme={resolvedTheme}
      onCycleTheme={onCycleTheme}
    />
  );
}

function AppRoutesShell() {
  const location = useLocation();
  const pageTitle = resolvePageTitle(location.pathname);
  const { preference, resolved, setPreference, cycleTheme } = useTheme();

  if (location.pathname.replace(/\/+$/, '') === '/signin') {
    return (
      <ErrorBoundary resetKey={location.pathname}>
        <SignInEntryRoute
          themePreference={preference}
          resolvedTheme={resolved}
          onCycleTheme={cycleTheme}
        />
      </ErrorBoundary>
    );
  }

  return (
    <AppShell
      pageTitle={pageTitle}
      themePreference={preference}
      resolvedTheme={resolved}
      onCycleTheme={cycleTheme}
    >
      <ErrorBoundary resetKey={location.pathname}>
        <Routes>
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/run/new"
            element={
              <ProtectedRoute>
                <NewRunPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/run/:runId"
            element={
              <ProtectedRoute>
                <RunDetailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/repositories"
            element={
              <ProtectedRoute>
                <RepositoriesPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/patch-review"
            element={
              <ProtectedRoute>
                <PatchReviewPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/patch-review/:runId"
            element={
              <ProtectedRoute>
                <PatchReviewPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/impact"
            element={
              <ProtectedRoute>
                <ImpactViewPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/impact/:runId"
            element={
              <ProtectedRoute>
                <ImpactViewPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/security"
            element={
              <ProtectedRoute>
                <SecurityPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/security/:runId"
            element={
              <ProtectedRoute>
                <SecurityPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/settings"
            element={
              <ProtectedRoute>
                <SettingsPage
                  themePreference={preference}
                  resolvedTheme={resolved}
                  onChangeTheme={setPreference}
                />
              </ProtectedRoute>
            }
          />
          <Route
            path="/settings/theme"
            element={
              <ProtectedRoute>
                <SettingsPage
                  themePreference={preference}
                  resolvedTheme={resolved}
                  onChangeTheme={setPreference}
                />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<Navigate to="/signin" replace />} />
        </Routes>
      </ErrorBoundary>
    </AppShell>
  );
}

export function AppRoutes() {
  return (
    <AuthProvider>
      <DemoProvider>
        <ToastProvider>
          <AppRoutesShell />
        </ToastProvider>
      </DemoProvider>
    </AuthProvider>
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
