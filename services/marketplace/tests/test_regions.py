import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import main as api
from app.api.routes import regions as region_routes
from app.models.region import Region
from app.repositories.regions import search_regions
from app.schemas.listing import Region as RegionResponse
from tests.fakes import install_fake_database


class RegionSearchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)

        @event.listens_for(engine, "connect")
        def add_postgres_strpos(connection, _):
            connection.create_function(
                "strpos",
                2,
                lambda value, query: (
                    value.find(query) + 1 if value is not None else None
                ),
            )

        Region.__table__.create(engine)
        self.database = self.enterContext(Session(engine))
        self.session = AsyncMock()
        self.session.scalars.side_effect = self.database.scalars
        self.database.add_all(
            [
                Region(id=uuid4(), city=city, state_code=state, postal_code=postal)
                for city, state, postal in (
                    ("Boston", "MA", None),
                    ("Boston", "MA", "02108"),
                    ("Cambridge", "MA", None),
                    ("Cambridge", "MA", "02139"),
                    ("Seattle", "WA", "98101"),
                    ("100%_Town", "NY", None),
                )
            ]
        )
        self.database.commit()

    async def test_city_substring_case_and_whitespace(self):
        matches = await search_regions(self.session, "  oStO  ")
        self.assertEqual([row.postal_code for row in matches], [None])
        self.assertEqual(matches[0].label, "Boston, MA")
        self.assertEqual(len(matches[0].id), 36)

    async def test_state_code_and_postal_substring(self):
        matches = await search_regions(self.session, "ma")
        self.assertEqual([row.city for row in matches], ["Boston", "Cambridge"])
        self.assertTrue(all(row.postal_code is None for row in matches))
        matches = await search_regions(self.session, "0210")
        self.assertEqual([row.postal_code for row in matches], ["02108"])
        self.assertEqual(matches[0].label, "Boston, MA, 02108")

    async def test_full_and_partial_state_names(self):
        for query in ("  MASSACHUSETTS  ", "massach"):
            with self.subTest(query=query):
                matches = await search_regions(self.session, query)
                self.assertEqual([row.city for row in matches], ["Boston", "Cambridge"])
                self.assertTrue(all(row.postal_code is None for row in matches))

    async def test_new_york_city_matches_precede_alphabetical_state_matches(self):
        self.database.query(Region).delete()
        self.database.add_all(
            Region(id=uuid4(), city=city, state_code="NY", postal_code=None)
            for city in ("Buffalo", "New York", "Albany")
        )
        self.database.add_all(
            Region(
                id=uuid4(),
                city="New York",
                state_code="NY",
                postal_code=str(10000 + number),
            )
            for number in reversed(range(2))
        )
        self.database.add(
            Region(id=uuid4(), city="Albany", state_code="GA", postal_code=None)
        )
        self.database.commit()

        matches = await search_regions(self.session, "  nEw YoRk  ")
        self.assertEqual(len(matches), 3)
        self.assertEqual(
            [(row.city, row.postal_code) for row in matches],
            [
                ("New York", None),
                ("Albany", None),
                ("Buffalo", None),
            ],
        )
        self.assertTrue(all(row.state_code == "NY" for row in matches))

    async def test_equal_positions_sort_lexically_by_city_fields(self):
        self.database.add_all(
            Region(id=uuid4(), city=city, state_code="MA", postal_code=None)
            for city in ("East Boston", "Boston Heights")
        )
        self.database.commit()
        matches = await search_regions(self.session, "boston")
        self.assertEqual(
            [row.city for row in matches],
            ["Boston", "Boston Heights", "East Boston"],
        )

    async def test_new_york_precedes_new_york_mills_before_result_limit(self):
        self.database.query(Region).delete()
        self.database.add(
            Region(id=uuid4(), city="New York", state_code="NY", postal_code=None)
        )
        self.database.add_all(
            Region(
                id=uuid4(),
                city=f"New York Mills {number:02}",
                state_code="MN",
                postal_code=None,
            )
            for number in range(25)
        )
        self.database.commit()
        for query in ("new york", "NEW YORK", "york"):
            with self.subTest(query=query):
                matches = await search_regions(self.session, query)
                self.assertEqual(len(matches), 20)
                self.assertEqual(matches[0].city, "New York")
                self.assertTrue(
                    all(row.city.startswith("New York Mills") for row in matches[1:])
                )

    async def test_numeric_input_only_matches_postal_codes_then_position(self):
        self.database.query(Region).delete()
        self.database.add_all(
            Region(id=uuid4(), city=city, state_code="CA", postal_code=postal)
            for city, postal in (
                ("21 Palms", None),
                ("A 21 Town", "99999"),
                ("Z Town", "00210"),
                ("B Town", "21000"),
            )
        )
        self.database.commit()
        matches = await search_regions(self.session, "21")
        self.assertEqual(
            [row.city for row in matches],
            ["B Town", "Z Town"],
        )
        self.assertTrue(all(row.postal_code is not None for row in matches))
        self.assertEqual(await search_regions(self.session, "99998"), [])

    async def test_city_and_state_scope_filters_before_limit(self):
        self.database.add_all(
            Region(
                id=uuid4(),
                city=f"A Town {number}",
                state_code="CA",
                postal_code="02108",
            )
            for number in range(25)
        )
        self.database.add(
            Region(id=uuid4(), city="Boston", state_code="NY", postal_code="02108")
        )
        self.database.commit()
        matches = await search_regions(
            self.session, "021", city="boston", state_code="ma"
        )
        self.assertEqual(
            [(row.city, row.state_code, row.postal_code) for row in matches],
            [("Boston", "MA", "02108")],
        )
        self.assertEqual(
            await search_regions(self.session, "98101", city="Boston", state_code="MA"),
            [],
        )
        cities = await search_regions(
            self.session, "Boston", city="Boston", state_code="MA"
        )
        self.assertEqual(
            [(row.city, row.postal_code) for row in cities], [("Boston", None)]
        )

    async def test_mixed_text_input_returns_city_level_matches_only(self):
        self.database.add_all(
            Region(id=uuid4(), city="21 Palms", state_code="CA", postal_code=postal)
            for postal in (None, "92277")
        )
        self.database.commit()
        matches = await search_regions(self.session, "21 Palms")
        self.assertEqual(
            [(row.city, row.postal_code) for row in matches], [("21 Palms", None)]
        )

    async def test_text_search_filters_zip_variants_before_result_limit(self):
        self.database.add_all(
            Region(
                id=uuid4(),
                city="Boston",
                state_code="MA",
                postal_code=str(2100 + number).zfill(5),
            )
            for number in range(30)
            if number != 8
        )
        self.database.commit()
        for query in ("boston", "ma", "Massachusetts"):
            with self.subTest(query=query):
                matches = await search_regions(self.session, query)
                self.assertEqual(len(matches), 1 if query == "boston" else 2)
                self.assertTrue(all(row.postal_code is None for row in matches))

    async def test_city_matches_precede_state_then_position_then_label(self):
        self.database.query(Region).delete()
        self.database.add_all(
            Region(id=uuid4(), city=city, state_code=state, postal_code=None)
            for city, state in (
                ("Omaha", "MA"),
                ("Madison", "WI"),
                ("Mason", "OH"),
                ("Boston", "MA"),
                ("Albany", "AL"),
            )
        )
        self.database.commit()
        matches = await search_regions(self.session, "ma")
        self.assertEqual(
            [row.city for row in matches],
            ["Madison", "Mason", "Omaha", "Boston", "Albany"],
        )

    async def test_state_position_uses_earlier_name_or_code_match(self):
        self.database.query(Region).delete()
        self.database.add_all(
            Region(id=uuid4(), city=city, state_code=state, postal_code=None)
            for city, state in (
                ("Z Town", "OR"),
                ("A Town", "NC"),
                ("B Town", "NY"),
            )
        )
        self.database.commit()
        matches = await search_regions(self.session, "or")
        self.assertEqual([row.state_code for row in matches], ["OR", "NC", "NY"])

    async def test_no_matches_and_literal_wildcards(self):
        self.assertEqual(await search_regions(self.session, "missing"), [])
        for query in ("%", "_", "%_", "100%_Town"):
            with self.subTest(query=query):
                matches = await search_regions(self.session, query)
                self.assertEqual([row.city for row in matches], ["100%_Town"])
        self.assertEqual(await search_regions(self.session, "' OR 1=1 --"), [])

    async def test_blank_input_does_not_query(self):
        for query in ("", "  ", "\t\n"):
            self.assertEqual(await search_regions(self.session, query), [])
        self.session.scalars.assert_not_awaited()

    async def test_results_are_limited_and_sorted(self):
        self.database.add_all(
            Region(id=uuid4(), city=f"Town {number:02}", state_code="CA")
            for number in reversed(range(25))
        )
        self.database.commit()
        matches = await search_regions(self.session, "Town ")
        self.assertEqual(len(matches), 20)
        # Earlier match positions sort before the alphabetical wildcard fixture.
        self.assertEqual(matches[0].city, "Town 00")
        self.assertEqual(matches[-1].city, "Town 19")


class RegionsRouteTests(unittest.TestCase):
    def setUp(self):
        self.session = install_fake_database(self)
        self.search = self.enterContext(
            patch.object(region_routes, "search_regions", new_callable=AsyncMock)
        )
        self.search.return_value = []
        self.client = self.enterContext(TestClient(api.app))

    def test_input_reaches_repository_and_returns_region_array(self):
        region = RegionResponse(
            id=str(uuid4()),
            label="Boston, MA",
            city="Boston",
            state_code="MA",
            postal_code=None,
        )
        self.search.return_value = [region]
        response = self.client.get("/regions", params={"input": "Boston"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [region.model_dump()])
        self.search.assert_awaited_once_with(
            self.session, "Boston", city=None, state_code=None
        )

    def test_scope_parameters_reach_repository(self):
        response = self.client.get(
            "/regions", params={"input": "021", "city": "Boston", "state_code": "MA"}
        )
        self.assertEqual(response.status_code, 200)
        self.search.assert_awaited_once_with(
            self.session, "021", city="Boston", state_code="MA"
        )

    def test_missing_input_is_rejected(self):
        self.assertEqual(self.client.get("/regions").status_code, 422)
        self.search.assert_not_awaited()

    def test_empty_result_and_gateway_prefix(self):
        self.assertEqual(self.client.get("/regions?input=").json(), [])
        with TestClient(api.app, root_path="/api") as client:
            response = client.get("/api/regions?input=missing")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_database_error_returns_503(self):
        self.search.side_effect = OperationalError("SELECT", {}, Exception("offline"))
        with self.assertLogs("app", level="ERROR"):
            response = self.client.get("/regions?input=Boston")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Database unavailable"})

    def test_openapi_documents_required_input_and_array_response(self):
        endpoint = self.client.get("/openapi.json").json()["paths"]["/regions"]["get"]
        self.assertEqual(endpoint["parameters"][0]["name"], "input")
        self.assertTrue(endpoint["parameters"][0]["required"])
        schema = endpoint["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(schema["type"], "array")
