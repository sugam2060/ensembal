/** The address inside a confirmation token. Not verified: never trust it on its own. */
export function emailInToken(token: unknown): string | null {
  try {
    const payload = String(token).split(".")[1] ?? "";
    const json = atob(payload.replace(/-/g, "+").replace(/_/g, "/"));
    const { email } = JSON.parse(json) as { email?: unknown };
    return typeof email === "string" ? email : null;
  } catch {
    return null;
  }
}
