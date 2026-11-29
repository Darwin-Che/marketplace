# Marketplace

Monorepo framework for local development and a single-VM remote verification
environment. The initial stack contains PostgreSQL and a Caddy edge gateway.

## Compose layout

- `compose.yaml` contains configuration shared by every environment.
- `compose.local.yaml` publishes Caddy and PostgreSQL on the local loopback
  interface.
- `compose.remote.yaml` publishes only Caddy on ports 80/443 and adds remote
  restart and log-rotation policies. PostgreSQL stays private.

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
  up -d --wait
```

Verify the edge gateway:

```sh
curl http://127.0.0.1:8080/healthz
```

It returns `ok`. All other paths return `404` until an application route is
added to `deploy/caddy/Caddyfile`.

Useful commands:

```sh
# Show status
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml ps

# Follow database logs
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml logs -f postgres

# Open psql inside the container
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml \
  exec postgres psql -U marketplace -d marketplace

# Stop without deleting database data
docker compose --env-file .env.local -f compose.yaml -f compose.local.yaml down
```

Running `down --volumes` also deletes the local database and cannot be undone.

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
/var/lib/marketplace/deployed-sha     last successfully deployed commit
/var/lib/marketplace/deployed-env-sha hash of the deployed environment file
```

The `marketplace` Linux user must own the checkout, be able to read
`remote.env`, and have permission to use Docker. Docker group membership is
effectively root-level access and should be limited to this deployment user.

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
the stack even when the Git commit has not changed.

## Remote gateway and TLS

The initial remote environment uses `CADDY_SITE_ADDRESS=:80`, allowing a smoke
test through the VM's external IP:

```sh
curl http://VM_EXTERNAL_IP/healthz
```

Allow inbound TCP port 80 on the VM before running this test. Do not create a
rule for PostgreSQL port 5432.

For HTTPS, reserve a static external IP, point a DNS A record at it, and change
the remote environment to:

```dotenv
CADDY_SITE_ADDRESS=verify.example.com
```

Then allow inbound TCP ports 80 and 443 and UDP port 443. Caddy obtains and
renews the site's TLS certificate automatically. Its certificate state is
stored in the `caddy_data` volume.

## Disposable deploy branch

`.github/workflows/reset-deploy.yaml` force-resets `deploy` to `main` every day
at 04:17 America/New_York. Repository rules must allow the workflow token to
force-update `deploy`. The workflow also supports manual runs.

