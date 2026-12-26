# Dashboard data flow and UI libraries

**Context.** The dashboard needs forms, lists that refresh after a change, and a consistent
look, while the login token stays out of browser code.

**Choice.** Tailwind and shadcn/ui; react-hook-form with Zod; TanStack Query. Server pages
check the session and load data, then hand it to the query cache. The browser refetches through
`app/api/v1`, a GET-only proxy that adds the JWT on the server. Changes go through server
actions.

**Why.** One Zod schema types the form, checks the server action's input and checks the API
response. Keeping writes in server actions keeps Next's CSRF protection; the proxy cannot
change anything.

**Rejected.** Calling FastAPI from the browser (the token would be readable by any script, and
needs CORS). Server components only, with no query library (simpler, but no per-row pending
state or targeted refresh; the user asked for TanStack Query). Writes through the proxy (would
need our own CSRF protection).

**Cost.** Two read paths (server `read()` and browser `getJson`) that must use the same query
key and schema.
