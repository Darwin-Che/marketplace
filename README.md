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

With Node.js 24 or newer and npm installed:

```sh
npm --prefix services/web ci
make format-test # Format the web app and run all unit tests
make check       # Check formatting, lint, and run all unit tests
```

GitHub Actions runs the web checks on pushes and pull requests. See the
[local development guide](doc/local-dev.md#formatting-and-unit-tests) for
individual commands and test conventions.

## Guides

- [Local development](doc/local-dev.md): configuration, hot reload, commands, and troubleshooting.
- [GCE deployment](doc/gce.md): VM setup, secrets, HTTPS, deployment pipeline, and operations.
