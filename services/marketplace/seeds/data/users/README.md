# User seed fixtures

Each JSON file defines a demo user's stable UUIDv4 `id` and unique `username`.
Listing fixtures reference these IDs through `publisher_id`; filenames are
only for organization. Timestamps default in PostgreSQL on initial insertion.

Run `make db-seed-users` from the repository root after building the marketplace
image and applying migrations. It imports these files in a one-off container.
Reruns match users by ID, update changed usernames, and leave unchanged rows
and timestamps alone. A username belonging to another ID is an error.
Users absent from the selected input remain in the database.

The module command is `python -m seeds.users`. Add `--dry-run` to validate
without connecting to PostgreSQL, or `--source` to select a single JSON file
or another directory of fixtures.
