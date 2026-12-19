"""Who is calling: sign-in settings and the signed-in user for a request.

Clients prove who they are in one of two ways:
- Web browsers: the httpOnly session cookie set by POST /auth/google.
- Android and other API clients: "Authorization: Bearer <access_token>".
A route that needs sign-in adds a `user: CurrentUser` parameter.
"""

from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.dependencies import Session
from app.auth_tokens import (
    SESSION_COOKIE,
    AuthConfigurationError,
    AuthSettings,
    GoogleTokenVerifier,
    InvalidTokenError,
    read_session_token,
)
from app.models.user import User
from app.repositories.users import find_user

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache
def get_auth_settings() -> AuthSettings:
    return AuthSettings.from_env()


Settings = Annotated[AuthSettings, Depends(get_auth_settings)]


def get_google_verifier(settings: Settings) -> GoogleTokenVerifier:
    return GoogleTokenVerifier(settings.google_client_id)


def not_configured(error: AuthConfigurationError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Sign-in is not configured on this server: {error}",
    )


def unauthorized(detail: str = "Not signed in") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def account_suspended() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="This account has been suspended.",
    )


async def current_user(
    settings: Settings,
    session: Session,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ] = None,
    session_cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    """Return the signed-in user, or reply 401 (not signed in) / 403 (banned)."""
    token = credentials.credentials if credentials else session_cookie
    if not token:
        raise unauthorized()

    try:
        user_id = UUID(read_session_token(token, settings))
    except AuthConfigurationError as error:
        raise not_configured(error) from error
    except (InvalidTokenError, ValueError) as error:
        detail = "Session expired or invalid. Please sign in again."
        raise unauthorized(detail) from error

    # Reading the user on every request makes a ban take effect at once.
    user = await find_user(session, user_id)
    if user is None:
        raise unauthorized()
    if user.status == "banned":
        raise account_suspended()
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def optional_current_user(
    settings: Settings,
    session: Session,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ] = None,
    session_cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User | None:
    if not credentials and not session_cookie:
        return None
    try:
        return await current_user(settings, session, credentials, session_cookie)
    except HTTPException as error:
        if error.status_code == 401:
            return None
        raise


OptionalUser = Annotated[User | None, Depends(optional_current_user)]
