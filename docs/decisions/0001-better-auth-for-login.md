# Better Auth for login, FastAPI for permissions

**Context:** users register with email and password or Google, verify their email, and reset passwords.

**Choice:** Better Auth in the Next.js dashboard handles identity and issues a 15 minute JWT. FastAPI verifies it against the JWKS and owns accounts, roles and invitations.

**Why:** password storage, verification, OAuth and reset are easy to get subtly wrong. Permissions live next to the data and RLS.

**Rejected:** writing authentication in FastAPI (more security code to own; FastAPI Users is in maintenance mode).

**Cost:** email verification uses Better Auth's signed token, not a hashed row in our database. The API needs the dashboard's JWKS reachable.
