"""Decode and re-encode images in a bounded child process."""

import io
import resource
import subprocess
import sys
import warnings

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000


class InvalidImage(ValueError):
    pass


def sanitize_image(data: bytes) -> bytes:
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise InvalidImage("Images must be between 1 byte and 10 MB.")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.image_processing"],
            input=data,
            capture_output=True,
            timeout=12,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise InvalidImage("This image takes too long to process.") from None
    if result.returncode or not result.stdout:
        raise InvalidImage(
            "Use a valid, non-animated JPG, PNG, or WebP image up to 40 megapixels."
        )
    return result.stdout


def _process(data: bytes) -> bytes:
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
        if (
            image.width * image.height > MAX_PIXELS
            or max(image.size) > 12000
            or getattr(image, "n_frames", 1) != 1
        ):
            raise ValueError("Unsupported image dimensions or animation")
        image.verify()
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
        image.load()
        image = ImageOps.exif_transpose(image)
        image.thumbnail((2048, 2048))
        mode = (
            "RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB"
        )
        # Copy pixels into a new image: no EXIF, GPS, ICC, XMP, or text metadata.
        clean = Image.new(mode, image.size)
        clean.paste(image.convert(mode))
        output = io.BytesIO()
        clean.save(output, format="WEBP", quality=85, method=4)
        return output.getvalue()


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    try:
        data = sys.stdin.buffer.read(MAX_UPLOAD_BYTES + 1)
        if not data or len(data) > MAX_UPLOAD_BYTES:
            raise ValueError("Invalid file size")
        sys.stdout.buffer.write(_process(data))
    except Exception:
        sys.exit(1)
