// Server-side calls to the API. The token stays on the server.
import "server-only";

import { headers } from "next/headers";
import { notFound } from "next/navigation";
import type { z } from "zod";

import type { Result } from "@/types/api/result";

import { auth } from "./auth";

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export async function fetchApi(method: Method, path: string, body?: unknown): Promise<Response> {
  const { token } = await auth.api.getToken({ headers: await headers() });
  return fetch(`${process.env.API_URL ?? "http://localhost:8000"}${path}`, {
    method,
    headers: {
      authorization: `Bearer ${token}`,
      // For a file upload fetch sets the multipart header itself.
      ...(body === undefined || body instanceof FormData
        ? {}
        : { "content-type": "application/json" }),
    },
    body: body === undefined ? null : body instanceof FormData ? body : JSON.stringify(body),
    cache: "no-store",
  });
}

/** The response is checked against the schema, so a changed API fails loudly here. */
export async function callApi<T>(
  method: Method,
  path: string,
  schema: z.ZodType<T>,
  body?: unknown,
): Promise<Result<T>> {
  const response = await fetchApi(method, path, body);
  if (response.ok) {
    const json: unknown = response.status === 204 ? null : await response.json();
    return { ok: true, data: schema.parse(json) };
  }
  const failure: unknown = await response.json().catch(() => null);
  const detail =
    typeof failure === "object" && failure && "detail" in failure ? failure.detail : null;
  return {
    ok: false,
    status: response.status,
    error:
      typeof detail === "string"
        ? detail
        : response.status >= 500 // our fault, so do not send them to check what they typed
          ? "Something went wrong on our side. Try again."
          : "That did not work. Check the fields.",
  };
}

/** For page data: a missing or forbidden thing shows the not-found page. */
export async function read<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  const result = await callApi("GET", path, schema);
  if (result.ok) return result.data;
  if ([403, 404, 422].includes(result.status)) notFound();
  throw new Error(`API ${result.status}`);
}
