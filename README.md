# Marketplace

A marketplace monorepo with Next.js, FastAPI, PostgreSQL, Caddy, and Dozzle.

The `marketplace` backend in `services/marketplace` serves all `/api/*`
endpoints through Caddy. The Next.js frontend lives in `services/web`.

## Page URLs

```
/ -> Home / Discover Page
/search?q=bike -> Search Page
/listings/[id] -> Item Detail Page
/my-listings -> My Listings Page
/publish -> Publish New Item
/listings/[id]/edit -> Edit a Listing
/account -> Account and Settings
```

## Quick start

Install Docker with Compose and Make, then run from the repository root:

```sh
make local
```

No local environment file is needed. Open [the app](http://localhost:8080),
[API docs](http://localhost:8080/api/docs), or [container logs](http://localhost:8080/ops/).
Frontend source changes refresh automatically.

Stop the stack while preserving database data:

```sh
make delete
```

## Code checks

With Node.js 24 or newer, npm, and Docker Compose installed:

```sh
npm --prefix services/web ci
make local
make format-test # Format and fix lint in both apps, then run all unit tests
make check       # Check web/backend formatting, lint, and all unit tests
make deploy-test # Test deployment scripts without contacting GitHub or Docker
```

GitHub Actions runs web, backend, and deployment checks on pushes and pull
requests. See the
[local development guide](doc/local-dev.md#formatting-and-unit-tests) for
individual commands and test conventions.

## Guides

- [Local development](doc/local-dev.md): configuration, hot reload, commands, and troubleshooting.
- [GCE deployment](doc/gce.md): VM setup, secrets, HTTPS, deployment pipeline, and operations.
