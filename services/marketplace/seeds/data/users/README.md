# User seed fixtures

Each JSON file defines a demo user's stable UUIDv4 `id` and unique `username`.
Listing fixtures reference these IDs through `publisher_id`; filenames are
only for organization. Timestamps default in PostgreSQL on initial insertion.

Run `make db-seed-users` from the repository root after building the marketplace
image and applying migrations. It imports these files in a one-off container.
Reruns match users by ID, update changed usernames, and leave unchanged rows
and timestamps alone. A username belonging to another ID is an error.
Users absent from the selected input remain in the database.

Every actual user seed run also creates or replaces each selected user's
passcode in the separate `seed_credentials` table. Passcodes are six random,
lowercase ASCII letters, stored as plaintext for direct database editing.
Existing user IDs and listing ownership stay unchanged; passcodes rotate even
when the importer reports the user row as unchanged. A dry run does not rotate
passcodes. They are not printed in seed output or returned by the API.

Enable `AUTH_SEED_LOGIN=true` to show the demo account sign-in form at `/signin`.
It accepts the user's `username` and `passcode`; it does not create accounts or
require a Google identity. Local Compose enables it by default. Remote Compose
keeps it disabled unless enabled in `/etc/marketplace/remote.env`.

Print the local seeded usernames and passcodes with `make print-seed-passcode`.
You can also read or edit passcodes through your database client:

```sql
SELECT u.username, c.passcode
FROM seed_credentials c JOIN users u ON u.id = c.user_id
ORDER BY u.username;

UPDATE seed_credentials
SET passcode = 'abcdef'
WHERE user_id = (SELECT id FROM users WHERE username = 'alex_morgan');
```

The next user seed run replaces direct edits. Changing a passcode affects new
sign-ins; existing sessions remain valid. Rate limiting is not implemented yet.

The module command is `python -m seeds.users`. Add `--dry-run` to validate
without connecting to PostgreSQL, or `--source` to select a single JSON file
or another directory of fixtures.
