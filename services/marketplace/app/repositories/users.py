"""PostgreSQL user reads and writes, and mapping to the public API response."""

import re
import secrets
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth_tokens import GoogleProfile
from app.models.seed_credential import SeedCredential
from app.models.user import User
from app.schemas.user import PublicProfile, UserProfile

USERNAME_MAX_LENGTH = 30


def user_profile(user: User) -> UserProfile:
    return UserProfile(
        id=str(user.id),
        username=user.username,
        email=user.email or "",
        name=user.display_name,
        avatar_url=user.avatar_url,
        status=user.status,
        edu_verified=user.edu_verified,
        created_at=user.created_at,
    )


def public_profile(user: User) -> PublicProfile:
    return PublicProfile(
        id=str(user.id),
        username=user.username,
        name=user.display_name,
        avatar_url=user.avatar_url,
        edu_verified=user.edu_verified,
        created_at=user.created_at,
    )


def username_base(email: str) -> str:
    """Turn "Alice.Smith@nyu.edu" into "alice_smith", the style of the seed users."""
    local_part = email.split("@")[0].lower()
    base = re.sub(r"[^a-z0-9]+", "_", local_part).strip("_")
    return (base or "user")[:USERNAME_MAX_LENGTH]


async def unused_username(session: AsyncSession, email: str) -> str:
    """Pick a username nobody has: the base, or the base with _2, _3, ... added."""
    base = username_base(email)
    taken = set(
        (
            await session.scalars(
                select(User.username).where(
                    User.username.startswith(base, autoescape=True)
                )
            )
        ).all()
    )
    if base not in taken:
        return base
    number = 2
    while f"{base}_{number}" in taken:
        number += 1
    return f"{base}_{number}"


async def sign_in_user(
    session: AsyncSession, profile: GoogleProfile
) -> tuple[User, bool]:
    """Find or create the user for a verified Google profile.

    Returns (user, is_new_user). The first sign-in is the sign-up.
    """
    user = await session.scalar(select(User).where(User.google_sub == profile.sub))
    is_new_user = user is None
    if user is None:
        # Two first sign-ins racing for one username fail on the unique
        # constraint; the request answers 503 and the user tries again.
        username = await unused_username(session, profile.email)
        user = User(google_sub=profile.sub, username=username)
        session.add(user)

    # Keep the profile in sync with the Google account.
    user.email = profile.email
    user.name = profile.name
    user.avatar_url = profile.picture
    user.last_login_at = func.now()
    # Google has already verified the email, so a school address earns the
    # student badge without a separate verification code.
    if profile.email.endswith(".edu"):
        user.edu_verified = True

    await session.flush()
    # Load values the database filled in, such as status and created_at.
    await session.refresh(user)
    await session.commit()
    return user, is_new_user


async def find_user(session: AsyncSession, user_id: UUID) -> User | None:
    return await session.get(User, user_id)


async def find_seed_user(
    session: AsyncSession, username: str, passcode: str
) -> User | None:
    """Authenticate only accounts explicitly provisioned by the user seeder."""
    row = (
        await session.execute(
            select(User, SeedCredential.passcode)
            .join(SeedCredential, SeedCredential.user_id == User.id)
            .where(User.username == username)
        )
    ).one_or_none()
    if row is None:
        return None
    user, expected = row
    if not secrets.compare_digest(passcode.encode(), expected.encode()):
        return None
    return user
