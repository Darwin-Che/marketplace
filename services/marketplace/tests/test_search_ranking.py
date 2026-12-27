import unittest
from uuid import uuid4

from app.search_ranking import reciprocal_rank_fusion


class SearchRankingTests(unittest.TestCase):
    def test_consensus_beats_single_source_and_ties_prefer_keywords(self):
        a, b, c = uuid4(), uuid4(), uuid4()
        self.assertEqual(reciprocal_rank_fusion([a, b], [c, b]), [b, a, c])

    def test_deduplication_and_missing_retrievers(self):
        a, b = uuid4(), uuid4()
        self.assertEqual(reciprocal_rank_fusion([a, b, b], []), [a, b])
        self.assertEqual(reciprocal_rank_fusion([], [b, a]), [b, a])
        self.assertEqual(reciprocal_rank_fusion([], []), [])
