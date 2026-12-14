import { EmptyState } from '../components/states/EmptyState.tsx';
import { UnverifiedState } from '../components/states/UnverifiedState.tsx';

export function DashboardPage() {
  return (
    <section aria-labelledby="dashboard-section-heading" className="cs-stack">
      <h2 id="dashboard-section-heading" className="cs-sr-only">
        Dashboard overview
      </h2>

      <UnverifiedState
        title="Backend verification API pending confirmation"
        description="Dashboard workflow (repository/fixture selection, new verification launch, and live run history) will connect once Member 1 confirms the FastAPI contract."
      />

      <EmptyState
        title="No verification runs loaded"
        description="CodeSentinel separates job execution status from test outcomes and never fabricates successful verification results."
      />
    </section>
  );
}
