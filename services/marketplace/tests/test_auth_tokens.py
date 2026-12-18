import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth_tokens import (
    AuthConfigurationError,
    AuthSettings,
    GoogleTokenVerifier,
    GoogleUnavailableError,
    InvalidTokenError,
    issue_session_token,
    read_session_token,
)

SECRET = "test-only-secret-that-is-long-enough-123"
CLIENT_ID = "test-client.apps.googleusercontent.com"


def settings(**overrides) -> AuthSettings:
    values = {"jwt_secret": SECRET, "google_client_id": CLIENT_ID}
    return AuthSettings(**(values | overrides))


class AuthSettingsTests(unittest.TestCase):
    def test_reads_environment_with_safe_defaults(self):
        with patch.dict(os.environ, {}, clear=True):
            config = AuthSettings.from_env()
        self.assertIsNone(config.jwt_secret)
        self.assertIsNone(config.google_client_id)
        self.assertEqual(config.session_ttl, timedelta(days=7))
        self.assertTrue(config.cookie_secure)
        self.assertFalse(config.dev_login_enabled)
        self.assertFalse(config.seed_login_enabled)

    def test_reads_local_development_values(self):
        env = {
            "AUTH_JWT_SECRET": SECRET,
            "GOOGLE_CLIENT_ID": CLIENT_ID,
            "AUTH_SESSION_DAYS": "3",
            "AUTH_COOKIE_SECURE": "false",
            "AUTH_DEV_LOGIN": "true",
            "AUTH_SEED_LOGIN": "true",
        }
        with patch.dict(os.environ, env, clear=True):
            config = AuthSettings.from_env()
        self.assertEqual(config.jwt_secret, SECRET)
        self.assertEqual(config.google_client_id, CLIENT_ID)
        self.assertEqual(config.session_ttl, timedelta(days=3))
        self.assertFalse(config.cookie_secure)
        self.assertTrue(config.dev_login_enabled)
        self.assertTrue(config.seed_login_enabled)

    def test_invalid_session_days_are_rejected(self):
        for days in ("abc", "0", "-1"):
            with (
                self.subTest(days=days),
                patch.dict(os.environ, {"AUTH_SESSION_DAYS": days}, clear=True),
            ):
                with self.assertRaisesRegex(ValueError, "AUTH_SESSION_DAYS"):
                    AuthSettings.from_env()

    def test_missing_or_short_secret_cannot_sign(self):
        for secret in (None, "", "too-short"):
            with self.subTest(secret=secret):
                with self.assertRaises(AuthConfigurationError):
                    issue_session_token("user-1", settings(jwt_secret=secret))


class SessionTokenTests(unittest.TestCase):
    def test_round_trip_returns_user_id(self):
        token = issue_session_token("user-1", settings())
        self.assertEqual(read_session_token(token, settings()), "user-1")

    def test_expired_token_is_rejected(self):
        issued = datetime.now(timezone.utc) - timedelta(days=8)
        token = issue_session_token("user-1", settings(), now=issued)
        with self.assertRaises(InvalidTokenError):
            read_session_token(token, settings())

    def test_token_signed_with_another_secret_is_rejected(self):
        other = settings(jwt_secret="another-test-only-secret-long-enough-456")
        token = issue_session_token("user-1", other)
        with self.assertRaises(InvalidTokenError):
            read_session_token(token, settings())

    def test_garbage_and_unsigned_tokens_are_rejected(self):
        unsigned = jwt.encode(
            {"sub": "user-1", "iss": "marketplace", "iat": 0, "exp": 9999999999},
            None,
            algorithm="none",
        )
        for token in ("not-a-jwt", unsigned):
            with self.subTest(token=token):
                with self.assertRaises(InvalidTokenError):
                    read_session_token(token, settings())


class GoogleTokenVerifierTests(unittest.TestCase):
    """Sign fake Google ID tokens with a local key instead of calling Google."""

    @classmethod
    def setUpClass(cls):
        cls.google_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def make_token(self, key=None, **overrides) -> str:
        now = datetime.now(timezone.utc)
        claims = {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "sub": "google-123",
            "email": "Student@NYU.edu",
            "email_verified": True,
            "name": "Test Student",
            "picture": "https://example.com/avatar.png",
            "iat": now,
            "exp": now + timedelta(hours=1),
        } | overrides
        return jwt.encode(claims, key or self.google_key, algorithm="RS256")

    def verifier(self, client_id=CLIENT_ID) -> GoogleTokenVerifier:
        public_key = self.google_key.public_key()
        return GoogleTokenVerifier(client_id, signing_key_for=lambda _: public_key)

    def test_valid_token_returns_profile(self):
        profile = self.verifier().verify(self.make_token())
        self.assertEqual(profile.sub, "google-123")
        self.assertEqual(profile.email, "student@nyu.edu")
        self.assertEqual(profile.name, "Test Student")
        self.assertEqual(profile.picture, "https://example.com/avatar.png")

    def test_short_issuer_form_is_accepted(self):
        token = self.make_token(iss="accounts.google.com")
        self.assertEqual(self.verifier().verify(token).sub, "google-123")

    def test_missing_name_falls_back_to_email_prefix(self):
        token = self.make_token(name=None, picture=None)
        profile = self.verifier().verify(token)
        self.assertEqual(profile.name, "student")
        self.assertIsNone(profile.picture)

    def test_rejected_tokens(self):
        hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
        cases = {
            "wrong audience": self.make_token(aud="someone-else"),
            "wrong issuer": self.make_token(iss="https://evil.example"),
            "expired": self.make_token(exp=hour_ago),
            "unverified email": self.make_token(email_verified=False),
            "no email": self.make_token(email=None),
            "wrong signing key": self.make_token(key=self.other_key),
        }
        for name, token in cases.items():
            with self.subTest(name), self.assertRaises(InvalidTokenError):
                self.verifier().verify(token)

    def test_missing_client_id_is_a_configuration_error(self):
        with self.assertRaises(AuthConfigurationError):
            self.verifier(client_id=None).verify(self.make_token())

    def test_google_outage_is_reported_separately(self):
        def unreachable(_token):
            raise jwt.PyJWKClientConnectionError("network down")

        verifier = GoogleTokenVerifier(CLIENT_ID, signing_key_for=unreachable)
        with self.assertRaises(GoogleUnavailableError):
            verifier.verify(self.make_token())
