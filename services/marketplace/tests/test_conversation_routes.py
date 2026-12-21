from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app import main as api
from app.api.routes import conversations as routes
from fakes import GOOD_TOKEN, SignInTestCase, example_listing


class ConversationRouteTests(SignInTestCase):
    def setUp(self):
        super().setUp()
        self.listing = example_listing()
        self.find = self.enterContext(
            patch.object(routes, "find_available_listing", new_callable=AsyncMock)
        )
        self.find.return_value = self.listing
        self.create = self.enterContext(
            patch.object(routes, "create_conversation", new_callable=AsyncMock)
        )
        self.conversation_id = uuid4()
        self.create.return_value = (self.conversation_id, True)
        self.client = self.enterContext(TestClient(api.app))

    def sign_in(self):
        response = self.client.post("/auth/google", json={"id_token": GOOD_TOKEN})
        return UUID(response.json()["user"]["id"])

    def post(self):
        return self.client.post("/conversations", json={"listing_id": self.listing.id})

    def test_guest_cannot_create(self):
        self.assertEqual(self.post().status_code, 401)
        self.create.assert_not_awaited()

    def test_seller_is_derived_from_listing(self):
        buyer = self.sign_in()
        response = self.post()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": str(self.conversation_id),
                "seller_id": self.listing.publisher.id,
                "created": True,
            },
        )
        self.create.assert_awaited_once_with(
            self.session,
            buyer,
            UUID(self.listing.publisher.id),
            listing_context={
                "id": self.listing.id,
                "title": self.listing.title,
                "cover_image": self.listing.cover_image,
                "price": self.listing.price,
            },
        )

    def test_existing_conversation_returns_200(self):
        self.sign_in()
        self.create.return_value = (self.conversation_id, False)
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["created"])

    def test_listing_required_and_arbitrary_recipient_rejected(self):
        self.sign_in()
        for body in (
            {},
            {"listing_id": "invalid"},
            {"seller_id": str(uuid4())},
            {"listing_id": self.listing.id, "seller_id": str(uuid4())},
        ):
            with self.subTest(body=body):
                self.assertEqual(
                    self.client.post("/conversations", json=body).status_code, 422
                )
        self.create.assert_not_awaited()

    def test_unavailable_listing_rejected(self):
        self.sign_in()
        self.find.return_value = None
        self.assertEqual(self.post().status_code, 404)
        self.create.assert_not_awaited()

    def test_self_chat_rejected(self):
        buyer = self.sign_in()
        self.find.return_value = example_listing(publisher_id=buyer)
        self.assertEqual(self.post().status_code, 400)
        self.create.assert_not_awaited()
