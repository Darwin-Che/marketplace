import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as api


class ListingsTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(api.app))

    def test_defaults_and_listing_contract(self):
        response = self.client.get("/listings")
        self.assertEqual(response.status_code, 200)
        page = response.json()
        self.assertEqual(set(page), {"items", "total", "limit", "offset"})
        self.assertEqual((page["total"], page["limit"], page["offset"]), (30, 20, 0))
        self.assertEqual(len(page["items"]), 20)
        chair = page["items"][0]
        self.assertEqual(chair["id"], "chair")
        self.assertEqual(
            chair["publisher"], {"id": "chair-publisher", "name": "Emma Wilson"}
        )
        self.assertEqual(chair["images"], [chair["cover_image"]])
        self.assertEqual(
            chair["logistics"], [{"method": "pickup", "max_distance_km": None}]
        )
        self.assertEqual(chair["region"]["postal_code"], 10001)
        self.assertEqual(chair["created_at"], "2026-12-06T12:00:00Z")
        self.assertEqual(
            next(item for item in page["items"] if item["id"] == "books")["price"], 0
        )

    def test_newest_first_with_descending_id_tiebreaker(self):
        with patch.object(api, "MOCK_LISTINGS", tuple(reversed(api.MOCK_LISTINGS))):
            page = self.client.get("/listings", params={"limit": 100}).json()
        self.assertEqual(
            [item["id"] for item in page["items"][:6]],
            ["chair", "camera", "plant", "bicycle", "headphones", "books"],
        )
        keys = [(item["created_at"], item["id"]) for item in page["items"]]
        self.assertEqual(keys, sorted(keys, reverse=True))

    def test_pagination_preserves_total(self):
        page = self.client.get("/listings", params={"limit": 2, "offset": 2}).json()
        self.assertEqual([item["id"] for item in page["items"]], ["plant", "bicycle"])
        self.assertEqual((page["total"], page["limit"], page["offset"]), (30, 2, 2))

    def test_default_pages_cover_all_listings_without_duplicates(self):
        first = self.client.get("/listings").json()
        second = self.client.get("/listings", params={"offset": 20}).json()
        self.assertEqual(len(first["items"]), 20)
        self.assertEqual(len(second["items"]), 10)
        self.assertEqual((first["total"], second["total"]), (30, 30))
        ids = [item["id"] for item in first["items"] + second["items"]]
        self.assertEqual(len(set(ids)), 30)
        self.assertEqual(set(ids), {item.id for item in api.MOCK_LISTINGS})

    def test_offset_beyond_results_returns_empty_page(self):
        page = self.client.get("/listings", params={"offset": 100}).json()
        self.assertEqual(page, {"items": [], "total": 30, "limit": 20, "offset": 100})

    def test_filters_nonpublic_listings_before_pagination_and_count(self):
        private = tuple(
            api.MOCK_LISTINGS[0].model_copy(update={"id": status, "status": status})
            for status in ("hidden", "sold", "archived")
        )
        with patch.object(api, "MOCK_LISTINGS", private + api.MOCK_LISTINGS):
            page = self.client.get("/listings", params={"limit": 1}).json()
        self.assertEqual(page["total"], 30)
        self.assertEqual([item["id"] for item in page["items"]], ["chair"])

    def test_no_available_listings(self):
        with patch.object(api, "MOCK_LISTINGS", ()):
            page = self.client.get("/listings").json()
        self.assertEqual(page, {"items": [], "total": 0, "limit": 20, "offset": 0})

    def test_invalid_pagination(self):
        for params in (
            {"limit": 0},
            {"limit": -1},
            {"limit": 101},
            {"limit": "abc"},
            {"limit": "1.5"},
            {"offset": -1},
            {"offset": "abc"},
            {"offset": "1.5"},
        ):
            with self.subTest(params=params):
                response = self.client.get("/listings", params=params)
                self.assertEqual(response.status_code, 422)

    def test_maximum_page_size(self):
        response = self.client.get("/listings", params={"limit": 100})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["limit"], 100)
        self.assertEqual(len(response.json()["items"]), 30)

    def test_openapi_exposes_pagination_without_keyword_search(self):
        schema = self.client.get("/openapi.json").json()
        operation = schema["paths"]["/listings"]["get"]
        self.assertEqual(
            {param["name"] for param in operation["parameters"]}, {"limit", "offset"}
        )
        self.assertEqual(
            operation["responses"]["200"]["content"]["application/json"]["schema"][
                "$ref"
            ],
            "#/components/schemas/ListingsResponse",
        )

    def test_gateway_prefix(self):
        with TestClient(api.app, root_path="/api") as client:
            response = client.get("/api/listings", params={"limit": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["items"]), 1)

    def test_existing_diagnostic_endpoints(self):
        self.assertEqual(self.client.get("/healthz").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/hello").json(), {"message": "Hello, world!"})

    def test_detail_returns_each_available_listing(self):
        for listing in api.MOCK_LISTINGS:
            with self.subTest(listing_id=listing.id):
                response = self.client.get(f"/listings/{listing.id}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), listing.model_dump(mode="json"))

    def test_detail_missing_listing_returns_404(self):
        response = self.client.get("/listings/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Listing not found"})

    def test_detail_nonpublic_listings_return_404(self):
        for status in ("hidden", "sold", "archived"):
            with self.subTest(status=status):
                private = api.MOCK_LISTINGS[0].model_copy(update={"status": status})
                with patch.object(api, "MOCK_LISTINGS", (private,)):
                    response = self.client.get(f"/listings/{private.id}")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json(), {"detail": "Listing not found"})

    def test_detail_gateway_prefix(self):
        with TestClient(api.app, root_path="/api") as client:
            response = client.get("/api/listings/study-books")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], "study-books")

    def test_detail_openapi_schema(self):
        schema = self.client.get("/openapi.json").json()
        operation = schema["paths"]["/listings/{listing_id}"]["get"]
        self.assertEqual(operation["parameters"][0]["name"], "listing_id")
        self.assertEqual(
            operation["responses"]["200"]["content"]["application/json"]["schema"][
                "$ref"
            ],
            "#/components/schemas/Listing",
        )
        self.assertIn("404", operation["responses"])
