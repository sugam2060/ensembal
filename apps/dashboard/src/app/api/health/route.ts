/** For the host and the keep-awake clock: answers without the database or the login. */
export function GET(): Response {
  return Response.json({ status: "ok" });
}
