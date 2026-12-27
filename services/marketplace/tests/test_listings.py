import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app import main as api
from app.api.routes import listings as listing_routes
from app.models.listing import Listing
from app.models.listing_image import ListingImage
from app.models.listing_logistics import ListingLogistics
from app.models.region import Region
from app.models.user import User
from app.repositories.listings import listing_response
from app.schemas.listing import ListingsResponse


def example_listing():
    now = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
    return Listing(
        id=uuid4(),
        title="Reading chair",
        description=None,
        price=Decimal("85.25"),
        quantity=1,
        status="available",
        created_at=now,
        updated_at=now,
        publisher=User(id=uuid4(), username="emma_wilson"),
        region=Region(id=uuid4(), city="Boston", state_code="MA", postal_code="02108"),
        images=[ListingImage(url="https://example.com/chair.jpg", position=0)],
        logistics=[ListingLogistics(method="pickup", max_distance_km=None)],
    )


class ListingMappingTests(unittest.TestCase):
    def test_maps_orm_relationships_uuids_money_and_postal_codes(self):
        listing = example_listing()
        response = listing_response(listing)
        self.assertEqual(response.id, str(listing.id))
        self.assertEqual(response.publisher.name, "emma_wilson")
        self.assertEqual(response.region.postal_code, "02108")
        self.assertEqual(response.region.label, "Boston, MA, 02108")
        self.assertEqual(response.price, 85.25)
        self.assertEqual(response.cover_image, response.images[0])
        self.assertEqual(response.logistics[0].method, "pickup")

    def test_empty_children_and_city_only_region(self):
        listing = example_listing()
        listing.images = []
        listing.logistics = []
        listing.region.postal_code = None
        response = listing_response(listing)
        self.assertEqual(response.cover_image, "")
        self.assertEqual(response.images, [])
        self.assertEqual(response.logistics, [])
        self.assertIsNone(response.region.postal_code)
        self.assertEqual(response.region.label, "Boston, MA")


class ListingsTests(unittest.TestCase):
    def setUp(self):
        self.engine = MagicMock()
        self.engine.dispose = AsyncMock()
        self.session = AsyncMock(spec=AsyncSession)
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=self.session)
        context.__aexit__ = AsyncMock(return_value=False)
        self.sessions = MagicMock(return_value=context)
        self.enterContext(
            patch.object(api, "create_database_engine", return_value=self.engine)
        )
        self.enterContext(
            patch.object(api, "create_session_factory", return_value=self.sessions)
        )
        self.list_query = self.enterContext(
            patch.object(
                listing_routes, "list_available_listings", new_callable=AsyncMock
            )
        )
        self.list_query.return_value = ListingsResponse(
            items=[], total=0, limit=20, offset=0
        )
        self.find_query = self.enterContext(
            patch.object(
                listing_routes, "find_available_listing", new_callable=AsyncMock
            )
        )
        self.find_query.return_value = None
        self.client = self.enterContext(TestClient(api.app))

    def test_default_and_explicit_pagination_reach_repository(self):
        self.assertEqual(
            self.client.get("/listings").json(),
            {"items": [], "total": 0, "limit": 20, "offset": 0},
        )
        self.list_query.assert_awaited_with(self.session, 20, 0)
        self.list_query.return_value = ListingsResponse(
            items=[], total=0, limit=2, offset=4
        )
        self.assertEqual(self.client.get("/listings?limit=2&offset=4").status_code, 200)
        self.list_query.assert_awaited_with(self.session, 2, 4)

    def test_search_precedes_id_route_and_validates_inputs(self):
        with patch.object(listing_routes, "search_listings") as search:
            search.return_value = ListingsResponse(items=[], total=0, limit=2, offset=4)
            response = self.client.get(
                "/listings/search?query=+C%2B%2B+&limit=2&offset=4"
            )
            self.assertEqual(response.status_code, 200)
            search.assert_awaited_once_with(self.session, "C++", 2, 4)
            for params in (
                {},
                {"query": " "},
                {"query": "x" * 201},
                {"query": "lamp", "limit": 101},
                {"query": "lamp", "offset": -1},
            ):
                response = self.client.get("/listings/search", params=params)
                self.assertEqual(response.status_code, 422)
            search.assert_awaited_once()
            self.find_query.assert_not_awaited()

    def test_suggestions_return_titles_and_validate_before_lookup(self):
        url = "/listings/suggestions"
        with patch.object(listing_routes, "suggest_titles") as suggest:
            suggest.return_value = ["Bike", "Book"]
            response = self.client.get(url, params={"query": " b "})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), ["Bike", "Book"])
            suggest.assert_awaited_once_with(self.session, "b")
            for query in (None, "", "  ", "\t", "b\x00", "b" * 201):
                with self.subTest(query=query):
                    params = {} if query is None else {"query": query}
                    response = self.client.get(url, params=params)
                    self.assertEqual(response.status_code, 422)
            suggest.assert_awaited_once()
            self.find_query.assert_not_awaited()

    def test_invalid_pagination_never_queries_database(self):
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
                self.assertEqual(
                    self.client.get("/listings", params=params).status_code, 422
                )
        self.list_query.assert_not_awaited()

    def test_detail_serialization_and_missing_or_malformed_ids(self):
        response = listing_response(example_listing())
        self.find_query.return_value = response
        result = self.client.get("/listings/" + response.id)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), response.model_dump(mode="json"))
        self.find_query.return_value = None
        self.assertEqual(self.client.get("/listings/" + str(uuid4())).status_code, 404)
        self.find_query.reset_mock()
        result = self.client.get("/listings/not-a-uuid")
        self.assertEqual(result.status_code, 404)
        self.assertEqual(result.json(), {"detail": "Listing not found"})
        self.find_query.assert_not_awaited()

    def test_gateway_prefix_and_diagnostic_endpoints(self):
        with TestClient(api.app, root_path="/api") as client:
            self.assertEqual(client.get("/api/listings").status_code, 200)
        self.assertEqual(self.client.get("/healthz").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/hello").json(), {"message": "Hello, world!"})

    def test_openapi_schema(self):
        schema = self.client.get("/openapi.json").json()
        listing = schema["paths"]["/listings"]["get"]
        self.assertEqual(
            {item["name"] for item in listing["parameters"]}, {"limit", "offset"}
        )
        self.assertIn(
            "404", schema["paths"]["/listings/{listing_id}"]["get"]["responses"]
        )
        self.assertEqual(
            schema["components"]["schemas"]["Region"]["properties"]["postal_code"][
                "anyOf"
            ][0]["type"],
            "string",
        )

    def test_database_failure_returns_503_without_fixture_fallback(self):
        for endpoint, query in (
            ("/listings", self.list_query),
            ("/listings/" + str(uuid4()), self.find_query),
        ):
            with self.subTest(endpoint=endpoint), self.assertLogs("app", level="ERROR"):
                query.side_effect = OperationalError(
                    "SELECT", {}, Exception("connection refused")
                )
                response = self.client.get(endpoint)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"detail": "Database unavailable"})

    def test_lifespan_disposes_engine(self):
        with TestClient(api.app):
            self.engine.dispose.assert_not_awaited()
        self.engine.dispose.assert_awaited_once()
