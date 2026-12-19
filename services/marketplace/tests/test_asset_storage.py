import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from google.api_core.exceptions import NotFound, PreconditionFailed

from app.asset_storage import (
    GCSStorage,
    StorageUnavailable,
    UploadMissing,
    signed_url_cache_seconds,
)
from app.image_processing import MAX_UPLOAD_BYTES, InvalidImage


class AssetStorageTests(unittest.TestCase):
    def test_impersonated_credentials_allow_both_storage_and_iam_signing(self):
        credentials = MagicMock()
        with (
            patch.dict(
                os.environ,
                {"GCS_ASSET_BUCKET": "images", "GCS_PROJECT_ID": "image-project"},
            ),
            patch(
                "google.auth.default", return_value=(credentials, "default-project")
            ) as default,
            patch("google.cloud.storage.Client") as client,
        ):
            GCSStorage()
        default.assert_called_once_with(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        client.assert_called_once_with(project="image-project", credentials=credentials)

    def setUp(self):
        self.storage = GCSStorage.__new__(GCSStorage)
        self.storage.bucket = MagicMock()
        self.raw = MagicMock(size=4, generation=101)
        self.raw.download_as_bytes.return_value = b"data"
        self.processed = MagicMock(generation=102)
        self.storage.bucket.blob.side_effect = [self.raw, self.processed]
        self.sanitize = self.enterContext(
            patch("app.asset_storage.sanitize_image", return_value=b"clean")
        )

    def test_busy_processor_rejects_before_downloading_more_images(self):
        with patch("app.asset_storage.PROCESSING_SLOTS") as slots:
            slots.acquire.return_value = False
            with self.assertRaises(StorageUnavailable):
                self.storage.process("raw/key", "images/key", 4)
            slots.release.assert_not_called()
        self.raw.reload.assert_not_called()

    def test_download_pins_generation_and_processed_object_is_create_only(self):
        self.assertEqual(
            self.storage.process("raw/key", "images/key", 4), ("101", "102")
        )
        self.raw.download_as_bytes.assert_called_once_with(
            start=0,
            end=MAX_UPLOAD_BYTES,
            if_generation_match=101,
            timeout=15,
            retry=None,
        )
        self.processed.upload_from_string.assert_called_once_with(
            b"clean",
            content_type="image/webp",
            if_generation_match=0,
            timeout=15,
            retry=None,
        )
        self.assertEqual(self.processed.cache_control, "private, max-age=43200")

    def test_rejects_metadata_size_before_download_and_actual_size_before_decode(self):
        self.raw.size = MAX_UPLOAD_BYTES + 1
        with self.assertRaises(InvalidImage):
            self.storage.process("raw/key", "images/key", 4)
        self.raw.download_as_bytes.assert_not_called()
        self.storage.bucket.blob.side_effect = [self.raw]
        self.raw.size = 4
        self.raw.download_as_bytes.return_value = b"bad"
        with self.assertRaises(InvalidImage):
            self.storage.process("raw/key", "images/key", 4)
        self.sanitize.assert_not_called()

    def test_missing_upload_and_lost_processed_write_response(self):
        self.raw.reload.side_effect = NotFound("missing")
        with self.assertRaises(UploadMissing):
            self.storage.process("raw/key", "images/key", 4)
        self.raw.reload.side_effect = None
        self.storage.bucket.blob.side_effect = [self.raw, self.processed]
        self.processed.upload_from_string.side_effect = PreconditionFailed(
            "already exists"
        )
        self.assertEqual(
            self.storage.process("raw/key", "images/key", 4), ("101", "102")
        )
        self.processed.reload.assert_called_once()

    def test_signed_upload_requires_create_only_header_and_read_url_pins_generation(
        self,
    ):
        self.storage._signed_url = MagicMock(return_value="signed-url")
        url, headers = self.storage.upload_ticket("raw/key")
        self.assertEqual(headers["x-goog-if-generation-match"], "0")
        self.assertEqual(url, "signed-url")
        self.assertEqual(self.storage.image_url("images/key", "102"), "signed-url")
        self.storage._signed_url.assert_called_with(
            self.processed, "GET", generation=102, expiration=timedelta(hours=12)
        )

    def test_upload_signatures_remain_short_lived(self):
        self.storage.client = MagicMock()
        with patch.dict(
            os.environ, {"GCS_SIGNING_SERVICE_ACCOUNT": "signer@example.com"}
        ):
            self.storage._signed_url(self.raw, "PUT")
            self.storage._signed_url(
                self.processed, "GET", expiration=timedelta(hours=12)
            )
        self.assertEqual(
            self.raw.generate_signed_url.call_args.kwargs["expiration"],
            timedelta(minutes=10),
        )
        self.assertEqual(
            self.processed.generate_signed_url.call_args.kwargs["expiration"],
            timedelta(hours=12),
        )

    def test_redirect_cache_never_outlives_the_signature(self):
        issued = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        url = "https://storage.example/image?X-Goog-Date=20261218T120000Z&X-Goog-Expires=43200"
        self.assertEqual(signed_url_cache_seconds(url, issued), 43199)
        self.assertEqual(
            signed_url_cache_seconds(url, issued + timedelta(hours=11)), 3599
        )
        self.assertEqual(signed_url_cache_seconds(url, issued + timedelta(hours=12)), 0)
        self.assertEqual(
            signed_url_cache_seconds("https://storage.example/image", issued), 0
        )
