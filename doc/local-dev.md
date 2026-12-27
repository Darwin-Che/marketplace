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
make typecheck    # Check web TypeScript types (also: make typecheck-web)
make test         # Run web, backend, and deployment unit tests
make format-test  # Format and fix lint, then run all unit tests
make check        # Check formatting, lint, TypeScript types, and all unit tests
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
CI. `make check` combines those checks with TypeScript checking and all unit
tests. The older
`lint`, `lint-web`, and `lint-backend` Make targets are aliases for the combined
checks; `test-deploy` remains an alias for `deploy-test`.

From `services/web`, the web-only commands are `npm run format`,
`npm run format:check`, `npm run typecheck`, `npm test`, `npm run format:test`,
and `npm run check`.
Type checking runs `next typegen` before `tsc --noEmit` so generated Next.js
types are available on a fresh checkout, including in CI.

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
same backend formatting and lint checks, then runs unit and PostgreSQL
integration tests against isolated schemas in a running development stack.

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

## Listings API

The backend reads listings and their related data from PostgreSQL. After
`make db-seed`, the local database contains 36 demo listings:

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
curl --fail 'http://localhost:8080/api/listings/f1b817f1-40dc-4f6e-b2e6-a9ab6ed8d0f9'
```

`GET /api/listings/{id}` returns a single `Listing` object for an available
item. Missing, hidden, sold, and archived items all return HTTP 404 with
`{"detail": "Listing not found"}`. Malformed UUIDs also return 404. Both
endpoints read the current database state on every request.

The FastAPI route is `/listings`; Caddy exposes it as `/api/listings`. See
`/api/docs` for the response schema. Query and mapping logic lives in
`services/marketplace/app/repositories/listings.py`. Publisher `name` comes from the
user's `username`; UUIDs are serialized as strings, prices as JSON numbers,
and postal codes as strings (for example `"02108"`) or null. Images are ordered
by position; the first image supplies the cover. Listings without images
return an empty cover string and display a “No image” placeholder in Next.js.
Database failures return HTTP 503 with `{"detail": "Database unavailable"}`;
there is no backend mock fallback. The legacy `mock_listings.json` is no longer
read by the API or included in the backend image.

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
fixtures. Search also respects the configured client.
Only explicit mock mode searches the six local fixtures.

### Listing search

Use `make local`, then `make db-migrate` and (on a new local database)
`make db-seed`. The PostgreSQL 17 image ships with pg_search and pgvector.
Use the shared Compose configuration to preload the extensions on older PG17
volumes too. Back up existing databases before switching images. Do not
delete a volume to enable search. Check the current migration with
`make db-current` (search adds revisions 0016 through 0018).

Try [the search page](http://localhost:8080/search?q=chair) and
[the JSON endpoint](http://localhost:8080/api/listings/search?query=chair&limit=20&offset=0).
Search a unique word from a new listing and click through to its detail page.
Edit the description, then hide the listing and verify that it disappears.
A blank page query browses the ordinary listing feed. The API expects a
nonblank `query` of at most 200 characters and the usual limit/offset parameters.

The API ranks up to 100 keyword matches over titles and descriptions. When a
model is configured, it also retrieves up to 100 cosine neighbors with the
current text revision. Reciprocal rank fusion sums 1/(60 + rank) for each
retriever. Equal scores prefer keyword order. The response has the usual
`items`, `total`, `limit` and `offset` fields. The total counts visible candidates
in this bounded union after deduplication, before pagination. Only available
listings from non-banned sellers can appear.

In the desktop header or on the mobile search page, type `b` to see up to
six distinct, publicly visible listing titles. Use the arrow keys and Enter
to search for a suggestion, or press Escape to dismiss it. Enter without a
selection always searches for the text you typed. Suggestions match the
start of a title or a word, and never call the embedding provider.
The web route `/search/suggestions?q=b` uses the configured listings client.
The corresponding backend endpoint is `/api/listings/suggestions?query=b`.

#### Optional semantic search

On x86-64, start a local CPU embedding server alongside the stack after the
database migration. The first run downloads MiniLM into a named model cache.
There is no host port or API key for this service.

```sh
docker compose -f compose.yaml -f compose.local.yaml -f compose.search.yaml up -d --build --wait
docker compose -f compose.yaml -f compose.local.yaml -f compose.search.yaml logs --tail=30 embeddings
```

Alternatively, set `SEARCH_EMBEDDING_BASE_URL` (including `/v1`) and
`SEARCH_EMBEDDING_MODEL` for a trusted OpenAI-compatible service returning
384-dimensional vectors. Pass `SEARCH_EMBEDDING_API_KEY` via the environment
only if needed. Configured endpoints receive search terms and public listing
text. Keep the same model for queries and listings. Changing models requires
re-embedding the catalog, even when the vector dimension stays the same.

The migration queues existing listings. PostgreSQL triggers coalesce new and
edited text in the publishing transaction. The backend worker claims jobs
with a lease, releases the connection while embedding, retries temporary
failures and discards obsolete results. Hidden or banned inventory stays
pending until visible. Without a model or during a provider outage, keyword
search still works. Check progress in the local stack with:

```sh
docker compose -f compose.yaml -f compose.local.yaml exec postgres psql -U marketplace -d marketplace -c "SELECT count(*) AS embedded FROM listing_embeddings"
```

For a clean test run, leave model settings unset and use the database-enabled
suite (`RUN_DATABASE_TESTS=1 make test-backend`) with `make check`.
The database tests use isolated schemas and deterministic test vectors.

To run just the backend tests from the repository root:

```sh
make test-backend
```

The tests run in process with FastAPI's HTTP test client inside the existing
backend container. The default unit suite does not connect to PostgreSQL.

## Sign-in

The backend signs users in with Google and keeps them signed in with its own
JWT. Web pages receive it in an httpOnly `mp_session` cookie; Android and other
API clients send it as `Authorization: Bearer <token>`. A route that needs
sign-in adds a `user: CurrentUser` parameter from `app/api/auth.py`.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/auth/config` | Which sign-in options this server offers |
| `POST /api/auth/google` | Verify a Google ID token, find or create the user, start a session |
| `POST /api/auth/dev-login` | Local only: sign in as any email without Google |
| `POST /api/auth/seed-login` | Sign in as an existing seeded user with username and passcode |
| `POST /api/auth/logout` | Clear the session cookie |
| `GET /api/users/me` | The signed-in user, or 401 |

After `make local` and `make db-migrate`, open http://localhost:8080/signin.
`compose.local.yaml` turns on the development sign-in form, so no Google setup
is needed to try it. After signing in, the top bar shows the account menu and
http://localhost:8080/account shows the profile; signed-out visitors to
`/account` are sent to sign in first. An account with a `.edu` address gets the
verified-student badge. To test the real Google button, create a Web OAuth
client ID in Google Cloud with `http://localhost` and `http://localhost:8080` as
authorized JavaScript origins. Set `GOOGLE_CLIENT_ID` in `compose.local.yaml`, then:

```sh
make force-recreate marketplace
```

### Reports and public profiles

| Endpoint | Purpose |
| --- | --- |
| `POST /api/reports` | Report a listing (sign-in needed; once per user per listing) |
| `GET /api/users/{id}` | A user's public profile; it never includes the email |
| `GET /api/users/{id}/listings` | That user's available listings, newest first |

The listing page at `/listings/{id}` shows the photo gallery, location,
logistics, the seller card and the report dialog; `/users/{id}` is the public
profile. Seeded demo users have profiles too: with no Google name, a profile
shows the `username`. Missing, banned, and malformed user IDs all return HTTP
404. A report of a missing or unavailable listing returns 404, of your own
listing 400, and a second report of the same listing 409. Deleting a listing
deletes its reports.

The first sign-in creates the user. Its `username` comes from the email, in the
style of the seed users: `alice.smith@nyu.edu` becomes `alice_smith`, and a
taken name gets `_2`, `_3`, and so on. Query and mapping logic lives in
`services/marketplace/app/repositories/users.py`.

Remote Google sign-in needs `AUTH_JWT_SECRET` (at least 32 random characters)
and `GOOGLE_CLIENT_ID`; until they are set, Google sign-in answers HTTP 503.
Seeded-account sign-in needs the session secret but does not need Google
credentials. Never turn on `AUTH_DEV_LOGIN` remotely.

### Sign in as a seeded user

Local Compose also sets `AUTH_SEED_LOGIN=true`, independently of Google and
passwordless development login. Run `make db-migrate` and `make db-seed-users`,
then read the passcodes from your local database:

```sh
make print-seed-passcode
```

At `/signin`, use **Demo account sign-in** with one of these usernames and its
case-sensitive passcode. Each user seed run replaces the selected users'
passcodes with new six-letter lowercase random strings. The separate `seed_credentials`
table stores them in plaintext, and you can edit them directly with SQL. No
Google profile is required or created. User IDs and listing ownership remain
unchanged. Passcodes are never exposed through `/api/auth/config` or profiles.
See the [user seed guide](../services/marketplace/seeds/data/users/README.md).

## Configuration

### Backend package layout

The backend service root contains application code, database migrations,
explicit seed commands, and tests:

```text
services/marketplace/
├── app/
│   ├── main.py                 # FastAPI assembly and lifespan
│   ├── auth_tokens.py          # Sign-in settings, session JWTs, Google ID token checks
│   ├── api/
│   │   ├── dependencies.py     # Request database session and error handling
│   │   ├── auth.py             # Sign-in settings and the CurrentUser dependency
│   │   └── routes/             # Listings, sign-in, users, reports, diagnostics
│   ├── db/                     # Declarative base, sessions, connection CLI
│   ├── models/                 # SQLAlchemy ORM models
│   ├── schemas/                # Pydantic API response schemas
│   └── repositories/           # Database queries and response mapping
├── migrations/                # Alembic revisions
├── seeds/                     # Import programs and bundled fixture data
└── tests/                     # Unit and PostgreSQL integration tests
```

Uvicorn starts `app.main:app`. `app.models` registers all ORM models for
Alembic; model declarations do not connect to the database or create tables.
The connection check runs with `python -m app.db`. Existing Make targets and
`python -m seeds.regions`, `python -m seeds.users`, and
`python -m seeds.listings` retain their command names.

### PostgreSQL connection setup

The backend has SQLAlchemy ORM connection and session factories in
`services/marketplace/app/db/session.py`, using Psycopg's async driver. FastAPI
creates a shared engine and session factory during lifespan startup, opens
a session per listing request, and disposes the engine at shutdown.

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
is created. Default route unit tests replace the database session and query
functions; opt-in PostgreSQL tests exercise real queries and seeded relations.
`/healthz` remains a liveness check and does not query PostgreSQL.

`PGPORT`, `PGDATABASE`, and `PGUSER` default to the values above. `PGPASSWORD`
must be supplied explicitly. SQLAlchemy constructs the connection URL from
these settings so passwords containing reserved URL characters work correctly.

### Core listing ORM model

`services/marketplace/app/models/listing.py` defines the core SQLAlchemy `Listing`
model for the `listings` table. It uses UUID IDs, a 30-character title,
an optional description, exact `NUMERIC(12,2)` pricing, quantity, status,
publisher and region IDs, and timezone-aware timestamps. Named check
constraints enforce nonnegative prices, positive quantities, and the four
listing statuses. A composite index supports filtering by status and sorting
by creation time and ID. SQLAlchemy updates `updated_at` when it emits updates.

`publisher_id` is a required UUID foreign key to `users.id`, with a `publisher`
ORM relationship. `region_id` is a required UUID foreign key to `regions.id`,
with a `region` ORM relationship. Its `images` relationship loads image rows in
position order. Its `logistics` relationship holds the methods offered by the
listing, ordered by method name.
This model definition does not create tables or change the API's Pydantic
schemas. Public responses are mapped explicitly from ORM rows, rather than
exposing the ORM models directly.

### Users and UUID identifiers

`services/marketplace/app/models/user.py` defines `users` with `id`, a required unique
`username`, `created_at`, and `updated_at`. A user can publish multiple listings.
Sign-in adds `google_sub` (unique), `email`, `name`, `avatar_url`, `status`
(`active` or `banned`), `edu_verified`, and `last_login_at`. Seeded demo users
never sign in, so the Google ID, email, name, and avatar stay null for them.
Deleting a user referenced by a listing is rejected by the foreign key.
All application tables use timezone-aware timestamps; SQLAlchemy updates
`updated_at` when it emits updates.

Primary keys use native PostgreSQL UUID storage. SQLAlchemy generates new IDs
with Python's `uuid4()`, and database inserts that omit an ID use
`gen_random_uuid()`, PostgreSQL's UUIDv4 generator. Publisher and region
references must be supplied explicitly rather than generated independently.

### Regions

`services/marketplace/app/models/region.py` defines `regions` with a UUIDv4 `id`,
required `city` and `state_code`, optional `postal_code`, and `created_at` and
`updated_at` timestamps. Postal codes are stored as text to preserve leading
zeros. The ORM's `label` property derives a display label such as
`Boston, MA, 02108`; the label is not stored separately.

Multiple listings can share a region. A listing must reference an existing
region, and deleting a referenced region is rejected. Postal codes remain
strings through the API and Next.js, preserving leading zeros.

### Seed US regions

The Python package at `services/marketplace/seeds` and its GeoNames
`data/US.txt` snapshot are copied into the marketplace image. The seed is an
explicit command, separate from migrations and application startup.

With the local stack running, build the image, apply migrations, then seed:

```sh
docker compose -f compose.yaml -f compose.local.yaml build marketplace
make db-migrate
make db-seed-region
```

`db-seed-region` starts a one-off container from the marketplace service image,
runs `python -m seeds.regions`, and removes the container when it exits. It
reuses Compose's database environment and network; it does not execute the
seed in the running API container or start dependencies.

To validate and count the bundled data without connecting to PostgreSQL:

```sh
docker compose -f compose.yaml -f compose.local.yaml run --rm --no-deps -T \
  marketplace python -m seeds.regions --dry-run
```

The optional `--source /path/to/US.txt` argument selects another GeoNames file
inside the container. The default path is relative to the Python module,
rather than the current working directory. Remote runs use the same module
with the remote Compose override and environment file.

The importer validates all records before writing, preserves five-digit ZIP
strings, deduplicates city/state/ZIP combinations, and derives one city/state
row with `postal_code = NULL`. Missing-state records are skipped and counted;
other invalid records fail with a line number. Dataset provenance, checksum,
and GeoNames attribution are documented in
[`seeds/data/README.md`](../services/marketplace/seeds/data/README.md).

Inserts are batched within a single transaction. Revision
`0006_regions_unique_location` adds a unique constraint on state, city, and
postal code with `NULLS NOT DISTINCT`, so city-only rows are also unique.
Reruns insert only missing keys and preserve existing UUIDs and timestamps.
The importer reports inserted and existing counts; it does not delete or
rename existing regions when the source snapshot changes.

### Seed demo users and listings

The six user JSON fixtures live in `seeds/data/users`. The 36 listing fixtures
live in sender folders under `seeds/data/listings`. Their UUIDv4 IDs are
stable fixture identities; do not regenerate IDs when editing content.

After building the marketplace image and applying migrations, import all
fixtures in dependency order:

```sh
docker compose -f compose.yaml -f compose.local.yaml build marketplace
make db-migrate
make db-seed
```

`db-seed` runs regions, users, and listings sequentially, including under
`make -j`. You can also run each step separately:

```sh
make db-seed-region
make db-seed-users
make db-seed-listings
```

Each command runs a Python module in a one-off marketplace container and
removes the container afterward. PostgreSQL must already be running. Seeds
are explicit commands and are not invoked by remote deployment or API startup.

For the VM database, use `make db-seed-remote` on the VM as described in the
[remote seeding instructions](gce.md#seed-the-remote-database).

`python -m seeds.users` and `python -m seeds.listings` accept `--source` for a
single JSON file or directory. Directories are searched recursively. Use
`--dry-run` to validate files without connecting to PostgreSQL:

```sh
docker compose -f compose.yaml -f compose.local.yaml run --rm --no-deps -T \
  marketplace python -m seeds.users --dry-run
docker compose -f compose.yaml -f compose.local.yaml run --rm --no-deps -T \
  marketplace python -m seeds.listings --dry-run
```

Each importer validates its complete input before writing, then uses one
transaction. Listings require existing publisher UUIDs and region keys
matching city, state, and postal code (including null for city-only regions).
Missing references fail with the source filename; dry runs validate file
contents only, with database references checked during import.

Reruns report inserted, updated, and unchanged counts. Existing users are
matched by ID; conflicting usernames owned by another ID fail rather than
reassign identities. Listing fields and explicit timestamps are updated to
match their fixture. Images are matched by position and logistics by method,
preserving existing child IDs for retained keys. Child rows omitted from an
imported listing are removed. Unchanged rows retain their timestamps. Users
and listings absent from the input are left in place. Listing endpoints read
these rows directly; seed changes are visible on the next API request.

### Listing images

`services/marketplace/app/models/listing_image.py` defines `listing_images` with a
UUIDv4 `id`, required `listing_id`, `url`, and integer `position`, plus
`created_at` and `updated_at`. Positions start at zero and must be nonnegative
and unique within each listing. Gaps in positions are allowed.

`Listing.images` loads images in position order. The `cover_image` property
returns the URL with the lowest position, or `None` for an empty image list.
Load the image relationship before reading this property in async code, for
example with SQLAlchemy's `selectinload(Listing.images)`.

Deleting a listing deletes its image rows through the database foreign key's
`ON DELETE CASCADE`. Removing an image from the ORM collection also deletes
that row. These operations remove stored URLs; they do not delete externally
hosted files. Listing endpoints serialize the ordered image rows as URL arrays.

### Listing logistics

`services/marketplace/app/models/listing_logistics.py` defines `listing_logistics`
with a UUIDv4 `id`, required `listing_id` and `method`, optional floating-point
`max_distance_km`, and `created_at` and `updated_at` timestamps.

A listing can offer multiple methods, with one row per method. Database
constraints allow only `pickup`, `dropoff`, and `delivery`. Pickup requires
`max_distance_km` to be null; dropoff and delivery require a positive, finite
distance in kilometers. Zero, negative, infinite, and NaN distances are rejected.

`Listing.logistics` is a collection; load it explicitly in async code with
`selectinload(Listing.logistics)`. Removing a method from the ORM collection
deletes that row. Deleting a listing also deletes its logistics rows through
the database foreign key's `ON DELETE CASCADE`. Existing listings can have no
logistics rows; this migration does not choose methods for them. Listing
endpoints serialize the stored methods and distances.

### GCS image uploads

Images are optional; listing reads and text-only publishing work without GCS.
Image endpoints return `503` when storage is not configured. The default bucket is
`marketplace-listing_images` in project `secondhand-marketplace-516205`; shell or
remote environment settings can override these public identifiers. The bucket uses
fine-grained access with public access prevention enabled. Our code uses IAM and
signed URLs and does not require object ACL changes. Both raw uploads
and sanitized images stay private; the app serves short-lived download redirects
for available listings, or for the owner of a hidden/unpublished image.

Configure the backend with:

- `GCS_ASSET_BUCKET`: private bucket name.
- `GCS_PROJECT_ID`: project ID (optional if ADC discovers it automatically).
- `GCS_SIGNING_SERVICE_ACCOUNT`: signing service-account email, defaulting to
  `marketplace-images@secondhand-marketplace-516205.iam.gserviceaccount.com`. Set this when
  using credentials without a private signing key, such as a VM's attached service
  account. The runtime needs permission to call IAM `signBlob` on this account.
- Application Default Credentials (ADC). On GCE, use the VM's attached service
  account. Locally, mount an ADC file read-only; never commit credentials.

Both the runtime identity and the signed-URL identity need object read/create
permissions for the bucket. Enable the IAM Service Account Credentials API when
using IAM signing. For local ADC mounting, use `compose.gcs.example.yaml` as a
Compose override and set `GCP_ADC_FILE` to an existing absolute file path.
An ignored `compose.gcs.local.yaml` override is included automatically by local
Make commands. Run the backend as the local credential file's owner when using
this override, so the ADC file can keep its private permissions:

The configured development machine currently mounts the dedicated
`~/.config/gcloud/marketplace-image-adc.json` file, which impersonates the image
service account using the authorized local CLI sign-in. The file stays outside
the repository with mode `0600`, and the container mount is read-only. The local
Compose override contains its path and host UID/GID, without credential contents.
For a fresh machine, the standard impersonation login below creates the normal
`application_default_credentials.json` file instead.

For local development with service-account impersonation:

1. Enable the **IAM Service Account Credentials API** in the GCS project.
2. On the `marketplace-images` service account itself, grant **Service Account
   Token Creator** (`roles/iam.serviceAccountTokenCreator`) to your Google login
   and to `marketplace-images@secondhand-marketplace-516205.iam.gserviceaccount.com`.
   Your login uses this to impersonate the account; the resulting service-account
   credentials use it to sign upload/download URLs as that same account. Scope
   these grants to the service account.
3. With the Google Cloud CLI installed on the development machine, run:

   ```sh
   gcloud auth application-default login \
     --impersonate-service-account=marketplace-images@secondhand-marketplace-516205.iam.gserviceaccount.com
   ```

   Complete the Google sign-in in your browser. Mount the resulting local ADC
   file using the override below. No downloaded service-account private key is
   required for this flow.

```sh
export GCS_PROJECT_ID=secondhand-marketplace-516205
export GCS_ASSET_BUCKET=marketplace-listing_images
export GCS_SIGNING_SERVICE_ACCOUNT=marketplace-images@secondhand-marketplace-516205.iam.gserviceaccount.com
export GCP_ADC_FILE=/absolute/path/to/application_default_credentials.json
export GCP_LOCAL_UID=$(id -u)
export GCP_LOCAL_GID=$(id -g)
cp compose.gcs.example.yaml compose.gcs.local.yaml
docker compose -f compose.yaml -f compose.local.yaml -f compose.gcs.example.yaml \
  up -d --build --force-recreate --no-deps --wait marketplace
make db-migrate
```

Configure bucket CORS for the actual frontend origins and these upload headers
(add the production origin when deploying):

The local-origin policy is saved in `deploy/gcs/cors.local.json` and has been
applied to `marketplace-listing_images`. To apply that policy on a fresh bucket,
use your administrative CLI login:

```sh
gcloud storage buckets update gs://marketplace-listing_images \
  --cors-file=deploy/gcs/cors.local.json \
  --project=secondhand-marketplace-516205
```

The policy contents are:

```json
[
  {
    "origin": ["http://localhost:8080", "http://localhost:3000"],
    "method": ["PUT"],
    "responseHeader": ["Content-Type", "x-goog-if-generation-match"],
    "maxAgeSeconds": 3600
  }
]
```

`POST /api/assets` accepts `{upload_id: <client UUID>, size: <bytes>}` and returns
an asset ID, a ten-minute signed upload URL, required headers, and the asset's
24-hour expiration. Repeating a reservation with the same owner/upload UUID
returns the same asset. Each owner may have at most 20 outstanding unexpired
uploads. URLs allow creation only, preventing overwrites. The 10 MB limit is
checked from GCS metadata and the downloaded bytes during completion; the signed
PUT does not enforce a storage-side maximum; upload-byte enforcement happens at
completion.

The blocking completion endpoint verifies ownership, expiration, actual size,
and the exact GCS object generation. A bounded child process accepts only
non-animated JPEG/PNG/WebP, rejects corrupt images, caps total pixels at 40 million
and either dimension at 12,000, applies orientation, resizes to at most 2048×2048,
and writes a fresh WebP without source metadata. Decoding has a 768 MB address
space limit, a 10-second CPU limit, and a 12-second wall limit. GCS operations
have timeouts and run outside the event loop. Each backend process accepts at
most two simultaneous image processing operations; excess work returns a retryable
`503`. Processing uses a recoverable
two-minute lease and holds no database locks during GCS or decoding work.

Publishing locks assets in ID order and attaches them in the same transaction
as the listing and idempotency response. Asset IDs participate in the request
fingerprint, including their order. Existing text-only fingerprints stay compatible.
Images must be owned, ready, unexpired, and unattached. The database also makes
each asset association unique. Stable `/api/assets/{id}/image` URLs are stored;
expiring GCS download URLs are generated on demand and are not persisted.

Image download URLs last 12 hours. Sanitized GCS objects use
`Cache-Control: private, max-age=43200` for a 12-hour browser cache. The stable image
endpoint returns a browser-cacheable redirect whose lifetime is bounded by the
signed URL's remaining validity (with a one-second rounding margin), and by asset
expiration for unattached images. `Vary: Cookie, Authorization` separates cached
redirects between login sessions. Upload URLs retain their ten-minute lifetime.
Previously downloaded images and issued download URLs can remain usable during
this window after a listing is hidden or its access changes.

Automatic cleanup is deferred. Expired assets cannot be attached, but their
records and GCS objects remain. A future cleanup worker must lock eligible asset
rows and mark them `deleting` before deleting objects; publishing rejects that
state. Never put an age-only deletion rule on sanitized `images/` objects since
they may be attached. A lifecycle rule scoped to `raw/` can remove originals
after a grace period longer than the 24-hour upload lifetime and signed URL TTL.

### Database migrations

Revision `0010_image_assets` adds owned upload records and unique asset references
on listing images. Apply it before using image endpoints. Downgrading removes
upload tracking and asset references but preserves listing image URLs and does
not delete GCS objects; those URLs require the image endpoint and asset records
to keep working.

Revision `0009_listing_idempotency` adds `listing_creations`, with a composite
primary key on publisher and UUID idempotency key, a request fingerprint, and the
original creation response. It supports safe retries of `POST /api/listings`,
including concurrent requests. Apply it with `make db-migrate` before using the
updated endpoint. Downgrading this revision drops retry records and preserves
listings, users, and logistics; retained keys will no longer prevent duplicates.

Alembic versions the schema in `services/marketplace/migrations`. It uses the
same `PG*` settings as the connection check, with no credentials in
`alembic.ini`. The initial revision, `0001_create_listings`, creates the core
table, its three check constraints, and its listing-order index. It also
records the applied revision in `alembic_version`.

Revision `0002_users_uuid_ids` adds users, converts the three listing ID columns
from text to UUID, gives listing IDs a UUIDv4 default, and adds the publisher
foreign key. Existing rows with
legacy text IDs or publishers without matching users need a separate data
migration before this revision can succeed; it does not invent users or replace
existing IDs. A failed upgrade rolls back its schema changes.

Revision `0003_create_regions` creates regions and links `listings.region_id`
to `regions.id`. It adds no seed data. Existing listings, if any, require
matching region records before the foreign key can be added.

Revision `0004_create_listing_images` creates ordered listing images and their
foreign key, position check, and unique constraint. It inserts no image data
and preserves existing listings.

Revision `0005_create_listing_logistics` adds logistics methods, a listing
foreign key, uniqueness per listing and method, and method/distance checks.
It inserts no data and preserves existing listings and their images.

Revision `0006_regions_unique_location` makes city/state/ZIP combinations
unique, treating null postal codes as equal for city-only rows. If an older
database has duplicate region keys, resolve those duplicates and their listing
references before applying this constraint; the migration does not delete data.

Revision `0007_users_sign_in` adds the sign-in columns to `users`, the unique
Google ID constraint, the status check, and the email index. Existing users are
preserved: they become `active`, unverified, and have no Google ID.

Revision `0011_create_reports` adds listing reports with reporter and listing
foreign keys, one report per user per listing, and reason and status checks.
It inserts no data.

Revision `0013_create_proposals` adds buyers' proposals on listings, with
listing and buyer foreign keys and checks on quantity, total price, logistics
method, and status. A listing or user that has proposals cannot be deleted.
It inserts no data.

With the local database running, rebuild the backend to include migration
files and apply pending migrations:

```sh
make force-recreate marketplace
make db-migrate
make db-current
```

`db-migrate` runs `alembic upgrade head`. Repeating it at the current revision
has no effect. `db-current` displays the applied revision. Migrations run
explicitly; starting the API does not change the schema. Migrations insert no
listing rows; the explicit seed commands provide demo data.

To review migration SQL from the existing container without applying it:

```sh
docker compose -f compose.yaml -f compose.local.yaml \
  exec marketplace python -m alembic upgrade head --sql
```

For a future model change, use `alembic revision --autogenerate -m 'description'`
inside the backend container and review the generated migration before applying
it. The local source mount makes the generated file available on the host.
Downgrading `0013` drops proposals and their data, preserving users and listings.
Downgrading `0011` drops reports and their data, preserving users and listings.
Downgrading `0007` drops the sign-in columns and their data, preserving users.
Downgrading `0006` removes the region uniqueness constraint, preserving regions.
Downgrading `0005` drops logistics rows and their data, preserving listings.
Downgrading `0004` drops listing images and their data, preserving listings.
Downgrading `0003` removes the region foreign key and drops regions and their
data, preserving listing region IDs. Downgrading `0002` drops users and their
data, removes the publisher foreign key, and converts listing UUIDs back to
text. The initial migration has a downgrade that drops `listings`, so
downgrading to `base` removes all application tables' data.

The normal backend test suite checks offline SQL generation. To additionally
verify upgrades, database constraints, ORM consistency, and rollback against
local PostgreSQL:

```sh
RUN_DATABASE_TESTS=1 make test-backend
```

Run that command from the repository root with PostgreSQL running. The
integration tests create and remove their own temporary schemas; they do not
modify application tables.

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
backend after Python source edits so it reloads the changed modules. Database
and seed imports are visible on subsequent requests without a restart:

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

FastAPI emits a `request_latency` JSON message through Uvicorn's logger for every
HTTP request, including errors and health checks. Each message includes `method`,
`path`, `status`, `duration_ms`, and `outcome`. Timing covers application processing,
the streamed response body, and any response background tasks. Query strings,
headers, and request bodies are omitted. These logs also cover direct requests
from Next.js to the backend. Uvicorn's default access log is disabled to avoid
duplicate request entries; startup and error logs remain enabled. Rebuild and
recreate the backend to apply the Dockerfile's logging flag:

```sh
make force-recreate marketplace
docker compose -f compose.yaml -f compose.local.yaml logs -f --tail 100 marketplace
```

Caddy writes JSON access logs to stdout for both frontend and `/api/*` requests.
`duration` measures the total request time at the gateway in whole milliseconds
(sub-millisecond requests appear as `0`).
`upstream_duration_ms` measures proxy time, including the upstream response body;
`upstream_latency_ms` measures time to the upstream response headers. Requests
from Next.js directly to the backend bypass Caddy and are not logged here.

After changing the Caddy logging configuration, run `make force-recreate caddy`.
View timings with:

```sh
docker compose -f compose.yaml -f compose.local.yaml logs -f --tail 100 caddy
```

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

To delete all local database data and rebuild it from migrations and seeds:

```sh
make db-delete-volume
make local
make db-migrate
make db-seed
```

`db-delete-volume` stops the backend, stops and removes the PostgreSQL container,
and deletes `marketplace_postgres_data`. It preserves Caddy and Dozzle volumes.
The deletion is immediate and has no confirmation prompt.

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
