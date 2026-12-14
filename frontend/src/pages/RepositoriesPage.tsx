import { EmptyState } from '../components/states/EmptyState.tsx';

export function RepositoriesPage() {
  return (
    <section aria-labelledby="repositories-section-heading" className="cs-stack">
      <h2 id="repositories-section-heading" className="cs-sr-only">
        Repositories and fixtures
      </h2>

      <EmptyState
        title="Repositories workspace placeholder"
        description="Supported repositories and verification fixtures will appear here after the Dashboard and Verification Details workflows are connected to Member 1's backend."
      />
    </section>
  );
}
