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

The shared tooling requires Node.js 24 or newer, npm, and Docker Compose on
your host. Backend tools run in the existing `marketplace` container using
Python 3.13; no host Python environment is required. If you use nvm, run
`nvm use` from `services/web` to select the version in `.nvmrc`.

Install the locked dependencies once, and again after dependency changes:

```sh
npm --prefix services/web ci
make local
```

`compose.local.yaml` selects the backend's `development` image target, which
includes Ruff and test dependencies. It bind-mounts `services/marketplace` at
`/app` and mounts deployment scripts read-only for their unit tests. Backend
Make commands use `docker compose exec` in that running container, with the
host UID/GID so formatting retains host file ownership. Ruff's cache stays in
`/tmp`, and Python bytecode writes are disabled in local development.

After pulling this configuration change, run `make force-recreate marketplace`
once. `make setup-backend` remains a shortcut for that rebuild; it no longer
creates or installs a local virtual environment. `compose.remote.yaml` selects
the `production` target, with runtime dependencies and image-baked source.

From the repository root:

```sh
make format       # Apply formatting and automatic lint fixes to both apps
make format-check # Check formatting and lint without changing files
make test         # Run web, backend, and deployment unit tests
make format-test  # Format and fix lint, then run all unit tests
make check        # Check formatting, lint, and run all unit tests
make deploy-test  # Test remote deployment orchestration with stubbed commands
```

Use the `-web` or `-backend` suffix to target one app, for example
`make format-backend`, `make format-check-web`,
`make test-web`, or `make test-backend`. PostgreSQL integration tests are
opt-in via `RUN_DATABASE_TESTS=1` and the database connection settings; the
default test command needs no database but requires the backend development
container to be running.

`format` runs ESLint/Ruff with automatic fixes, then Prettier/Ruff formatting.
Lint problems that cannot be fixed automatically fail the command. The
read-only `format-check` runs both lint and formatting checks and is used by
CI. `make check` combines those checks with all unit tests. The older
`lint`, `lint-web`, and `lint-backend` Make targets are aliases for the combined
checks; `test-deploy` remains an alias for `deploy-test`.

From `services/web`, the web-only commands are `npm run format`,
`npm run format:check`, `npm test`, `npm run format:test`, and `npm run check`.

Unit tests use Node's built-in test runner. Add tests under `services/web/tests`
with filenames ending in `.test.mjs`; nested directories are included. The tests
can import erasable TypeScript modules directly using their `.ts` extension.
React component tests involving JSX need additional runner configuration.

Prettier formats supported files in `services/web`, excluding generated output,
the dependency lockfile, and generated agent instructions. CI checks formatting
without rewriting files. The Web CI workflow runs formatting checks, ESLint,
and unit tests on pushes and pull requests; it can also be started manually.
Ruff formats and lints backend Python files, including migrations and tests,
using `services/marketplace/pyproject.toml`. The Backend CI workflow runs the
same backend formatting, lint, and unit-test Make targets inside a running
backend development container.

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

To run just the backend tests from the repository root:

```sh
make test-backend
```

The tests run in process with FastAPI's HTTP test client inside the existing
backend container. The default unit suite does not connect to PostgreSQL.

## Configuration

### PostgreSQL connection setup

The backend has SQLAlchemy ORM connection and session factories in
`services/marketplace/database.py`, using Psycopg's async driver. This step
adds connectivity only; listing endpoints continue to serve mock data.

Compose supplies `PGHOST=postgres`, `PGPORT=5432`, `PGDATABASE=marketplace`,
and `PGUSER=marketplace`. The local override supplies the public development
password as `PGPASSWORD`. Remote deployments reuse the existing
`POSTGRES_PASSWORD` secret for the backend's `PGPASSWORD`.

After rebuilding the backend, check the connection from the repository root:

```sh
make force-recreate marketplace
make db-check
```

With PostgreSQL already running, this executes `SELECT 1` through an async ORM
session and prints `PostgreSQL connection OK (SELECT 1 = 1).` It closes the
session and disposes the connection pool afterward. The command creates no
tables and does not seed data. Database configuration is read when the engine
is created, so the current mock endpoint tests still run without PostgreSQL.

`PGPORT`, `PGDATABASE`, and `PGUSER` default to the values above. `PGPASSWORD`
must be supplied explicitly. SQLAlchemy constructs the connection URL from
these settings so passwords containing reserved URL characters work correctly.

### Core listing ORM model

`services/marketplace/listing_orm.py` defines the core SQLAlchemy `Listing`
model for the `listings` table. It uses text IDs, a 30-character title,
an optional description, exact `NUMERIC(12,2)` pricing, quantity, status,
publisher and region IDs, and timezone-aware timestamps. Named check
constraints enforce nonnegative prices, positive quantities, and the four
listing statuses. A composite index supports filtering by status and sorting
by creation time and ID. SQLAlchemy updates `updated_at` when it emits updates.

Publisher and region IDs are required text columns for now; their foreign
keys and ORM relationships will follow with the related tables. Images and
logistics will also have separate tables. This model definition does not
create tables or change the API's Pydantic schemas.

### Database migrations

Alembic versions the schema in `services/marketplace/migrations`. It uses the
same `PG*` settings as the connection check, with no credentials in
`alembic.ini`. The initial revision, `0001_create_listings`, creates the core
table, its three check constraints, and its listing-order index. It also
records the applied revision in `alembic_version`.

With the local database running, rebuild the backend to include migration
files and apply pending migrations:

```sh
make force-recreate marketplace
make db-migrate
make db-current
```

`db-migrate` runs `alembic upgrade head`. Repeating it at the current revision
has no effect. `db-current` displays the applied revision. Migrations run
explicitly; starting the API does not change the schema. Listing endpoints
still serve mock data, and this migration inserts no listing rows.

To review migration SQL from the existing container without applying it:

```sh
docker compose -f compose.yaml -f compose.local.yaml \
  exec marketplace python -m alembic upgrade head --sql
```

For a future model change, use `alembic revision --autogenerate -m 'description'`
inside the backend container and review the generated migration before applying
it. The local source mount makes the generated file available on the host.
The initial migration
has a downgrade that drops `listings`, so downgrading removes its data.

The normal backend test suite checks offline SQL generation. To additionally
verify upgrades, database constraints, ORM consistency, and rollback against
local PostgreSQL:

```sh
RUN_DATABASE_TESTS=1 make test-backend
```

Run that command from the repository root with PostgreSQL running. The
integration test creates and
removes its own temporary schema; it does not modify application tables.

### Compose settings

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

The Marketplace API source is bind-mounted in local development. Restart the
backend after source or mock-data edits so Python reloads the changed modules:

```sh
docker compose -f compose.yaml -f compose.local.yaml restart marketplace
```

Rebuild after changing backend requirements or its Dockerfile:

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
