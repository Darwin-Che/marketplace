# Listing seed fixtures

Each JSON file contains one listing. The six sender folders match the user
fixture filenames in `../users/`, with six listings per sender (36 total).
These are database seed inputs. After import, listing endpoints read the
resulting PostgreSQL rows and their related images and logistics.

- `id` is a stable UUIDv4, generated once for the fixture. Keep it when editing
  a listing; the filename is for organization.
- `publisher_id` references the UUID in the corresponding user fixture.
- `region` identifies an existing seeded region by `state_code`, `city`, and
  text `postal_code`. A null postal code selects the city-only region.
- `images` contains URL/position objects for `listing_images`; the lowest
  position provides the cover. Child IDs will be generated during import.
- `logistics` contains the listing's methods and distances. Pickup has no
  distance; dropoff and delivery use positive distances in kilometers.
- `created_at` and `updated_at` are explicit UTC timestamps so the fixtures
  retain a consistent chronological order when reimported.

All 36 listings are available. The set includes free and paid items, different
quantities, and single or multiple logistics methods. Each sender's sixth
listing uses a city-only region; the other five use a ZIP-specific region.
The images reuse the existing API mock's image URLs.

Import regions and users before importing listings and their child records:

```sh
make db-seed-region
make db-seed-users
make db-seed-listings
```

`make db-seed` runs all three steps in order. The listing importer recursively
reads JSON files from this directory. It matches listings by ID, images by
position, and logistics by method. Reruns update fixture-owned content and
remove child rows omitted from an imported listing, preserving IDs for
retained child keys. Listings absent from the input are left in place.

Use `python -m seeds.listings --dry-run` inside the marketplace container to
validate these files without connecting to PostgreSQL. Database reference
checks happen during the real import. `--source` can select one JSON file or
another directory.
