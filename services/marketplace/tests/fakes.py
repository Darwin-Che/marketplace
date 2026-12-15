"""In-memory stand-ins shared by the route tests, so they need no database."""

import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app import main as api
from app.api import auth as auth_dependencies
from app.api.auth import get_auth_settings, get_google_verifier
from app.api.routes import auth as auth_routes
from app.auth_tokens import AuthSettings, GoogleProfile, InvalidTokenError
from app.models.user import User
from app.repositories.users import username_base

SECRET = "test-only-secret-that-is-long-enough-123"
GOOD_TOKEN = "good-google-id-token"


def make_settings(**overrides) -> AuthSettings:
    values = {
        "jwt_secret": SECRET,
        "google_client_id": "test-client",
        "cookie_secure": False,
        "dev_login_enabled": False,
    }
    return AuthSettings(**(values | overrides))


def install_fake_database(test: unittest.TestCase) -> AsyncMock:
    """Let the app start without PostgreSQL, as tests/test_listings.py does."""
    engine = MagicMock()
    engine.dispose = AsyncMock()
    session = AsyncMock(spec=AsyncSession)
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=False)
    test.enterContext(patch.object(api, "create_database_engine", return_value=engine))
    test.enterContext(
        patch.object(
            api, "create_session_factory", return_value=MagicMock(return_value=context)
        )
    )
    return session


class FakeUsers:
    """Replaces the user repository functions with a dictionary."""

    def __init__(self):
        self.users: dict[UUID, User] = {}

    async def sign_in_user(self, session, profile: GoogleProfile) -> tuple[User, bool]:
        user = next(
            (user for user in self.users.values() if user.google_sub == profile.sub),
            None,
        )
        is_new_user = user is None
        if user is None:
            user = User(
                id=uuid4(),
                username=username_base(profile.email),
                google_sub=profile.sub,
                status="active",
                edu_verified=profile.email.endswith(".edu"),
                created_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
            )
            self.users[user.id] = user
        user.email = profile.email
        user.name = profile.name
        user.avatar_url = profile.picture
        return user, is_new_user

    async def find_user(self, session, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def ban(self, user_id: str) -> None:
        self.users[UUID(user_id)].status = "banned"


class FakeGoogleVerifier:
    def __init__(self, error: Exception | None = None):
        self.error = error

    def verify(self, id_token: str) -> GoogleProfile:
        if self.error is not None:
            raise self.error
        if id_token != GOOD_TOKEN:
            raise InvalidTokenError("bad token")
        return GoogleProfile(
            sub="google-123",
            email="student@nyu.edu",
            name="Test Student",
            picture="https://example.com/avatar.png",
        )


class SignInTestCase(unittest.TestCase):
    """Base class: the app with fake users, a fake Google and test settings."""

    def setUp(self):
        self.session = install_fake_database(self)
        self.users = FakeUsers()
        self.verifier = FakeGoogleVerifier()
        self.settings = make_settings()
        self.enterContext(
            patch.object(auth_routes, "sign_in_user", self.users.sign_in_user)
        )
        self.enterContext(
            patch.object(auth_dependencies, "find_user", self.users.find_user)
        )
        api.app.dependency_overrides[get_google_verifier] = lambda: self.verifier
        api.app.dependency_overrides[get_auth_settings] = lambda: self.settings
        self.addCleanup(api.app.dependency_overrides.clear)
