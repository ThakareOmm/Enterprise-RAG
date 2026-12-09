#!/usr/bin/env bash
set -euo pipefail

: "${DEPLOY_HOST:?Set DEPLOY_HOST in the production environment}"
: "${DEPLOY_SSH_KEY:?Set DEPLOY_SSH_KEY in the production environment}"
: "${DEPLOY_KNOWN_HOSTS:?Set DEPLOY_KNOWN_HOSTS in the production environment}"
: "${DEPLOY_USER:?Set the deployment SSH user}"
: "${DEPLOY_URL:?Set the public HTTPS URL}"

if [[ ! $DEPLOY_HOST =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ||
      ! $DEPLOY_USER =~ ^[a-z_][a-z0-9_-]*$ ||
      ! $GITHUB_SHA =~ ^[a-f0-9]{40}$ ||
      ! $DEPLOY_URL =~ ^https://[A-Za-z0-9][A-Za-z0-9.-]*/?$ ]]; then
    echo 'Invalid SSH host, SSH user, commit, or public HTTPS URL.' >&2
    exit 1
fi

umask 077
ssh_dir=$(mktemp -d)
trap 'rm -f -- "$ssh_dir/key" "$ssh_dir/known_hosts"; rmdir -- "$ssh_dir"' EXIT
printf '%s\n' "$DEPLOY_SSH_KEY" > "$ssh_dir/key"
printf '%s\n' "$DEPLOY_KNOWN_HOSTS" > "$ssh_dir/known_hosts"
unset DEPLOY_SSH_KEY DEPLOY_KNOWN_HOSTS

ssh -F /dev/null -T -i "$ssh_dir/key" -o BatchMode=yes -o IdentitiesOnly=yes \
    -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile="$ssh_dir/known_hosts" \
    -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
    "$DEPLOY_USER@$DEPLOY_HOST" bash -s -- "$GITHUB_SHA" < deploy/release.sh

site=${DEPLOY_URL%/}
curl --fail --silent --show-error --connect-timeout 5 --max-time 10 \
    --retry 8 --retry-delay 5 --retry-all-errors "$site/api/health" | jq -e '.status == "ready"' > /dev/null
status=$(curl --fail --silent --show-error --connect-timeout 5 --max-time 10 \
    --output /dev/null --write-out '%{http_code}' "$site/")
if [[ $status != 200 ]]; then
    echo 'The public URL did not serve the website.' >&2
    exit 1
fi
printf '### Website updated\n\n[Open Grove](%s)\n\nDeployed commit `%s`\n' "$site" "$GITHUB_SHA" >> "$GITHUB_STEP_SUMMARY"
