from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app import main as api
from app.api.routes import users as user_routes
from app.models.user import User
from app.schemas.listing import ListingsResponse
from fakes import GOOD_TOKEN, SignInTestCase


class UserRouteTests(SignInTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(user_routes, "find_user", self.users.find_user))
        self.list_query = self.enterContext(
            patch.object(
                user_routes,
                "list_available_listings_by_publisher",
                new_callable=AsyncMock,
            )
        )
        self.list_query.return_value = ListingsResponse(
            items=[], total=0, limit=20, offset=0
        )
        self.client = self.enterContext(TestClient(api.app))

    def sign_in(self) -> str:
        response = self.client.post("/auth/google", json={"id_token": GOOD_TOKEN})
        return response.json()["user"]["id"]

    def test_public_profile_needs_no_sign_in_and_hides_email(self):
        user_id = self.sign_in()
        self.client.cookies.clear()
        response = self.client.get(f"/users/{user_id}")
        self.assertEqual(response.status_code, 200)
        profile = response.json()
        self.assertEqual(
            set(profile),
            {
                "id",
                "username",
                "name",
                "avatar_url",
                "edu_verified",
                "created_at",
                "rating_average",
                "rating_count",
            },
        )
        self.assertEqual(profile["name"], "Test Student")
        self.assertEqual(profile["username"], "student")
        self.assertTrue(profile["edu_verified"])
        self.assertIsNone(profile["rating_average"])
        self.assertEqual(profile["rating_count"], 0)
        self.assertNotIn("student@nyu.edu", response.text)

    def test_me_still_returns_the_private_profile(self):
        self.sign_in()
        response = self.client.get("/users/me")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "student@nyu.edu")

    def test_seeded_user_without_a_name_shows_the_username(self):
        seeded = User(
            id=uuid4(),
            username="emma_wilson",
            status="active",
            edu_verified=False,
            created_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        )
        self.users.users[seeded.id] = seeded
        profile = self.client.get(f"/users/{seeded.id}").json()
        self.assertEqual(profile["name"], "emma_wilson")
        self.assertIsNone(profile["avatar_url"])
        self.assertFalse(profile["edu_verified"])

    def test_missing_banned_and_malformed_users_are_not_found(self):
        user_id = self.sign_in()
        self.users.ban(user_id)
        for target in (user_id, str(uuid4()), "does-not-exist"):
            with self.subTest(target=target):
                self.assertEqual(self.client.get(f"/users/{target}").status_code, 404)
                response = self.client.get(f"/users/{target}/listings")
                self.assertEqual(response.status_code, 404)
        self.list_query.assert_not_awaited()

    def test_user_listings_pass_the_user_and_pagination_to_the_repository(self):
        user_id = self.sign_in()
        response = self.client.get(f"/users/{user_id}/listings")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"items": [], "total": 0, "limit": 20, "offset": 0}
        )
        self.list_query.assert_awaited_with(self.session, UUID(user_id), 20, 0)

        self.client.get(f"/users/{user_id}/listings", params={"limit": 2, "offset": 4})
        self.list_query.assert_awaited_with(self.session, UUID(user_id), 2, 4)

    def test_invalid_pagination_never_queries_the_database(self):
        user_id = self.sign_in()
        for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
            with self.subTest(params=params):
                response = self.client.get(f"/users/{user_id}/listings", params=params)
                self.assertEqual(response.status_code, 422)
        self.list_query.assert_not_awaited()
