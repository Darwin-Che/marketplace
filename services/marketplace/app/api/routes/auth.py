"""Sign-in endpoints: Google sign-in, local dev sign-in, sign-out, current user."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func

from app.api.auth import (
    CurrentUser,
    Settings,
    account_suspended,
    get_google_verifier,
    not_configured,
    unauthorized,
)
from app.api.dependencies import Session
from app.auth_tokens import (
    SESSION_COOKIE,
    AuthConfigurationError,
    AuthSettings,
    GoogleProfile,
    GoogleTokenVerifier,
    GoogleUnavailableError,
    InvalidTokenError,
    issue_session_token,
)
from app.models.user import User
from app.repositories.users import find_seed_user, sign_in_user, user_profile
from app.schemas.user import (
    AuthConfig,
    DevSignInRequest,
    GoogleSignInRequest,
    SeedSignInRequest,
    SignInResponse,
    UserProfile,
)

router = APIRouter()


async def start_session(
    profile: GoogleProfile,
    response: Response,
    settings: AuthSettings,
    session: Session,
) -> SignInResponse:
    """Find or create the user, then set the session cookie."""
    try:
        settings.require_secret()
    except AuthConfigurationError as error:
        raise not_configured(error) from error

    user, is_new_user = await sign_in_user(session, profile)
    return session_response(user, response, settings, is_new_user=is_new_user)


def session_response(
    user: User,
    response: Response,
    settings: AuthSettings,
    *,
    is_new_user: bool = False,
) -> SignInResponse:
    if user.status == "banned":
        raise account_suspended()

    try:
        token = issue_session_token(str(user.id), settings)
    except AuthConfigurationError as error:
        raise not_configured(error) from error
    max_age = int(settings.session_ttl.total_seconds())
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return SignInResponse(
        user=user_profile(user),
        access_token=token,
        expires_in=max_age,
        is_new_user=is_new_user,
    )


@router.get("/auth/config", response_model=AuthConfig, tags=["auth"])
async def get_auth_config(settings: Settings) -> AuthConfig:
    """Tell the sign-in page which sign-in options this server offers."""
    return AuthConfig(
        google_client_id=settings.google_client_id,
        dev_login_enabled=settings.dev_login_enabled,
        seed_login_enabled=settings.seed_login_enabled,
    )


@router.post(
    "/auth/google",
    response_model=SignInResponse,
    tags=["auth"],
    responses={
        401: {"description": "Google ID token is invalid"},
        403: {"description": "Account suspended"},
        503: {"description": "Sign-in not configured or Google unreachable"},
    },
)
async def sign_in_with_google(
    body: GoogleSignInRequest,
    response: Response,
    settings: Settings,
    session: Session,
    verifier: Annotated[GoogleTokenVerifier, Depends(get_google_verifier)],
) -> SignInResponse:
    """Verify Google's ID token, find or create the user, and start a session."""
    try:
        # The check may download Google's public keys, so keep it off the event loop.
        profile = await run_in_threadpool(verifier.verify, body.id_token)
    except AuthConfigurationError as error:
        raise not_configured(error) from error
    except GoogleUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not reach Google. Please try again.",
        ) from error
    except InvalidTokenError as error:
        raise unauthorized("Google sign-in failed. Please try again.") from error

    return await start_session(profile, response, settings, session)


@router.post(
    "/auth/dev-login",
    response_model=SignInResponse,
    tags=["auth"],
    responses={404: {"description": "Dev sign-in is turned off"}},
)
async def sign_in_for_local_development(
    body: DevSignInRequest,
    response: Response,
    settings: Settings,
    session: Session,
) -> SignInResponse:
    """Local development only: sign in as any email without Google."""
    if not settings.dev_login_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)

    email = body.email.lower()
    profile = GoogleProfile(
        sub=f"dev:{email}",
        email=email,
        name=body.name or email.split("@")[0],
        picture=None,
    )
    return await start_session(profile, response, settings, session)


@router.post(
    "/auth/seed-login",
    response_model=SignInResponse,
    tags=["auth"],
    responses={
        401: {"description": "Invalid username or passcode"},
        403: {"description": "Account suspended"},
        404: {"description": "Seed sign-in is turned off"},
        503: {"description": "Sign-in not configured"},
    },
)
async def sign_in_as_seed_user(
    body: SeedSignInRequest,
    response: Response,
    settings: Settings,
    session: Session,
) -> SignInResponse:
    """Sign into an existing seeded account without creating or linking users."""
    if not settings.seed_login_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    user = await find_seed_user(session, body.username, body.passcode)
    if user is None:
        raise unauthorized("Invalid username or passcode")
    result = session_response(user, response, settings)
    user.last_login_at = func.now()
    await session.commit()
    return result


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"])
async def sign_out(response: Response, settings: Settings) -> None:
    """Clear the session cookie. Bearer-token clients just discard their token."""
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.get(
    "/users/me",
    response_model=UserProfile,
    tags=["users"],
    responses={401: {"description": "Not signed in"}},
)
async def get_my_profile(user: CurrentUser) -> UserProfile:
    """Return the signed-in user's own profile."""
    return user_profile(user)
