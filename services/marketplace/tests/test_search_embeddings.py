import json
import os
import unittest
from unittest.mock import patch

from app.search_embeddings import (
    EmbeddingError,
    embed_listing,
    embed_query,
    embeddings_enabled,
)


class EmbeddingProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "SEARCH_EMBEDDING_BASE_URL": "http://localhost:8001/v1/",
                    "SEARCH_EMBEDDING_MODEL": "local-model",
                    "SEARCH_EMBEDDING_API_KEY": "",
                },
            )
        )
        self.open = self.enterContext(patch("app.search_embeddings.urlopen"))
        self.response = self.open.return_value.__enter__.return_value
        self.reply([1] + [0] * 383)

    def reply(self, vector):
        payload = {"data": [{"embedding": vector}]}
        self.response.read.return_value = json.dumps(payload).encode()

    async def test_endpoint_and_model_are_both_required(self):
        for name in ("SEARCH_EMBEDDING_BASE_URL", "SEARCH_EMBEDDING_MODEL"):
            with self.subTest(name=name), patch.dict(os.environ, {name: " "}):
                self.assertFalse(embeddings_enabled())
                with self.assertRaises(EmbeddingError):
                    await embed_query("lamp")
        self.open.assert_not_called()

    async def test_listing_with_and_without_description(self):
        for description, expected in ((None, "lamp"), (" red ", "lamp\nred")):
            with self.subTest(description=description):
                vector = await embed_listing(" lamp ", description)
                self.assertEqual(vector, [1.0] + [0.0] * 383)
                request = self.open.call_args.args[0]
                self.assertEqual(
                    request.full_url, "http://localhost:8001/v1/embeddings"
                )
                self.assertEqual(request.get_method(), "POST")
                self.assertIsNone(request.get_header("Authorization"))
                self.assertEqual(
                    json.loads(request.data),
                    {"model": "local-model", "input": expected},
                )

    async def test_query_passes_optional_key_and_short_timeout(self):
        os.environ["SEARCH_EMBEDDING_API_KEY"] = "test-key"
        await embed_query(" lamp ")
        request = self.open.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertEqual(json.loads(request.data)["input"], "lamp")
        self.assertLessEqual(self.open.call_args.kwargs["timeout"], 2.5)

    async def test_rejects_invalid_vectors(self):
        for bad in (None, [], [1] * 385, [0] * 384):
            self.reply(bad)
            with self.assertRaises(EmbeddingError):
                await embed_query("lamp")
        for value in (float("nan"), float("inf"), 1e100, True, "0.1", None):
            with self.subTest(value=value):
                self.reply([value] + [1] * 383)
                with self.assertRaises(EmbeddingError):
                    await embed_query("lamp")

    async def test_malformed_responses_and_timeouts_are_provider_errors(self):
        for response in (b"bad JSON", b'{"data":[]}', b"{}"):
            self.response.read.return_value = response
            with self.assertRaises(EmbeddingError):
                await embed_query("lamp")
        self.open.side_effect = TimeoutError()
        with self.assertRaises(EmbeddingError):
            await embed_query("lamp")
