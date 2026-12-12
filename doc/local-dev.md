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

## Formatting and unit tests

The web tooling requires Node.js 24 or newer and npm on your host. Node 24 is
also used by Docker and GitHub Actions. If you use nvm, run `nvm use` from
`services/web` to select the version in `.nvmrc`.

Install the locked dependencies once, and again after dependency changes:

```sh
npm --prefix services/web ci
```

From the repository root:

```sh
make format       # Apply Prettier formatting to the web app
make format-check # Check formatting without changing files
make test         # Run all web unit tests
make format-test  # Format the web app, then run all unit tests
make check        # Check formatting, lint, and run all unit tests
```

From `services/web`, the equivalent commands are `npm run format`,
`npm run format:check`, `npm test`, `npm run format:test`, and `npm run check`.

Unit tests use Node's built-in test runner. Add tests under `services/web/tests`
with filenames ending in `.test.mjs`; nested directories are included. The tests
can import erasable TypeScript modules directly using their `.ts` extension.
React component tests involving JSX need additional runner configuration.

Prettier formats supported files in `services/web`, excluding generated output,
the dependency lockfile, and generated agent instructions. CI checks formatting
without rewriting files. The Web CI workflow runs formatting checks, ESLint,
and unit tests on pushes and pull requests; it can also be started manually.

## Service addresses

| Service | Address |
| --- | --- |
| Application through Caddy | http://localhost:8080/ |
| Marketplace API example | http://localhost:8080/api/hello |
| FastAPI documentation | http://localhost:8080/api/docs |
| Dozzle container status and logs | http://localhost:8080/ops/ |
| Next.js directly | http://localhost:3000/ |
| PostgreSQL | `127.0.0.1:5432` |

Use port 8080 when testing the complete application. Caddy routes `/api/*` to
the `marketplace` FastAPI service, `/ops/` to Dozzle, and other paths to Next.js.
Direct access on port 3000 bypasses Caddy and its API routing.

Next.js server-side requests can use `BACKEND_INTERNAL_URL`, fixed to
`http://marketplace:8000` inside Docker. Browser requests should use `/api` through
Caddy.

Check the gateway and backend:

```sh
curl --fail http://localhost:8080/healthz
curl --fail http://localhost:8080/api/hello
```

The responses are `ok` and `{"message": "Hello, world!"}`, respectively.
The gateway health endpoint checks Caddy; Compose separately checks the web,
backend, database, and Dozzle services.

## Listings API preview

The backend currently serves 30 mock listings without accessing PostgreSQL:

```sh
curl --fail 'http://localhost:8080/api/listings?limit=2&offset=0'
```

The response contains `items` (matching the frontend `Listing` shape), `total`
(the number of available listings before pagination), `limit`, and `offset`.
Only available listings are returned, ordered by creation time descending and
then ID descending. `limit` defaults to 20 and accepts 1–100; `offset` defaults
to 0 and must be nonnegative. Invalid pagination returns HTTP 422. An offset
beyond the results returns an empty `items` array with the same `total`.

Fetch an individual listing by ID:

```sh
curl --fail 'http://localhost:8080/api/listings/chair'
```

`GET /api/listings/{id}` returns a single `Listing` object for an available
item. Missing, hidden, sold, and archived items all return HTTP 404 with
`{"detail": "Listing not found"}`. This endpoint uses the same backend mock
data as the list endpoint and does not access PostgreSQL.

The FastAPI route is `/listings`; Caddy exposes it as `/api/listings`. See
`/api/docs` for the response schema. Backend mock data lives in
`services/marketplace/mock_listings.json`.

### Next.js listings data source

The home page reads the listings endpoint on the Next.js server and supports
Previous/Next pagination using webpage URLs such as `/?page=2`. Pages are
numbered from 1, with 20 items per page; Next.js translates the page number
into the backend's `limit` and `offset` arguments. Missing or invalid page
numbers use page 1. `src/lib/listings.ts` selects the source;
`src/lib/listings-client.ts` selects either `listings/api-client.ts` or
`listings/mock-client.ts`. Response validation lives in `listings/response.ts`;
the contract and pagination rules live in `listings/shared.ts`. The six local
fixtures live inside `listings/mock-client.ts`; the factory and server wrapper
do not need mock data passed into them. The shared
`ListingsClient` contract includes both
`getListings(query)` and `getListing(id)`. Components use the same functions in
either mode.

API mode is the default. In Docker, Next.js calls
`http://marketplace:8000/listings` directly. When running Next.js on your host,
the default base URL is `http://localhost:8080/api`. Set `BACKEND_INTERNAL_URL`
to change that base URL; include `/api` when connecting through Caddy.
Requests are uncached, time out after five seconds, and validate the response.
Failures show an error with a retry button; they do not switch to mock data.

To use the six local Next.js fixtures without a backend:

```sh
# From services/web, with npm dependencies installed:
LISTINGS_SOURCE=mock npm run dev
```

To switch the Docker development frontend:

```sh
LISTINGS_SOURCE=mock make force-recreate web
LISTINGS_SOURCE=api make force-recreate web
```

These are server-side runtime settings, so no `NEXT_PUBLIC_` variables are
needed. The local Compose override reads `LISTINGS_SOURCE` from your shell,
defaulting to `api`. Remote deployments use `api` from the shared Compose file.
An unsupported source value is a configuration error.

The API client's `getListing(id)` makes one request to `/listings/{id}` and
maps HTTP 404 to `undefined`, allowing the detail page to show its not-found
state. Other HTTP errors, network failures, and invalid responses propagate to
the error boundary. The mock client looks up the ID directly in its local
fixtures. Keyword search remains
on its existing local demo data; it does not filter just one backend page.

To run the backend endpoint tests locally with Python 3.13 or newer:

```sh
cd services/marketplace
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
```

The tests run in process with FastAPI's HTTP test client and need neither
Docker nor PostgreSQL.

## Configuration

- `compose.yaml`: shared service configuration and fixed image versions.
- `compose.local.yaml`: development image target, source mounts, loopback
  ports, and development database password.
- `compose.remote.yaml`: VM settings; used only for remote deployment.

No `.env` or `.env.local` file is needed for the default local settings.
`LISTINGS_SOURCE` is an optional shell override in `compose.local.yaml`.
Edit the Compose files to change ports or other fixed settings.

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

The Marketplace API source in `services/marketplace` is also copied into its
image, so rebuild after backend edits:

```sh
docker compose -f compose.yaml -f compose.local.yaml up -d --build --wait marketplace
```

When upgrading a local stack that still has the former `hello` backend, run:

```sh
docker compose -f compose.yaml -f compose.local.yaml \
  up -d --build --force-recreate --remove-orphans --wait
```

This recreates the stack with the renamed backend and updated gateway route,
removes the old backend container, and preserves named volumes.

After editing `deploy/caddy/Caddyfile` or `deploy/caddy/routes.Caddyfile`,
recreate Caddy so it mounts the current files. A reload alone can keep reading
an old file mount:

```sh
make force-recreate caddy
```

Use the same command for other services, for example `make force-recreate
marketplace`. You can pass multiple service names: `make force-recreate
marketplace caddy`. It rebuilds images as needed, force-recreates only the
selected services, and waits for them to start or pass their health checks.
Dependencies are not started or recreated; start the full stack with `make
local` first. Named volumes are preserved. Valid services are `web`,
`marketplace`, `caddy`, `dozzle`, and `postgres`.

## Status, logs, and database access

```sh
# Container status
docker compose -f compose.yaml -f compose.local.yaml ps

# Follow Next.js logs; substitute marketplace, postgres, caddy, or dozzle as needed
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
