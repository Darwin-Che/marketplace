import io
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from app.image_processing import MAX_UPLOAD_BYTES, InvalidImage, sanitize_image


def image_bytes(format="PNG", size=(64, 32), **kwargs):
    output = io.BytesIO()
    Image.new("RGB", size, "red").save(output, format=format, **kwargs)
    return output.getvalue()


class ImageProcessingTests(unittest.TestCase):
    def test_accepts_supported_formats_and_strips_metadata(self):
        for format in ("JPEG", "PNG", "WEBP"):
            with self.subTest(format=format):
                encoded = sanitize_image(image_bytes(format))
                with Image.open(io.BytesIO(encoded)) as image:
                    self.assertEqual(image.format, "WEBP")
                    self.assertEqual(image.size, (64, 32))
                    self.assertFalse(image.getexif())
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("location", "private GPS location")
        encoded = sanitize_image(image_bytes(pnginfo=metadata))
        self.assertNotIn(b"private GPS location", encoded)

    def test_applies_exif_orientation_then_removes_exif(self):
        exif = Image.Exif()
        exif[274] = 6
        exif[315] = "private author"
        encoded = sanitize_image(image_bytes("JPEG", exif=exif))
        with Image.open(io.BytesIO(encoded)) as image:
            self.assertEqual(image.size, (32, 64))
            self.assertFalse(image.getexif())

    def test_resizes_large_images(self):
        with Image.open(
            io.BytesIO(sanitize_image(image_bytes(size=(3000, 1000))))
        ) as image:
            self.assertEqual(image.width, 2048)

    def test_rejects_invalid_corrupt_unsupported_oversized_and_animated_images(self):
        animated = io.BytesIO()
        Image.new("RGB", (8, 8), "red").save(
            animated,
            format="PNG",
            save_all=True,
            append_images=[Image.new("RGB", (8, 8), "blue")],
        )
        for data in (
            b"",
            b"not an image",
            b"<svg></svg>",
            image_bytes()[:32],
            image_bytes("GIF"),
            animated.getvalue(),
            image_bytes(size=(12001, 1)),
        ):
            with self.subTest(length=len(data)), self.assertRaises(InvalidImage):
                sanitize_image(data)
        with self.assertRaises(InvalidImage):
            sanitize_image(b"x" * (MAX_UPLOAD_BYTES + 1))

    def test_processing_timeout_is_reported_as_invalid_image(self):
        import subprocess

        with patch(
            "app.image_processing.subprocess.run",
            side_effect=subprocess.TimeoutExpired("image", 12),
        ):
            with self.assertRaises(InvalidImage):
                sanitize_image(image_bytes())
