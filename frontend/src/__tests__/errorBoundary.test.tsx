import type { ReactNode } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "../components/common/ErrorBoundary";

function BoomPage(): ReactNode {
  throw new Error("Simulated route crash");
}

function SafePage() {
  return <div>Recovered safe page</div>;
}

function TestHarness() {
  const location = useLocation();
  return (
    <div>
      <nav>
        <Link to="/safe">Go to safe page</Link>
      </nav>
      <ErrorBoundary resetKey={location.pathname}>
        <Routes>
          <Route path="/boom" element={<BoomPage />} />
          <Route path="/safe" element={<SafePage />} />
        </Routes>
      </ErrorBoundary>
    </div>
  );
}

describe("ErrorBoundary route-change reset", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("resets error state when navigating to a different route", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/boom"]}>
        <TestHarness />
      </MemoryRouter>
    );

    expect(screen.getByText(/Unexpected application error/i)).toBeInTheDocument();
    expect(screen.getByText("Simulated route crash")).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Go to safe page" }));
    expect(await screen.findByText("Recovered safe page")).toBeInTheDocument();
    expect(screen.queryByText(/Unexpected application error/i)).not.toBeInTheDocument();
  });
});
