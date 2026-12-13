import os
import unittest
from unittest.mock import patch

from sqlalchemy.engine import make_url

from app.db.session import database_url


class DatabaseConfigurationTests(unittest.TestCase):
    def test_reserved_password_characters_survive_url_construction(self):
        password = "local@password:/?#%+value"
        with patch.dict(
            os.environ,
            {
                "PGHOST": "postgres",
                "PGPORT": "5432",
                "PGUSER": "marketplace",
                "PGDATABASE": "marketplace",
                "PGPASSWORD": password,
            },
            clear=True,
        ):
            url = database_url()
        self.assertEqual(
            make_url(url.render_as_string(hide_password=False)).password, password
        )
        self.assertNotIn(password, str(url))
        self.assertEqual(url.host, "postgres")
        self.assertEqual(url.drivername, "postgresql+psycopg")

    def test_password_must_be_explicit(self):
        for config in ({}, {"PGPASSWORD": ""}):
            with (
                self.subTest(config=config),
                patch.dict(os.environ, config, clear=True),
            ):
                with self.assertRaisesRegex(ValueError, "PGPASSWORD must be set"):
                    database_url()

    def test_invalid_ports_are_rejected(self):
        for port in ("abc", "0", "65536", "-1"):
            with (
                self.subTest(port=port),
                patch.dict(
                    os.environ,
                    {
                        "PGPASSWORD": "test-only",
                        "PGPORT": port,
                    },
                    clear=True,
                ),
            ):
                with self.assertRaisesRegex(ValueError, "PGPORT must be an integer"):
                    database_url()
