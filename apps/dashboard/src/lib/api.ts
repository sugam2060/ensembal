// The only way to the API. It runs on the server, so the token never reaches the browser.
import "server-only";

import { headers } from "next/headers";
import { notFound } from "next/navigation";

import { auth } from "./auth";

export type AccountRole = "owner" | "admin" | "member";
export type WorkspaceRole = "editor" | "viewer";
export type Account = { id: string; name: string; role: AccountRole };
export type Workspace = { id: string; name: string; can_edit: boolean };
export type Member = { user_id: string; email: string; name: string; role: AccountRole };
export type WorkspaceMember = Member & { workspace_role: WorkspaceRole };
export type Invitation = { id: string; email: string; account_role: string; expires_at: string };

export type Result<T> = { ok: true; data: T } | { ok: false; status: number; error: string };

export async function callApi<T>(method: string, path: string, body?: unknown): Promise<Result<T>> {
  const { token } = await auth.api.getToken({ headers: await headers() });
  const response = await fetch(`${process.env.API_URL ?? "http://localhost:8000"}${path}`, {
    method,
    headers: {
      authorization: `Bearer ${token}`,
      ...(body === undefined ? {} : { "content-type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (response.ok) {
    return { ok: true, data: (response.status === 204 ? null : await response.json()) as T };
  }
  const detail: unknown = await response.json().then(
    (json: { detail?: unknown }) => json.detail,
    () => undefined,
  );
  const error = typeof detail === "string" ? detail : "that did not work; check the fields";
  return { ok: false, status: response.status, error };
}

/** For page data: a missing or forbidden thing shows the not-found page. */
export async function read<T>(path: string): Promise<T> {
  const result = await callApi<T>("GET", path);
  if (result.ok) return result.data;
  if (result.status === 403 || result.status === 404 || result.status === 422) notFound();
  throw new Error(`API ${result.status}`);
}

/** Build an API path with every variable part escaped. */
export function apiPath(strings: TemplateStringsArray, ...parts: string[]): string {
  // "." and ".." survive escaping, and fetch would treat them as path steps.
  if (parts.some((part) => part === "." || part === "..")) throw new Error("bad id");
  return strings.reduce((path, text, i) => path + encodeURIComponent(parts[i - 1]) + text);
}
