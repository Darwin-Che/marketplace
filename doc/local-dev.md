# Local development

For remote deployment, see [the GCE guide](gce.md).

## Start the stack

Install Docker with the Compose plugin and Make. Start Docker, then run from
the repository root:

```sh
make local
```

This builds application images using Docker's build cache, starts the stack,
and waits for health checks. It recreates containers whose image or
configuration changed; it does not force-recreate every container.

The equivalent command is:

```sh
docker compose -f compose.yaml -f compose.local.yaml up -d --build --wait
```

Node.js and Python do not need to be installed on your host to run the stack.
The first build needs network access to download images and dependencies.

## Service addresses

| Service | Address |
| --- | --- |
| Application through Caddy | http://localhost:8080/ |
| FastAPI example | http://localhost:8080/api/hello |
| FastAPI documentation | http://localhost:8080/api/docs |
| Dozzle container status and logs | http://localhost:8080/ops/ |
| Next.js directly | http://localhost:3000/ |
| PostgreSQL | `127.0.0.1:5432` |

Use port 8080 when testing the complete application. Caddy routes `/api/*` to
FastAPI, `/ops/` to Dozzle, and other paths to Next.js. Direct access on port
3000 bypasses Caddy and its API routing.

Next.js server-side requests can use `BACKEND_INTERNAL_URL`, fixed to
`http://hello:8000` inside Docker. Browser requests should use `/api` through
Caddy.

Check the gateway and backend:

```sh
curl --fail http://localhost:8080/healthz
curl --fail http://localhost:8080/api/hello
```

The responses are `ok` and `{"message": "Hello, world!"}`, respectively.
The gateway health endpoint checks Caddy; Compose separately checks the web,
backend, database, and Dozzle services.

## Configuration

- `compose.yaml`: shared service configuration and fixed image versions.
- `compose.local.yaml`: development image target, source mounts, loopback
  ports, and development database password.
- `compose.remote.yaml`: VM settings; used only for remote deployment.

The shared and local Compose files have no `${...}` substitutions. No `.env`
or `.env.local` file is needed for local application settings. Edit the Compose
files to change ports or other fixed settings.

Local PostgreSQL credentials are:

```text
Database: marketplace
Username: marketplace
Password: marketplace-local
```

These are public development credentials. The remote configuration requires
a separate password from `/etc/marketplace/remote.env` on the VM.

Published local ports bind only to `127.0.0.1`. Dozzle is unauthenticated
locally and can control containers; use it only on your development machine.

## Edit and rebuild

The web container runs `next dev` and mounts `services/web/src` and
`services/web/public`. Saving frontend source changes triggers Fast Refresh.

Dependency files, Next.js configuration, and the Dockerfile are copied into
the image. Rebuild after changing them:

```sh
docker compose -f compose.yaml -f compose.local.yaml up -d --build --wait web
```

FastAPI source is also copied into its image, so rebuild after backend edits:

```sh
docker compose -f compose.yaml -f compose.local.yaml up -d --build --wait hello
```

After editing `deploy/caddy/Caddyfile` or `deploy/caddy/routes.Caddyfile`,
recreate Caddy so it mounts the current files. A reload alone can keep reading
an old file mount:

```sh
docker compose -f compose.yaml -f compose.local.yaml \
  up -d --force-recreate --no-deps caddy
```

## Status, logs, and database access

```sh
# Container status
docker compose -f compose.yaml -f compose.local.yaml ps

# Follow Next.js logs; substitute hello, postgres, caddy, or dozzle as needed
docker compose -f compose.yaml -f compose.local.yaml logs -f --tail 100 web

# Open PostgreSQL's command-line client
docker compose -f compose.yaml -f compose.local.yaml \
  exec postgres psql -U marketplace -d marketplace

# Validate the merged configuration
docker compose -f compose.yaml -f compose.local.yaml config --quiet
```

## Stop and restart

Stop and remove containers and networks while preserving named volumes:

```sh
make delete
```

This runs `docker compose -f compose.yaml -f compose.local.yaml down --remove-orphans`,
which also removes orphaned service containers from this Compose project.

Run `make local` to start again. Database data and Dozzle state survive.
Adding `--volumes` to `down` deletes the local database and other named-volume
data; do that only when you intentionally want a fresh development stack.

To refresh every container without deleting data:

```sh
docker compose -f compose.yaml -f compose.local.yaml \
  up -d --build --force-recreate --remove-orphans --wait
```

This briefly interrupts all services, including PostgreSQL.

## Troubleshooting

### A port is already in use

Check ports 3000, 5432, and 8080 for other development servers or containers.
Stop the conflicting process, or edit the host-side port in
`compose.local.yaml`. Internal container ports stay unchanged.

### Frontend changes are not appearing

Confirm that you edited `services/web/src` or `services/web/public`, and open
the local application rather than the VM. Check `web` logs for compilation
errors. Rebuild the web image if you changed a file outside the mounted
directories.

### A service is crashing or unhealthy

Use `docker compose ... ps` and the service's logs as shown above. For backend
import or file-permission errors, verify the Dockerfile copies readable source
files and rebuild the image.

### PostgreSQL rejects the configured password

PostgreSQL initializes credentials only when its data directory is empty.
Existing volumes retain their original password. Changing the Compose value
does not rotate the database password; update it inside PostgreSQL or keep
using the existing credential. Preserve the volume if its data matters.
