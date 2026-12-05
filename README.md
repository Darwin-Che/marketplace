# Marketplace

Monorepo framework for local development and a single-VM remote verification
environment. The initial stack contains a Next.js frontend, a small FastAPI
backend, PostgreSQL, a Caddy edge gateway, and a Dozzle operations dashboard.

## Compose layout

- `compose.yaml` contains configuration shared by every environment.
- `compose.local.yaml` publishes Caddy and PostgreSQL on the local loopback
  interface.
- `compose.remote.yaml` publishes only Caddy on ports 80/443 and adds remote
  restart and log-rotation policies. PostgreSQL stays private.
- Next.js is reachable through Caddy at `/`. The local override also publishes
  it on the loopback interface for direct development access.
- Dozzle is reachable only through Caddy. It has no directly published port.

## Run the stack locally

Create a local environment file:

```sh
cp local.env.example .env.local
```

Start the stack and wait for its health checks:

```sh
docker compose \
  --env-file .env.local \
  -f compose.yaml \
  -f compose.local.yaml \
  up -d --build --wait
```

Verify the edge gateway:

```sh
curl http://127.0.0.1:8080/healthz
```

It returns `ok`. Call the example Python backend through Caddy:

```sh
curl http://127.0.0.1:8080/api/hello
```

It returns `{"message": "Hello, world!"}`. FastAPI's interactive OpenAPI
documentation is available at `http://127.0.0.1:8080/api/docs`. The backend is
not published on a host port; it is reachable only through Caddy or from the
Docker networks.

Open `http://127.0.0.1:8080/` to view the Next.js frontend. The frontend is
also available directly at `http://127.0.0.1:3000/` during local
development. Server Components can call FastAPI at the Docker-internal
`BACKEND_INTERNAL_URL`; browser code should use `/api`.

The local Compose override runs `next dev` and bind-mounts `services/web/src`
and `services/web/public`. Saving application code triggers Next.js Fast
Refresh without rebuilding or restarting the container. Changes to dependency
files, Next.js configuration, or the Dockerfile still require rebuilding the
web image.

Open `http://127.0.0.1:8080/ops/` to view local container status and logs.
Local access is unauthenticated because Caddy binds only to the loopback
interface.

After editing a file in `deploy/caddy/` locally, reload Caddy with:

```sh
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml \
  exec caddy caddy reload --config /etc/caddy/Caddyfile
```

Useful commands:

```sh
# Show status
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml ps

# Follow database logs
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml logs -f postgres

# Rebuild the FastAPI backend after editing it
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml \
  up -d --build hello

# Follow the Next.js development logs
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml \
  logs -f web

# Rebuild after changing package files, Next.js configuration, or the Dockerfile
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml \
  up -d --build web

# Open psql inside the container
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml \
  exec postgres psql -U marketplace -d marketplace

# Stop without deleting database data
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml down
```

Running `down --volumes` also deletes the local database and cannot be undone.

Use `make local` to start or rebuild the local stack. Use `make delete` to stop
and remove its containers and networks, including orphaned service containers.
Named volumes and built images are preserved, so database data survives the
next `make local`.

## Remote reconciliation

The remote VM keeps a dedicated checkout at `/opt/marketplace/repository`.
Every two minutes, a systemd timer runs `scripts/reconcile-remote.sh`. The
script fetches `origin/deploy`, resets the dedicated checkout to that commit,
validates the merged Compose configuration, starts healthy containers, and
records the successfully deployed commit.

Expected VM paths:

```text
/opt/marketplace/repository       dedicated Git checkout
/etc/marketplace/remote.env       remote configuration and secrets
/etc/marketplace/dozzle-users.yml Dozzle users and password hashes
/var/lib/marketplace/deployed-sha     last successfully deployed commit
/var/lib/marketplace/deployed-env-sha hash of the deployed environment file
```

The `marketplace` Linux user must own the checkout, be able to read
`remote.env`, and have permission to use Docker. Docker group membership is
effectively root-level access and should be limited to this deployment user.

Before deploying Dozzle remotely, generate its authentication file on the VM.
The password is passed to the generator without being stored in shell history:

```sh
read -r -s -p "Dozzle admin password: " DOZZLE_ADMIN_PASSWORD
echo
sudo docker run --rm amir20/dozzle:v11.4.3 \
  generate admin \
  --password "${DOZZLE_ADMIN_PASSWORD}" \
  --name "Marketplace Admin" \
  | sudo tee /etc/marketplace/dozzle-users.yml >/dev/null
unset DOZZLE_ADMIN_PASSWORD
sudo chown marketplace:marketplace /etc/marketplace/dozzle-users.yml
sudo chmod 0600 /etc/marketplace/dozzle-users.yml
```

The remote Compose configuration refuses to start if this file is absent.

Install the systemd units after the checkout and environment file exist:

```sh
sudo install -m 0644 deploy/systemd/marketplace-reconcile.service \
  /etc/systemd/system/marketplace-reconcile.service
sudo install -m 0644 deploy/systemd/marketplace-reconcile.timer \
  /etc/systemd/system/marketplace-reconcile.timer
sudo systemctl daemon-reload
sudo systemctl enable --now marketplace-reconcile.timer
```

Inspect deployment activity with:

```sh
systemctl status marketplace-reconcile.timer
journalctl -u marketplace-reconcile.service -n 100 --no-pager
```

Editing `/etc/marketplace/remote.env` causes the next timer run to reconcile
the stack even when the Git commit has not changed. The timer also runs Compose
against unchanged revisions, restoring containers that were stopped or
removed through the operations dashboard. Disable the timer first when a
container must remain stopped for maintenance.

## Remote gateway and TLS

The remote gateway uses a publicly trusted, short-lived Let's Encrypt
certificate for the VM's static external IP. Put the actual address in
`/etc/marketplace/remote.env`:

```dotenv
CADDY_PUBLIC_ADDRESS=VM_STATIC_EXTERNAL_IP
```

The remote configuration pins Caddy 2.11.9 and selects Let's Encrypt's
`shortlived` ACME profile. IP certificates are valid for about 160 hours;
Caddy renews them automatically and stores their state in the persistent
`caddy_data` volume. It also configures the public IP as Caddy's default SNI
because browsers commonly omit SNI when connecting to an IP literal through
Docker/NAT.

Allow inbound TCP ports 80 and 443 from the internet so Let's Encrypt can
validate the IP. UDP port 443 is optional and enables HTTP/3. Do not create a
rule for PostgreSQL port 5432.

Trigger deployment and follow Caddy's certificate logs:

```sh
sudo systemctl start marketplace-reconcile.service
docker logs marketplace-caddy-1 --tail 100 --follow
```

Verify HTTPS after issuance:

```sh
curl --fail https://VM_STATIC_EXTERNAL_IP/healthz
```

If a DNS name is added later, replace `CADDY_PUBLIC_ADDRESS` with that name. The
same remote configuration will obtain a certificate for it.

## Operations dashboard

Dozzle is available at `/ops/` on the same address as the application:

```text
https://VM_STATIC_EXTERNAL_IP/ops/
```

It provides container status, resource metrics, and streaming logs. Container
actions are enabled, allowing start, stop, restart, remove, and update. Shell
access and automatic updates are disabled.

Dozzle has write access to the Docker API, which is effectively root-level VM
access. Keep authentication enabled remotely and never publish Dozzle's port
directly. Configuration changes still belong in Git; use Dozzle actions only
for operational recovery.

## Disposable deploy branch

`.github/workflows/reset-deploy.yaml` force-resets `deploy` to `main` every day
at 04:17 America/New_York. Repository rules must allow the workflow token to
force-update `deploy`. The workflow also supports manual runs.

