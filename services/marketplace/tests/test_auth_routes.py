from dataclasses import replace
from uuid import uuid4

from fastapi.testclient import TestClient

from app import main as api
from app.auth_tokens import (
    SESSION_COOKIE,
    GoogleUnavailableError,
    issue_session_token,
)
from fakes import GOOD_TOKEN, SignInTestCase


class AuthRouteTests(SignInTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.enterContext(TestClient(api.app))

    def sign_in(self):
        return self.client.post("/auth/google", json={"id_token": GOOD_TOKEN})

    def test_config_reports_sign_in_options(self):
        response = self.client.get("/auth/config")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"google_client_id": "test-client", "dev_login_enabled": False},
        )

    def test_first_google_sign_in_creates_user_and_sets_cookie(self):
        response = self.sign_in()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["is_new_user"])
        self.assertEqual(body["token_type"], "bearer")
        self.assertEqual(body["expires_in"], 7 * 24 * 60 * 60)
        self.assertEqual(body["user"]["email"], "student@nyu.edu")
        self.assertEqual(body["user"]["username"], "student")
        self.assertEqual(body["user"]["status"], "active")
        self.assertTrue(body["user"]["edu_verified"])

        cookie = response.headers["set-cookie"]
        self.assertIn(f"{SESSION_COOKIE}=", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        self.assertIn("Path=/", cookie)

    def test_second_sign_in_finds_the_same_user(self):
        first = self.sign_in().json()
        second = self.sign_in().json()
        self.assertFalse(second["is_new_user"])
        self.assertEqual(first["user"]["id"], second["user"]["id"])
        self.assertEqual(len(self.users.users), 1)

    def test_me_accepts_the_session_cookie(self):
        self.sign_in()
        response = self.client.get("/users/me")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Test Student")

    def test_me_accepts_a_bearer_token(self):
        token = self.sign_in().json()["access_token"]
        self.client.cookies.clear()
        response = self.client.get(
            "/users/me", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "student@nyu.edu")

    def test_me_requires_sign_in(self):
        response = self.client.get("/users/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_me_rejects_invalid_and_unknown_tokens(self):
        unknown_user = issue_session_token(str(uuid4()), self.settings)
        not_a_uuid = issue_session_token("user-1", self.settings)
        for token in ("not-a-jwt", unknown_user, not_a_uuid):
            with self.subTest(token=token):
                response = self.client.get(
                    "/users/me", headers={"Authorization": f"Bearer {token}"}
                )
                self.assertEqual(response.status_code, 401)

    def test_bad_google_token_is_rejected_without_cookie(self):
        response = self.client.post("/auth/google", json={"id_token": "forged"})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.users.users, {})

    def test_empty_google_token_fails_validation(self):
        response = self.client.post("/auth/google", json={"id_token": ""})
        self.assertEqual(response.status_code, 422)

    def test_google_outage_returns_503(self):
        self.verifier.error = GoogleUnavailableError("down")
        self.assertEqual(self.sign_in().status_code, 503)

    def test_missing_secret_returns_503(self):
        self.settings = replace(self.settings, jwt_secret=None)
        self.assertEqual(self.sign_in().status_code, 503)
        self.assertEqual(self.users.users, {})

    def test_banned_user_cannot_sign_in_or_use_old_session(self):
        user_id = self.sign_in().json()["user"]["id"]
        self.users.ban(user_id)
        self.assertEqual(self.client.get("/users/me").status_code, 403)

        self.client.cookies.clear()
        response = self.sign_in()
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("set-cookie", response.headers)

    def test_logout_clears_the_cookie(self):
        self.sign_in()
        response = self.client.post("/auth/logout")
        self.assertEqual(response.status_code, 204)
        cookie = response.headers["set-cookie"]
        self.assertIn(f"{SESSION_COOKIE}=", cookie)
        self.assertIn("Max-Age=0", cookie)
        self.assertEqual(self.client.get("/users/me").status_code, 401)

    def test_dev_login_is_off_by_default(self):
        response = self.client.post("/auth/dev-login", json={"email": "a@b.edu"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.users.users, {})

    def test_dev_login_signs_in_when_enabled(self):
        self.settings = replace(self.settings, dev_login_enabled=True)
        response = self.client.post(
            "/auth/dev-login", json={"email": "Alice.Smith@Example.edu"}
        )
        self.assertEqual(response.status_code, 200)
        user = response.json()["user"]
        self.assertEqual(user["email"], "alice.smith@example.edu")
        self.assertEqual(user["name"], "alice.smith")
        self.assertEqual(user["username"], "alice_smith")
        self.assertEqual(self.client.get("/users/me").status_code, 200)

    def test_dev_login_rejects_bad_email(self):
        self.settings = replace(self.settings, dev_login_enabled=True)
        response = self.client.post("/auth/dev-login", json={"email": "nope"})
        self.assertEqual(response.status_code, 422)
