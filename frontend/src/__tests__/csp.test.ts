import { describe, expect, it } from "vitest";
import { buildProductionCsp } from "../utils/csp";

describe("Production Content-Security-Policy", () => {
  it("builds a restrictive CSP without unsafe-eval or wildcards", () => {
    const csp = buildProductionCsp("https://api.codesentinel.example/v1");
    expect(csp).toContain("default-src 'self'");
    expect(csp).toContain("script-src 'self'");
    expect(csp).toContain("connect-src 'self' https://api.codesentinel.example");
    expect(csp).toContain("object-src 'none'");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).not.toContain("*");
  });

  it("keeps connect-src restricted to 'self' when using same-origin proxy", () => {
    const csp = buildProductionCsp("/api");
    expect(csp).toContain("connect-src 'self'");
  });
});
