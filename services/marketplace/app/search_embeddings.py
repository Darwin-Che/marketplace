"""Optional OpenAI-compatible embeddings. No endpoint is contacted by default."""

import asyncio
import json
import math
import os
from http.client import HTTPException
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

DIMENSIONS = 384


class EmbeddingError(RuntimeError):
    """The configured model could not produce a usable vector."""


def embeddings_enabled() -> bool:
    return bool(
        os.getenv("SEARCH_EMBEDDING_BASE_URL", "").strip()
        and os.getenv("SEARCH_EMBEDDING_MODEL", "").strip()
    )


def _request(value: str, timeout: float) -> list[float]:
    base = os.environ["SEARCH_EMBEDDING_BASE_URL"].strip().rstrip("/")
    model = os.environ["SEARCH_EMBEDDING_MODEL"].strip()
    endpoint = urlsplit(base)
    if endpoint.scheme not in ("http", "https") or not endpoint.hostname:
        raise EmbeddingError("Invalid embedding endpoint")

    request = Request(
        f"{base}/embeddings",
        data=json.dumps({"model": model, "input": value}).encode(),
        headers={"Content-Type": "application/json"},
    )
    key = os.getenv("SEARCH_EMBEDDING_API_KEY", "").strip()
    if key:
        request.add_unredirected_header("Authorization", f"Bearer {key}")
    with urlopen(request, timeout=timeout) as response:
        body = json.loads(response.read(65536))

    values = body["data"][0]["embedding"]
    if not isinstance(values, list) or len(values) != DIMENSIONS:
        raise EmbeddingError(f"Expected a {DIMENSIONS}-dimensional vector")
    if any(type(number) not in (int, float) for number in values):
        raise EmbeddingError("Expected numeric vector elements")
    vector = [float(number) for number in values]
    # pgvector stores float32, and cosine distance is undefined for zero vectors.
    if not all(math.isfinite(n) and abs(n) <= 3.4028235e38 for n in vector):
        raise EmbeddingError("Invalid vector element")
    if all(abs(n) < 1.4e-45 for n in vector):
        raise EmbeddingError("Zero vector cannot be used for cosine distance")
    return vector


async def _embed(value: str, timeout: float) -> list[float]:
    if not embeddings_enabled():
        raise EmbeddingError("No embedding provider configured")
    try:
        # Bound both the individual socket operations and the overall wait.
        async with asyncio.timeout(timeout):
            return await asyncio.to_thread(_request, value, timeout)
    except (
        OSError,
        HTTPException,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
    ) as exc:
        raise EmbeddingError("Could not retrieve a valid embedding") from exc


async def embed_listing(title: str, description: str | None) -> list[float]:
    text = f"{title.strip()}\n{(description or '').strip()}".strip()
    return await _embed(text, timeout=15)


async def embed_query(query: str) -> list[float]:
    return await _embed(query.strip(), timeout=2.5)
