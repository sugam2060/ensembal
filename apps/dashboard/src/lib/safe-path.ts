/** Only paths on this site. Anything else would make our links an open redirect. */
export function safePath(value: unknown): string {
  return typeof value === "string" && /^\/(?![/\\])[\w\-./]*$/.test(value) ? value : "/";
}
