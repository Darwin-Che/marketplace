import os
import unittest
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import search_embedding as semantic


class SemanticRelevanceTests(unittest.IsolatedAsyncioTestCase):
    def test_minimum_defaults_and_valid_endpoints(self):
        with patch.dict(os.environ):
            os.environ.pop("SEARCH_EMBEDDING_MIN_SIMILARITY", None)
            self.assertEqual(semantic._minimum_similarity(), 0.25)
            for value, expected in ((" ", 0.25), ("0", 0), (" 0.65 ", 0.65), ("1", 1)):
                with self.subTest(value=value):
                    os.environ["SEARCH_EMBEDDING_MIN_SIMILARITY"] = value
                    self.assertEqual(semantic._minimum_similarity(), expected)

    async def test_invalid_minimum_skips_only_the_vector_retriever(self):
        session = AsyncMock(spec=AsyncSession)
        with (
            patch.dict(os.environ),
            patch.object(semantic, "embeddings_enabled", return_value=True),
            patch.object(semantic, "embed_query") as embed,
        ):
            for value in ("abc", "-0.1", "1.01", "nan", "inf"):
                os.environ["SEARCH_EMBEDDING_MIN_SIMILARITY"] = value
                with self.subTest(value=value), self.assertLogs(semantic.logger):
                    result = await semantic.search_embedding(session, "desk")
                    self.assertEqual(result, [])
        embed.assert_not_awaited()
        session.execute.assert_not_awaited()
        session.scalars.assert_not_awaited()
