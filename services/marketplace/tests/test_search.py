import unittest
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import search
from app.search_embeddings import EmbeddingError
from test_listings import example_listing


class SearchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = AsyncMock(spec=AsyncSession)
        self.semantic = self.enterContext(patch.object(search, "search_embedding"))
        self.lexical = self.enterContext(patch.object(search, "search_bm25"))

    async def test_filter_before_paging_and_restore_relevance_order(self):
        a, b, c = example_listing(), example_listing(), example_listing()
        self.lexical.return_value = [a.id, b.id]
        self.semantic.return_value = [c.id, b.id]
        # b was hidden after ranking. The hydration query can return arbitrary order.
        self.session.scalars.side_effect = [[c.id, a.id], [c, a]]
        result = await search.search_listings(self.session, "reading", 2, 0)
        self.assertEqual([item.id for item in result.items], [str(a.id), str(c.id)])
        self.assertEqual(result.total, 2)

    async def test_model_failure_keeps_keyword_results_and_page_total(self):
        item = example_listing()
        self.lexical.return_value = [item.id]
        self.semantic.side_effect = EmbeddingError("unreachable")
        self.session.scalars.return_value = [item.id]
        result = await search.search_listings(self.session, "chair", 1, 1)
        self.assertEqual(result.total, 1)
        self.assertEqual(result.items, [])
        self.session.scalars.assert_awaited_once()

    async def test_no_candidates_skip_hydration(self):
        self.lexical.return_value = []
        self.semantic.return_value = []
        result = await search.search_listings(self.session, "no match", 20, 0)
        self.assertEqual(result.total, 0)
        self.session.scalars.assert_not_awaited()
