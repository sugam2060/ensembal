#!/bin/sh
# Container start: make sure there is a login secret, create Better Auth's tables, serve.
set -eu

if [ -z "${BETTER_AUTH_SECRET:-}" ]; then
  file=/secrets/better-auth
  if [ ! -s "$file" ]; then
    (umask 077 && node -e "process.stdout.write(require('crypto').randomBytes(32).toString('base64url'))" >"$file")
  fi
  BETTER_AUTH_SECRET="$(cat "$file")"
  export BETTER_AUTH_SECRET
fi

node node_modules/auth/dist/index.mjs migrate --config src/lib/auth.ts --yes
exec node_modules/.bin/next start
