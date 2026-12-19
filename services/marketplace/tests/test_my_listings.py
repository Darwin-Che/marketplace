from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app import main as api
from app.api.routes import listings as listing_routes
from app.schemas.listing import ListingsResponse
from fakes import GOOD_TOKEN, SignInTestCase


class MyListingsTests(SignInTestCase):
    def setUp(self):
        super().setUp()
        self.query = self.enterContext(
            patch.object(
                listing_routes, "list_published_listings", new_callable=AsyncMock
            )
        )
        self.query.return_value = ListingsResponse(
            items=[], total=0, limit=20, offset=0
        )
        self.client = self.enterContext(TestClient(api.app))

    def sign_in(self):
        return self.client.post("/auth/google", json={"id_token": GOOD_TOKEN}).json()[
            "user"
        ]["id"]

    def test_requires_sign_in_and_rejects_banned_users(self):
        self.assertEqual(self.client.get("/listings/mine").status_code, 401)
        self.users.ban(self.sign_in())
        self.assertEqual(self.client.get("/listings/mine").status_code, 403)
        self.query.assert_not_awaited()

    def test_uses_session_owner_and_pagination_and_disables_caching(self):
        user_id = self.sign_in()
        response = self.client.get("/listings/mine?publisher_id=someone-else")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        self.assertEqual(
            response.json(), {"items": [], "total": 0, "limit": 20, "offset": 0}
        )
        session, publisher_id, limit, offset = self.query.call_args.args
        self.assertIs(session, self.session)
        self.assertEqual(str(publisher_id), user_id)
        self.assertEqual((limit, offset), (20, 0))
        self.client.get("/listings/mine?limit=5&offset=10")
        self.query.assert_awaited_with(self.session, publisher_id, 5, 10)

    def test_invalid_pagination_never_reaches_repository(self):
        self.sign_in()
        for query in ("limit=0", "limit=101", "limit=abc", "offset=-1", "offset=1.5"):
            with self.subTest(query=query):
                self.assertEqual(
                    self.client.get(f"/listings/mine?{query}").status_code, 422
                )
        self.query.assert_not_awaited()
