/** Build an API path with every variable part escaped. */
export function apiPath(strings: TemplateStringsArray, ...parts: string[]): string {
  // "." and ".." survive escaping, and fetch would treat them as path steps.
  if (parts.some((part) => part === "." || part === "..")) throw new Error("bad id");
  return strings.reduce(
    (path, text, i) => path + encodeURIComponent(parts[i - 1] ?? "") + text,
  );
}
