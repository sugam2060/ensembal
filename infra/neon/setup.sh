#!/usr/bin/env bash
# Sets up the Neon database from the owner URL in infra/neon/.env: the three logins, the
# tables and Better Auth's tables. Safe to run again, and needed again after a new migration.
# Needs Docker running and uv. Passwords are generated into that file and never printed.
#
#   bash infra/neon/setup.sh
set -euo pipefail
# Git Bash on Windows would rewrite the paths given to Docker.
export MSYS_NO_PATHCONV=1

here="$(cd "$(dirname "$0")" && pwd)"
env_file="${1:-$here/.env}"
[[ $env_file = /* || $env_file = ?:* ]] || env_file="$PWD/$env_file"
cd "$here/../.."
infra="$PWD/infra"
if command -v cygpath >/dev/null; then infra="$(cygpath -w "$infra")"; fi

declare -A values=()
bare=""
# It holds the owner password: owner-only before anything is written. (Windows ignores this
# and applies the folder's permissions.)
(umask 077 && touch "$env_file")
chmod 600 "$env_file"
if [[ -f $env_file ]]; then
    # A last line without a line break would have the next one added to its end.
    if [[ -s $env_file && -n $(tail -c1 "$env_file") ]]; then echo >>"$env_file"; fi
    while IFS= read -r line; do
        line="${line%$'\r'}"
        if [[ $line =~ ^[[:space:]]*([A-Z_]+)[[:space:]]*=(.*)$ ]]; then
            values[${BASH_REMATCH[1]}]="${BASH_REMATCH[2]}"
        elif [[ $line =~ ^[[:space:]]*postgres(ql)?:// ]]; then
            bare="$line"
        fi
    done <"$env_file"
fi

save() {
    values[$1]="$2"
    printf '%s=%s\n' "$1" "$2" >>"$env_file"
}

if [[ -z ${values[NEON_OWNER_URL]:-} ]]; then
    # A connection string pasted on its own counts; otherwise ask for one.
    pasted="$bare"
    [[ -n $pasted ]] || read -rp "Paste the Neon connection string, as Neon shows it: " pasted
    pasted="${pasted//[[:space:]\"\']/}"
    if [[ ! $pasted =~ ^postgres(ql)?://[^@]+@.+$ ]]; then
        echo "That is not a connection string. It starts with postgresql://" >&2
        exit 1
    fi
    save NEON_OWNER_URL "${pasted/#postgres:/postgresql:}"
fi

# Saved before they are used, so a failure later cannot lose a password already set.
for name in APP_DB_PASSWORD DASHBOARD_DB_PASSWORD WORKER_DB_PASSWORD BETTER_AUTH_SECRET; do
    # Letters and digits need no escaping in a URL; the suffix satisfies password rules.
    [[ -n ${values[$name]:-} ]] || save "$name" "$(openssl rand -base64 32 | tr -d '+/=\r\n')aA1_"
    export "$name=${values[$name]}"
done

# The direct host: the job queue needs LISTEN, which Neon's pooler does not carry.
owner="${values[NEON_OWNER_URL]//[[:space:]\"\']/}"
owner="${owner/-pooler./.}"
base="${owner%%\?*}"
ssl=require
if [[ $owner =~ sslmode=([a-z-]+) ]]; then ssl="${BASH_REMATCH[1]}"; fi
psql_url="$base?sslmode=$ssl"
login_url() { sed -E "s#//[^@]+@#//$1:$2@#" <<<"$base"; }
async_url() { echo "postgresql+asyncpg:${1#postgresql:}?ssl=$ssl"; }

run_psql() {
    docker run --rm -v "$infra:/infra" -e APP_DB_PASSWORD -e DASHBOARD_DB_PASSWORD \
        -e WORKER_DB_PASSWORD pgvector/pgvector:pg17 psql "$psql_url" -v ON_ERROR_STOP=1 "$@"
}

echo "1/4 logins"
count_logins="select count(*) from pg_roles where rolname in ('app','dashboard','worker')"
exists="$(run_psql -tAc "$count_logins" | tr -d '[:space:]')"
if [[ $exists == 0 ]]; then
    run_psql -q -f /infra/neon/bootstrap.sql
elif [[ $exists != 3 ]]; then
    echo "Only some of the three logins exist. Remove them, or add the others by hand." >&2
    exit 1
fi

echo "2/4 tables"
(cd apps/api && MIGRATION_DATABASE_URL="$(async_url "$base")" uv run alembic upgrade head)

echo "3/4 login tables"
docker compose -f compose.yaml build dashboard
dashboard_url="$(login_url dashboard "$DASHBOARD_DB_PASSWORD")?sslmode=$ssl"
DATABASE_URL="$dashboard_url" docker run --rm -e DATABASE_URL -e BETTER_AUTH_SECRET \
    support-platform-dashboard \
    node node_modules/auth/dist/index.mjs migrate --config src/lib/auth.ts --yes

echo "4/4 row-level security: no login may show t"
run_psql -c "select rolname, rolbypassrls from pg_roles where rolname in ('app','dashboard','worker') order by 1"

# What to paste into Render.
render() { [[ -n ${values[$1]:-} ]] || save "$1" "$2"; }
render RENDER_API_DATABASE_URL "$(async_url "$(login_url app "$APP_DB_PASSWORD")")"
render RENDER_API_WORKER_DATABASE_URL "$(async_url "$(login_url worker "$WORKER_DB_PASSWORD")")"
render RENDER_DASHBOARD_DATABASE_URL "$dashboard_url"
echo "Done. The values for Render are in $env_file"
