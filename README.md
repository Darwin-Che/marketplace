# Marketplace

A marketplace monorepo with Next.js, FastAPI, PostgreSQL, Caddy, and Dozzle.

The `marketplace` backend in `services/marketplace` serves all `/api/*`
endpoints through Caddy. The Next.js frontend lives in `services/web`.

`POST /api/listings` creates a listing for the signed-in user using the session
cookie or a bearer token. The publish form calls this endpoint through Caddy.
Images are optional. Uploads go directly to a private GCS bucket; the backend
validates and sanitizes them before publication. New listings without images
return `images: []` and `cover_image: ""`.
The backend route is `/listings`; Caddy supplies the `/api` prefix.

Creation requires an `Idempotency-Key` header containing a UUID. The publish form
generates one per intended creation and keeps it for retries of the same payload
while the form remains mounted. Editing the submitted details, successful creation,
or resetting the form starts a new key. Reloading the page starts a new form;
pending keys are not persisted in browser storage.

Keys are scoped to the signed-in publisher. Repeating a key with the same validated
details returns the original `201` response, including hidden listings. Reusing a
key with different details returns `409 Conflict`. The key, request fingerprint,
listing, logistics, and saved response commit together; a failure leaves the key
available for retry. PostgreSQL's composite primary key also serializes concurrent
duplicates. Creation records have no automatic expiry and are deleted when their
publisher is deleted. Apply migration `0009_listing_idempotency` with `make db-migrate`
before starting the updated backend.

Example request body (`region_id` must be a UUID returned by `/api/regions`):

```json
{
  "title": "Office chair",
  "description": "Good condition",
  "price": "45.25",
  "quantity": 1,
  "region_id": "<selected-region-uuid>",
  "status": "available",
  "image_ids": [],
  "logistics": [{ "method": "pickup", "max_distance_km": null }]
}
```

Price defaults to zero and accepts up to two decimal places; quantity defaults
to one. Status defaults to `available` and may also be `hidden`. A title (up to
30 Unicode code points), description (up to 1000), existing region UUID, and at
least one unique logistics method are required. Pickup has no distance; dropoff
and delivery require a positive, finite `max_distance_km`.
The server assigns the publisher, UUID, and timestamps and saves the listing and
logistics in one transaction. Success returns `201` with the full `Listing`.
Guests receive `401`, suspended accounts `403`, invalid fields or unknown regions
`422`, and database failures `503`. Private listings are excluded from public
listing results and are readable only by their publisher. Set `LISTINGS_SOURCE=api`
when browsing saved listings; mock reads still show only demo data.

`/my-listings` shows the signed-in publisher's listings in every status using
the standard listing cards. It reads `GET /api/listings/mine?limit=20&offset=0`,
which returns the same `{items, total, limit, offset}` envelope as the public list,
ordered newest first. The API derives the publisher from the session cookie or
bearer token, requires sign-in, and disables response caching. This page always
reads saved listings from the API, including when Discover uses mock data.

`/listings/{id}/edit` reuses the publish form with saved values, a status dropdown
(Available, Hidden, Sold, Archive), and a Save button. `GET /api/listings/{id}/edit`
loads the form for the owner; `PUT /api/listings/{id}` saves all editable fields
atomically. Both require sign-in and return `404` for another publisher's item.
Saving updates `updated_at` and preserves `created_at`, so it does not republish
or move the listing to the top. The edit response includes ordered `image_ids`
for existing listing images; the update accepts these IDs mixed with new ready
upload IDs, in cover-first order. Removing an image detaches it from the listing.
Private listing detail URLs return Not Found for visitors and other users, and
redirect the publisher to the edit page. Available listings retain their public
detail page. No database migration is required.

The image flow is `POST /api/assets` → signed GCS `PUT` →
`POST /api/assets/{id}/complete` → `POST /api/listings` with ordered `image_ids`.
Completion is blocking: it returns `200` with `{id, status: "ready", url}` after
processing, or an error. There is no status polling endpoint. Retrying completion
of a ready asset returns the same result without processing it again. The browser
keeps successful uploads, retries failures individually, and uploads at most two
images concurrently. Up to five ready images can be attached; the first is the cover.
See [GCS image setup](doc/local-dev.md#gcs-image-uploads) for credentials and CORS.

`GET /api/regions?input=Boston` returns a JSON array of up to 20 matching
regions. Digits-only input (including partial ZIPs such as `021`) matches postal
codes and returns ZIP-specific regions. Text input matches city or state
name/code, case-insensitively, and returns only city-level regions with
`postal_code: null`. Each result includes `id`, `label`, `city`, `state_code`,
and `postal_code`. Text matches rank by city, then state. Within the matching
field, earlier substring positions come first, followed by case-insensitive
lexical order of city, state code, postal code, and ID. Comparing fields separately keeps
`New York` before `New York Mills`. A state match uses the earlier position in
its name or code.
`input` is required; blank input or no matches returns `[]`. The backend route
is `/regions`; Caddy supplies the `/api` prefix.

The publish form offers linked City / State and optional Postal code fields.
Either can be selected first: a ZIP fills the city/state, and a selected city
limits ZIP suggestions. Optional `city` and `state_code` query parameters filter
region searches by exact location before ranking and limiting results. Clearing
the postal field keeps the city; editing the city clears the postal selection.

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
make typecheck   # Check web TypeScript types
make check       # Check formatting, lint, TypeScript types, and all unit tests
make deploy-test # Test deployment scripts without contacting GitHub or Docker
```

GitHub Actions runs web, backend, and deployment checks on pushes and pull
requests. See the
[local development guide](doc/local-dev.md#formatting-and-unit-tests) for
individual commands and test conventions.

## Guides

- [Local development](doc/local-dev.md): configuration, hot reload, commands, and troubleshooting.
- [GCE deployment](doc/gce.md): VM setup, secrets, HTTPS, deployment pipeline, and operations.
