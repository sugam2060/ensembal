// Lets the browser read API data with its session cookie; the JWT is added here.
// GET only: changes go through server actions, which Next.js protects against CSRF.
import { fetchApi } from "@/lib/api";
import { getSession } from "@/lib/session";

export async function GET(request: Request, { params }: RouteContext<"/api/v1/[...path]">) {
  const { path } = await params;
  if (!path.every((segment) => /^[\w-]+$/.test(segment))) {
    return Response.json({ detail: "not found" }, { status: 404 });
  }
  if (!(await getSession())) return Response.json({ detail: "not signed in" }, { status: 401 });

  const { search } = new URL(request.url);
  const upstream = await fetchApi("GET", `/v1/${path.join("/")}${search}`);
  return new Response(upstream.body, {
    status: upstream.status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });
}
