# Production deployment

The production Compose overlay targets one Linux server with Docker Compose, a DNS name pointing to the host, and inbound TCP ports 80 and 443. Caddy obtains and renews HTTPS certificates. Keep ports 8000 and 5432 on the internal Docker network. The overlay also keeps the local port 8080 bound to loopback. [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https)

## Install or upgrade

1. Copy `.env.example` to `.env`. Set `APP_DOMAIN` to a hostname without a URL scheme. Use separate, randomly generated values for `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`, `BOOTSTRAP_ADMIN_PASSWORD`, and `JWT_SECRET`. Use a fresh production database with `EMBEDDING_MODE=semantic` and an empty `DEMO_PASSWORD`. If configured, the model API and Google callback must use HTTPS. Keep `.env` accessible only to deployment operators.
2. Build the API, start PostgreSQL, and apply database migrations as the database owner. On an upgrade, take a backup and pause API traffic before migrating.

   ```sh
   docker compose -f compose.yaml -f compose.production.yaml build api
   docker compose -f compose.yaml -f compose.production.yaml up -d --wait db
   docker compose -f compose.yaml -f compose.production.yaml run --rm migrate
   ```

3. Grant permissions to the runtime role. Enter the `APP_DB_PASSWORD` value when prompted by `psql`.

   ```sh
   docker compose exec -T db psql -v ON_ERROR_STOP=1 -U knowledge -d knowledge < deploy/runtime-role.sql
   docker compose exec db psql -U knowledge -d knowledge -c '\password grove_runtime'
   ```

4. Start the stack and check readiness over HTTPS. Sign in, change the initial admin password, and remove `BOOTSTRAP_ADMIN_PASSWORD` from `.env` after initialization. Recreate the API container to remove the bootstrap secret from its environment.

   ```sh
   docker compose -f compose.yaml -f compose.production.yaml run --rm --no-deps api python -m app.maintenance warm-model
   docker compose -f compose.yaml -f compose.production.yaml up -d --build
   curl --fail https://YOUR_HOSTNAME/api/health
   ```

The runtime role can insert and read audit events. Database operators control migrations, schema changes, and audit retention. Keep the edge network dedicated to Caddy and nginx. If the configured subnet overlaps with an existing network, update both the Compose edge subnet and the trusted proxy range in `frontend/nginx.conf` together.

## Deploy automatically from GitHub

Once the first deployment is running, GitHub Actions can update it after every successful push to `develop`. The workflow shows a deployment link and writes an **Open Grove** link to its summary after the public site and API respond.

1. Clone the repository as `~/enterprise-rag` under a dedicated deployment user on the Linux host. Keep the production `.env` in that checkout and complete the initial setup above there. The user needs Docker Compose access, `flock`, and permission to fetch the GitHub repository. For a private repository, grant the server a separate read-only GitHub deploy key.
2. In GitHub **Settings → Environments**, create `production` and restrict deployments to `develop` if your plan supports environment branch restrictions. Add the environment secrets below. [GitHub environment settings](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)

   | Secret | Value |
   | --- | --- |
   | `DEPLOY_HOST` | SSH hostname or IPv4 address for the deployment server |
   | `DEPLOY_SSH_KEY` | Dedicated SSH private key for the deployment user on that server |
   | `DEPLOY_KNOWN_HOSTS` | The server’s SSH host-key entry, checked against its fingerprint through the provider console or another trusted channel |

3. In **Settings → Secrets and variables → Actions → Variables**, create the **repository variable** `DEPLOY_URL` with the public HTTPS origin, such as `https://grove.example.com`. Its hostname must match `APP_DOMAIN`. Set the optional repository variable `DEPLOY_USER` if the SSH user is called something other than `deploy`. The next push to `develop` triggers the deploy job after verification.

The deploy step requires a clean server checkout and rejects a commit superseded by a newer push. Before pausing the API for migration, it builds the images and checks that PostgreSQL can read the catalog of the newly created backup. Backups are stored under `~/grove-backups` and should be moved to encrypted off-host storage according to your retention policy. Deployment uses a short maintenance window on the single server. If a migration or restart fails, use the run log and backup to recover before resuming traffic.

## Operate and recover

- Monitor `/api/live` for process liveness and `/api/health` for database readiness. Use the `X-Request-ID` response header to correlate 5xx responses with API logs. Logs omit request bodies, search questions, and OAuth callback query strings.
- Schedule `docker compose exec -T api python -m app.maintenance prune --history-days 30` daily, adjusting retention to your organization’s requirements. It removes expired sessions, expired OAuth states, and old chat turns. Audit records remain under the database operator’s retention policy.
- Recover an active account from the trusted server console with `docker compose exec api python -m app.maintenance reset-password --email ADMIN_EMAIL`. Enter the new password at the hidden prompts. This revokes the account’s existing sessions.
- Back up the database to encrypted storage and keep a copy outside the deployment host. For example, from a Linux shell run `docker compose exec -T db pg_dump -U knowledge -d knowledge -Fc > grove.dump`. Practice restoring to an isolated database. Reapply `runtime-role.sql` after restoring, and test sign-in, permission checks, and retrieval before returning the instance to service.
- Treat a deployment rollback after a schema change as a coordinated application and database restore. The API checks that its migration files match the database at startup.
- Rotating `JWT_SECRET` ends browser and bearer sessions immediately. Google Drive refresh tokens are encrypted with a key derived from that secret, so users must reconnect Drive after a rotation.
- Document replacement and removal purge stored chat turns that referenced their old passages. Any copies in backups or vendor systems expire under those systems’ retention policies. For sensitive text, use an approved model endpoint or use local extractive answers. The **Save to history** control affects storage in Grove.

Before enterprise rollout, validate the live Google OAuth and model configuration, exercise backup recovery, and load-test with representative documents. This deployment uses single-instance services, password authentication, and exact vector retrieval. Plan SSO/MFA, recovery access, and high availability according to organization requirements.
