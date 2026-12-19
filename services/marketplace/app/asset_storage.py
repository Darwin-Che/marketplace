"""Private GCS objects and short-lived signed URLs; credentials come from ADC."""

import os
from datetime import datetime, timedelta, timezone
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit

from app.image_processing import MAX_UPLOAD_BYTES, InvalidImage, sanitize_image

PROCESSING_SLOTS = BoundedSemaphore(2)
IMAGE_CACHE_SECONDS = 12 * 60 * 60
IMAGE_CACHE_CONTROL = f"private, max-age={IMAGE_CACHE_SECONDS}"
UPLOAD_URL_LIFETIME = timedelta(minutes=10)


def signed_url_cache_seconds(url: str, current_time: datetime) -> int:
    """Keep cached redirects within the signed URL's actual remaining lifetime."""
    try:
        query = parse_qs(urlsplit(url).query)
        issued_at = datetime.strptime(
            query["X-Goog-Date"][0], "%Y%m%dT%H%M%SZ"
        ).replace(tzinfo=timezone.utc)
        expires_at = issued_at + timedelta(seconds=int(query["X-Goog-Expires"][0]))
    except (KeyError, IndexError, ValueError, OverflowError):
        return 0
    # Leave a second for HTTP Date rounding rather than caching an expired URL.
    return max(
        0,
        min(IMAGE_CACHE_SECONDS, int((expires_at - current_time).total_seconds()) - 1),
    )


class StorageUnavailable(Exception):
    pass


class UploadMissing(Exception):
    pass


class GCSStorage:
    def __init__(self):
        import google.auth
        from google.cloud import storage

        bucket = os.environ.get("GCS_ASSET_BUCKET")
        if not bucket:
            raise StorageUnavailable("GCS_ASSET_BUCKET is not configured.")
        # Impersonated ADC must authorize IAM signBlob as well as Storage calls.
        credentials, project = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        self.client = storage.Client(
            project=os.environ.get("GCS_PROJECT_ID") or project,
            credentials=credentials,
        )
        self.bucket = self.client.bucket(bucket)

    def _signed_url(self, blob, method, *, expiration=UPLOAD_URL_LIFETIME, **kwargs):
        from google.auth.transport.requests import Request

        signing_account = os.environ.get("GCS_SIGNING_SERVICE_ACCOUNT")
        signing = {}
        if signing_account:
            credentials = self.client._credentials
            credentials.refresh(Request())
            signing = {
                "service_account_email": signing_account,
                "access_token": credentials.token,
            }
        return blob.generate_signed_url(
            version="v4",
            expiration=expiration,
            method=method,
            **signing,
            **kwargs,
        )

    def upload_ticket(self, raw_key: str) -> tuple[str, dict[str, str]]:
        headers = {
            "x-goog-if-generation-match": "0",
            "Content-Type": "application/octet-stream",
        }
        return self._signed_url(
            self.bucket.blob(raw_key), "PUT", headers=headers
        ), headers

    def process(
        self, raw_key: str, processed_key: str, expected_size: int
    ) -> tuple[str, str]:
        if not PROCESSING_SLOTS.acquire(blocking=False):
            raise StorageUnavailable("Image processing is busy. Please retry.")
        try:
            return self._process(raw_key, processed_key, expected_size)
        finally:
            PROCESSING_SLOTS.release()

    def _process(
        self, raw_key: str, processed_key: str, expected_size: int
    ) -> tuple[str, str]:
        from google.api_core.exceptions import NotFound, PreconditionFailed

        raw = self.bucket.blob(raw_key)
        try:
            raw.reload(timeout=15, retry=None)
        except NotFound:
            raise UploadMissing() from None
        if raw.size != expected_size or raw.size > MAX_UPLOAD_BYTES:
            raise InvalidImage("The uploaded file size is invalid or exceeds 10 MB.")
        generation = raw.generation
        data = raw.download_as_bytes(
            start=0,
            end=MAX_UPLOAD_BYTES,
            if_generation_match=generation,
            timeout=15,
            retry=None,
        )
        if len(data) != expected_size:
            raise InvalidImage("The uploaded image is incomplete.")
        sanitized = sanitize_image(data)
        processed = self.bucket.blob(processed_key)
        processed.cache_control = IMAGE_CACHE_CONTROL
        try:
            processed.upload_from_string(
                sanitized,
                content_type="image/webp",
                if_generation_match=0,
                timeout=15,
                retry=None,
            )
        except PreconditionFailed:
            # A prior completion may have stored the output before losing its response.
            processed.reload(timeout=15, retry=None)
        return str(generation), str(processed.generation)

    def image_url(self, key: str, generation: str) -> str:
        return self._signed_url(
            self.bucket.blob(key),
            "GET",
            generation=int(generation),
            expiration=timedelta(seconds=IMAGE_CACHE_SECONDS),
        )


def get_asset_storage():
    """Dependency kept lazy so listing reads work before GCS is configured."""
    try:
        return GCSStorage()
    except Exception as error:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=503, detail="Image storage is not configured or unavailable."
        ) from error
