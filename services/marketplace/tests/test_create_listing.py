from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import main as api
from app.api.routes import listings as listing_routes
from app.repositories.listings import IdempotencyConflict, listing_response
from fakes import GOOD_TOKEN, SignInTestCase
from test_listings import example_listing


def listing_input(**overrides):
    return {
        "title": " A chair ",
        "description": "Good condition",
        "price": "45.25",
        "quantity": 2,
        "region_id": str(uuid4()),
        "status": "available",
        "logistics": [{"method": "pickup", "max_distance_km": None}],
    } | overrides


class CreateListingTests(SignInTestCase):
    def setUp(self):
        super().setUp()
        self.create = self.enterContext(
            patch.object(listing_routes, "create_listing", new_callable=AsyncMock)
        )
        saved = example_listing()
        saved.images = []
        self.create.return_value = listing_response(saved)
        self.key = uuid4()
        self.client = self.enterContext(
            TestClient(api.app, headers={"Idempotency-Key": str(self.key)})
        )

    def sign_in(self):
        return self.client.post("/auth/google", json={"id_token": GOOD_TOKEN}).json()

    def test_requires_sign_in_and_rejects_banned_users(self):
        self.assertEqual(
            self.client.post("/listings", json=listing_input()).status_code, 401
        )
        user_id = self.sign_in()["user"]["id"]
        self.users.ban(user_id)
        self.assertEqual(
            self.client.post("/listings", json=listing_input()).status_code, 403
        )
        self.create.assert_not_awaited()

    def test_creation_passes_validated_input_and_session_user(self):
        user_id = self.sign_in()["user"]["id"]
        response = self.client.post("/listings", json=listing_input())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["images"], [])
        self.assertEqual(response.json()["cover_image"], "")
        session, data, user, key = self.create.call_args.args
        self.assertEqual(key, self.key)
        self.assertIs(session, self.session)
        self.assertEqual(data.title, "A chair")
        self.assertEqual(data.price, Decimal("45.25"))
        self.assertEqual(str(user.id), user_id)

    def test_invalid_input_never_reaches_creation(self):
        self.sign_in()
        invalid = [
            {"title": " "},
            {"title": "a" * 31},
            {"title": "a\nb"},
            {"description": " "},
            {"description": "a" * 1001},
            {"price": "-1"},
            {"price": "1.234"},
            {"price": "10000000000"},
            {"price": "NaN"},
            {"price": "Infinity"},
            {"quantity": 0},
            {"quantity": 1.5},
            {"quantity": True},
            {"quantity": 2147483648},
            {"region_id": "missing"},
            {"status": "sold"},
            {"publisher_id": str(uuid4())},
            {"images": ["blob:local"]},
            {"logistics": []},
            {"logistics": [{"method": "pickup", "max_distance_km": 5}]},
            {"logistics": [{"method": "delivery"}]},
            {"logistics": [{"method": "delivery", "max_distance_km": 0}]},
            {"logistics": [{"method": "delivery", "max_distance_km": "Infinity"}]},
            {"logistics": [{"method": "pickup"}, {"method": "pickup"}]},
        ]
        for values in invalid:
            with self.subTest(values=values):
                self.assertEqual(
                    self.client.post(
                        "/listings", json=listing_input(**values)
                    ).status_code,
                    422,
                )
        self.create.assert_not_awaited()

    def test_unknown_region_is_a_field_error(self):
        self.sign_in()
        self.create.return_value = None
        response = self.client.post("/listings", json=listing_input())
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "region_id"])

    def test_requires_a_uuid_idempotency_header(self):
        self.sign_in()
        self.client.headers.pop("Idempotency-Key")
        for headers in ({}, {"Idempotency-Key": "invalid"}):
            response = self.client.post(
                "/listings", json=listing_input(), headers=headers
            )
            self.assertEqual(response.status_code, 422)
            self.assertEqual(
                response.json()["detail"][0]["loc"], ["header", "Idempotency-Key"]
            )
        self.create.assert_not_awaited()

    def test_reused_key_with_different_details_returns_conflict(self):
        self.sign_in()
        self.create.side_effect = IdempotencyConflict()
        response = self.client.post("/listings", json=listing_input())
        self.assertEqual(response.status_code, 409)
