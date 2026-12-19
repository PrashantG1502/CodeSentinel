import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider, useToast } from "./ToastProvider.tsx";

function ToastHarness() {
  const { notify, clearAll } = useToast();
  return (
    <div>
      <button
        type="button"
        onClick={() => notify({ tone: "success", title: "Saved", message: "Changes stored." })}
      >
        Trigger success
      </button>
      <button
        type="button"
        onClick={() => notify({ tone: "error", title: "Failed", message: "Backend unreachable." })}
      >
        Trigger error
      </button>
      <button type="button" onClick={clearAll}>
        Clear all
      </button>
    </div>
  );
}

describe("ToastProvider", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders polite status toasts, deduplicates identical messages, and dismisses manually", () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );

    const trigger = screen.getByRole("button", { name: "Trigger success" });
    fireEvent.click(trigger);
    fireEvent.click(trigger);

    const statuses = screen.getAllByRole("status");
    expect(statuses).toHaveLength(1);
    expect(statuses[0]).toHaveAttribute("aria-live", "polite");
    expect(statuses[0]).toHaveTextContent("Saved");
    expect(statuses[0]).toHaveTextContent("Changes stored.");

    fireEvent.click(screen.getByRole("button", { name: "Dismiss notification" }));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("renders error toasts with assertive alert role", () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Trigger error" }));

    const alert = screen.getByRole("alert");
    expect(alert).toHaveAttribute("aria-live", "assertive");
    expect(alert).toHaveTextContent("Backend unreachable.");
  });

  it("auto-dismisses after duration and pauses while hovered", () => {
    vi.useFakeTimers();

    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Trigger success" }));
    const toast = screen.getByRole("status");

    fireEvent.mouseEnter(toast);
    act(() => {
      vi.advanceTimersByTime(6000);
    });
    expect(screen.getByRole("status")).toBeInTheDocument();

    fireEvent.mouseLeave(toast);
    act(() => {
      vi.advanceTimersByTime(4500);
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
