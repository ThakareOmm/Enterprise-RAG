#!/usr/bin/env bash
set -euo pipefail

revision=${1:?Pass the tested Git commit}
if [[ ! $revision =~ ^[a-f0-9]{40}$ ]]; then
    echo 'Expected a full Git commit SHA.' >&2
    exit 1
fi

cd "$HOME/enterprise-rag"
exec 9> "$(git rev-parse --git-path grove-deploy.lock)"
flock -n 9 || { echo 'Another deployment is active.' >&2; exit 1; }
if [[ ! -f .env || -n $(git status --porcelain) ]]; then
    echo 'The deployment checkout needs an ignored .env and a clean worktree.' >&2
    exit 1
fi

GIT_TERMINAL_PROMPT=0 git fetch --no-tags origin refs/heads/develop
if [[ $(git rev-parse FETCH_HEAD) != "$revision" ]]; then
    echo 'The tested commit is no longer the tip of develop. Wait for the latest build.' >&2
    exit 1
fi
git switch --detach "$revision"

compose=(docker compose -f compose.yaml -f compose.production.yaml)
"${compose[@]}" config --quiet
"${compose[@]}" build api web
"${compose[@]}" up -d --wait db

umask 077
backup_dir="$HOME/grove-backups"
mkdir -p "$backup_dir"
backup=$(mktemp "$backup_dir/$(date -u +%Y%m%dT%H%M%SZ)-${revision:0:12}.XXXXXXXX.dump")
if ! "${compose[@]}" exec -T db pg_dump -U knowledge -d knowledge -Fc > "$backup" ||
   ! "${compose[@]}" exec -T db pg_restore --list < "$backup" > /dev/null; then
    rm -f -- "$backup"
    echo 'The database backup failed verification. The migration did not start.' >&2
    exit 1
fi
printf 'Verified pre-migration backup: %s\n' "$backup"

"${compose[@]}" stop api
"${compose[@]}" run --rm -T migrate < /dev/null
"${compose[@]}" exec -T db psql -v ON_ERROR_STOP=1 -U knowledge -d knowledge < deploy/runtime-role.sql
"${compose[@]}" up -d --wait --no-deps --force-recreate api
"${compose[@]}" up -d --wait --no-deps --force-recreate web
"${compose[@]}" up -d --wait --no-deps --force-recreate edge
