# Sign-in guide

How sign-in works, and how to use it from the backend, the web app and
Android. To try it locally, see "Sign-in" in
[the local development guide](local-dev.md).

## How it works

1. The client shows Google's sign-in and receives a Google **ID token**.
2. The client sends it to `POST /api/auth/google`.
3. The backend checks the token with Google's public keys (signature,
   audience, issuer, expiry, verified email), then finds or creates the user.
   The first sign-in is the sign-up.
4. The backend answers with our own session token, a JWT signed with
   `AUTH_JWT_SECRET`, valid for 7 days:
   - as an httpOnly `mp_session` cookie, for web pages;
   - as `access_token` in the JSON body, for Android and other API clients.

The backend never stores passwords and never trusts an email sent by the
client: the identity always comes from a verified Google token.

## Backend: protect a route

Add the `CurrentUser` dependency. It accepts the cookie or a Bearer token,
answers 401 when nobody is signed in and 403 when the account is banned.

```python
from app.api.auth import CurrentUser
from app.api.dependencies import Session


@router.post("")
async def publish_listing(
    body: PublishRequest, user: CurrentUser, session: Session
) -> Listing:
    # user is the ORM row: user.id (a UUID) is the publisher, and
    # user.username, user.email and user.status are there too.
    ...
```

`CurrentUser` reads the user with the request's own database session, so the
route and the sign-in check share one session. In tests, subclass
`SignInTestCase` from `tests/fakes.py`: it starts the app without PostgreSQL
and replaces the user repository with an in-memory one. See
`tests/test_report_routes.py` for a route that needs sign-in.

## Web: who is signed in

Browser code calls `/api` on the same origin, so the cookie travels by itself.

```tsx
"use client";
import { goToSignIn, useCurrentUser } from "@/lib/auth/use-current-user";

const state = useCurrentUser(); // "loading" | "guest" | "signed-in" (+ user)
if (state.status === "guest") goToSignIn(); // comes back to this page afterwards
```

JavaScript cannot read the session cookie, which protects it from scripts
injected into a page. Next.js server code that calls the backend for a
signed-in user must forward the request's `mp_session` cookie value as
`Authorization: Bearer <value>`.

## Android: Bearer token

1. Get a Google ID token with Credential Manager, using the **web** OAuth
   client ID as the server client ID.
2. `POST /api/auth/google` with `{"id_token": "<token>"}`.
3. Store `access_token` from the response securely, and send it on every
   request: `Authorization: Bearer <access_token>`.
4. On HTTP 401, sign in again. To sign out, delete the stored token.

## Endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /api/auth/config` | Which sign-in options this server offers |
| `POST /api/auth/google` | Exchange a Google ID token for a session |
| `POST /api/auth/logout` | Clear the session cookie |
| `GET /api/users/me` | The signed-in user's own profile, including email |
| `GET /api/users/{id}` | Anyone's public profile, without email |
| `POST /api/auth/dev-login` | Local development only; off unless `AUTH_DEV_LOGIN=true` |

## Configuration

| Variable | Meaning |
| --- | --- |
| `AUTH_JWT_SECRET` | Signs session tokens. At least 32 random characters. Keep it secret. |
| `GOOGLE_CLIENT_ID` | Web OAuth client ID from Google Cloud. Public. |
| `AUTH_SESSION_DAYS` | Session length in days. Default 7. |
| `AUTH_COOKIE_SECURE` | Send the cookie over HTTPS only. Default true; local Compose sets false. |
| `AUTH_DEV_LOGIN` | Turns on the development sign-in. Default false. Never enable remotely. |

Without `AUTH_JWT_SECRET` or `GOOGLE_CLIENT_ID`, Google sign-in answers
HTTP 503 and the rest of the site keeps working.

## Not built yet

- `.edu` verification by emailed code. Today a Google account with a `.edu`
  address gets the verified-student badge automatically.
- Revoking a single session before it expires. Banning an account takes
  effect immediately, because every request loads the user.
