import { EmptyState } from '../components/states/EmptyState.tsx';

export function SettingsPage() {
  return (
    <section aria-labelledby="settings-section-heading" className="cs-stack">
      <h2 id="settings-section-heading" className="cs-sr-only">
        Frontend settings
      </h2>

      <EmptyState
        title="Settings placeholder"
        description="Runner status preferences, polling interval controls, and explicit Demo Mode configuration will be added here after core verification screens are complete."
      />
    </section>
  );
}
