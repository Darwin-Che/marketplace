from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app import main as api
from app.api.routes import reports as report_routes
from fakes import GOOD_TOKEN, FakeReports, SignInTestCase, example_listing


class ReportRouteTests(SignInTestCase):
    def setUp(self):
        super().setUp()
        self.reports = FakeReports()
        self.listing = example_listing()
        self.find_listing = self.enterContext(
            patch.object(
                report_routes, "find_available_listing", new_callable=AsyncMock
            )
        )
        self.find_listing.return_value = self.listing
        self.enterContext(
            patch.object(report_routes, "create_report", self.reports.create_report)
        )
        self.client = self.enterContext(TestClient(api.app))

    def sign_in(self) -> UUID:
        response = self.client.post("/auth/google", json={"id_token": GOOD_TOKEN})
        return UUID(response.json()["user"]["id"])

    def report(self, **overrides):
        body = {"listing_id": self.listing.id, "reason": "scam"} | overrides
        return self.client.post("/reports", json=body)

    def test_guest_cannot_report(self):
        response = self.report()
        self.assertEqual(response.status_code, 401)
        self.find_listing.assert_not_awaited()
        self.assertEqual(self.reports.reports, {})

    def test_signed_in_user_reports_a_listing(self):
        user_id = self.sign_in()
        response = self.report(note="  Asked me to pay by gift card.  ")
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(
            set(body), {"id", "listing_id", "reason", "note", "status", "created_at"}
        )
        self.assertEqual(UUID(body["id"]).version, 4)
        self.assertEqual(body["listing_id"], self.listing.id)
        self.assertEqual(body["reason"], "scam")
        self.assertEqual(body["note"], "Asked me to pay by gift card.")
        self.assertEqual(body["status"], "open")
        self.find_listing.assert_awaited_with(self.session, UUID(self.listing.id))
        self.assertIn((user_id, UUID(self.listing.id)), self.reports.reports)

    def test_blank_note_is_stored_as_none(self):
        self.sign_in()
        response = self.report(note="   ")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["note"])

    def test_second_report_of_same_listing_is_a_conflict(self):
        self.sign_in()
        self.assertEqual(self.report().status_code, 201)
        response = self.report(reason="other")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(len(self.reports.reports), 1)

    def test_same_user_can_report_different_listings(self):
        self.sign_in()
        self.assertEqual(self.report().status_code, 201)
        self.assertEqual(self.report(listing_id=str(uuid4())).status_code, 201)
        self.assertEqual(len(self.reports.reports), 2)

    def test_unknown_listing_is_not_found(self):
        self.sign_in()
        self.find_listing.return_value = None
        response = self.report(listing_id=str(uuid4()))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.reports.reports, {})

    def test_malformed_listing_id_is_not_found_without_a_query(self):
        self.sign_in()
        response = self.report(listing_id="chair")
        self.assertEqual(response.status_code, 404)
        self.find_listing.assert_not_awaited()

    def test_invalid_reason_and_long_note_fail_validation(self):
        self.sign_in()
        for overrides in ({"reason": "boring"}, {"note": "x" * 501}):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.report(**overrides).status_code, 422)
        self.assertEqual(self.reports.reports, {})

    def test_cannot_report_own_listing(self):
        user_id = self.sign_in()
        self.find_listing.return_value = example_listing(publisher_id=user_id)
        response = self.report()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.reports.reports, {})
