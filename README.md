# Marketplace

A marketplace monorepo with Next.js, FastAPI, PostgreSQL, Caddy, and Dozzle.

The `marketplace` backend in `services/marketplace` serves all `/api/*`
endpoints through Caddy. The Next.js frontend lives in `services/web`.

`GET /api/regions?input=Boston` returns a JSON array of up to 20 matching
regions, using case-insensitive substring matching on city, state name/code, or
postal code. Each result includes `id`, `label`, `city`, `state_code`, and
`postal_code` (nullable). Matches rank by field: postal code, then city, then
state (name or code). Within the first matching field, earlier substring
positions come first, followed by case-insensitive lexical order of the label,
then ID. A state match uses the earlier position in its name or code.
`input` is required; blank input or no matches returns `[]`. The backend route
is `/regions`; Caddy supplies the `/api` prefix.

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
