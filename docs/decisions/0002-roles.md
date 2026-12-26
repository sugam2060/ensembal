# Owner, admin, member; editor and viewer per workspace

**Context:** an account has several workspaces; a user given one must not reach another.

**Choice:** account role `owner` (exactly one, permanent), `admin` (every workspace) or `member` (only assigned workspaces, as `editor` or `viewer`). Roles are read from the database on each request.

**Why:** two levels answer every case we have. Reading from the database makes removal immediate.

**Rejected:** roles inside the JWT (stale for up to 15 minutes); a separate publisher role; custom permission sets.

**Cost:** no ownership transfer. An owner who loses access needs the operator.

**Organization settings** (name, website): owner and admin, the same people who manage members.
