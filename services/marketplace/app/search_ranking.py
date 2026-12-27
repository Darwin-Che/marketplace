"""Combine independently scored results by rank, using stable tie breaks."""

from uuid import UUID


def reciprocal_rank_fusion(*rankings: list[UUID]) -> list[UUID]:
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        # A listing gets at most one vote per retriever. Ranks start at one.
        for rank, listing_id in enumerate(dict.fromkeys(ranking), 1):
            scores[listing_id] = scores.get(listing_id, 0.0) + 1 / (60 + rank)
    # Stable sorting gives the first retriever (BM25) priority on equal scores.
    return sorted(scores, key=scores.__getitem__, reverse=True)
