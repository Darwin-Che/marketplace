"""Sign-in building blocks: settings, session tokens, and Google ID token checks.

This module has no FastAPI or database imports, so it is easy to unit test.
"""

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import jwt

SESSION_COOKIE = "mp_session"
SESSION_ISSUER = "marketplace"
SESSION_ALGORITHM = "HS256"
MIN_SECRET_LENGTH = 32

GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


class AuthConfigurationError(RuntimeError):
    """Sign-in is not configured on this server."""


class InvalidTokenError(ValueError):
    """A session token or Google ID token was rejected."""


class GoogleUnavailableError(RuntimeError):
    """Google's public signing keys could not be downloaded."""


def _env_flag(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class AuthSettings:
    jwt_secret: str | None
    google_client_id: str | None
    session_ttl: timedelta = timedelta(days=7)
    cookie_secure: bool = True
    dev_login_enabled: bool = False
    seed_login_enabled: bool = False

    @classmethod
    def from_env(cls) -> "AuthSettings":
        try:
            days = int(os.environ.get("AUTH_SESSION_DAYS", "7"))
        except ValueError:
            raise ValueError("AUTH_SESSION_DAYS must be a whole number.") from None
        if days < 1:
            raise ValueError("AUTH_SESSION_DAYS must be at least 1.")

        return cls(
            jwt_secret=os.environ.get("AUTH_JWT_SECRET") or None,
            google_client_id=os.environ.get("GOOGLE_CLIENT_ID") or None,
            session_ttl=timedelta(days=days),
            cookie_secure=_env_flag("AUTH_COOKIE_SECURE", default=True),
            dev_login_enabled=_env_flag("AUTH_DEV_LOGIN", default=False),
            seed_login_enabled=_env_flag("AUTH_SEED_LOGIN", default=False),
        )

    def require_secret(self) -> str:
        """Return the signing secret, or explain why sessions cannot be used."""
        if not self.jwt_secret:
            raise AuthConfigurationError("AUTH_JWT_SECRET is not set.")
        if len(self.jwt_secret) < MIN_SECRET_LENGTH:
            raise AuthConfigurationError(
                f"AUTH_JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters."
            )
        return self.jwt_secret


def issue_session_token(
    user_id: str, settings: AuthSettings, now: datetime | None = None
) -> str:
    """Create our own signed session token (JWT) for a signed-in user."""
    issued_at = now or datetime.now(timezone.utc)
    claims = {
        "sub": user_id,
        "iss": SESSION_ISSUER,
        "iat": issued_at,
        "exp": issued_at + settings.session_ttl,
    }
    return jwt.encode(claims, settings.require_secret(), algorithm=SESSION_ALGORITHM)


def read_session_token(token: str, settings: AuthSettings) -> str:
    """Check a session token and return the user ID inside it."""
    secret = settings.require_secret()
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[SESSION_ALGORITHM],
            issuer=SESSION_ISSUER,
            options={"require": ["sub", "iss", "iat", "exp"]},
        )
    except jwt.PyJWTError as error:
        raise InvalidTokenError("Session token is invalid or expired.") from error
    return claims["sub"]


@dataclass(frozen=True)
class GoogleProfile:
    sub: str
    email: str
    name: str
    picture: str | None


_jwks_client: jwt.PyJWKClient | None = None


def _google_key_from_jwks(token: str) -> Any:
    """Find the Google public key that signed this token."""
    # One shared client caches Google's rotating public keys between requests.
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(GOOGLE_CERTS_URL, cache_keys=True)
    return _jwks_client.get_signing_key_from_jwt(token).key


class GoogleTokenVerifier:
    """Verify the ID token that Google gives the browser after sign-in."""

    def __init__(
        self,
        client_id: str | None,
        signing_key_for: Callable[[str], Any] = _google_key_from_jwks,
    ):
        self.client_id = client_id
        self._signing_key_for = signing_key_for

    def verify(self, id_token: str) -> GoogleProfile:
        if not self.client_id:
            raise AuthConfigurationError("GOOGLE_CLIENT_ID is not set.")

        try:
            key = self._signing_key_for(id_token)
        except jwt.PyJWKClientConnectionError as error:
            raise GoogleUnavailableError("Could not reach Google.") from error
        except jwt.PyJWTError as error:
            raise InvalidTokenError("Google ID token is invalid.") from error

        try:
            claims = jwt.decode(
                id_token,
                key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=GOOGLE_ISSUERS,
                leeway=30,
                options={"require": ["sub", "iss", "aud", "iat", "exp"]},
            )
        except jwt.PyJWTError as error:
            raise InvalidTokenError("Google ID token is invalid.") from error

        email = claims.get("email")
        if not email or claims.get("email_verified") is not True:
            raise InvalidTokenError("Google account email is not verified.")

        email = email.lower()
        return GoogleProfile(
            sub=claims["sub"],
            email=email,
            name=claims.get("name") or email.split("@")[0],
            picture=claims.get("picture"),
        )
