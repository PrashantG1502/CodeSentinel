export function buildProductionCsp(apiBaseUrl?: string): string {
  const connectSources = ["'self'"];
  const trimmed = apiBaseUrl?.trim();
  const originMatch = trimmed?.match(/^(https?:\/\/[^/?#]+)/i);
  if (originMatch?.[1]) {
    connectSources.push(originMatch[1]);
  }
  return [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    `connect-src ${connectSources.join(" ")}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self' https://github.com https://accounts.google.com",
  ].join("; ");
}
