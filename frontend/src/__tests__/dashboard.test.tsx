import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

describe("Dashboard & Hybrid Theme (/ and /settings)", () => {
  it("renders empty state when no recent runs are tracked and toggles theme", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ status: "ok", database: "ok" }), {
        status: 200,
      });
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText(/No recent verification runs/i)).toBeInTheDocument();
    expect(screen.getByText("api: ready")).toBeInTheDocument();

    const themeBtn = screen.getByRole("button", { name: /Theme:/i });
    await user.click(themeBtn);
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");

    await user.click(themeBtn);
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });
});
