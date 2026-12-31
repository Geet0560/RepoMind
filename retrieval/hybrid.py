def reciprocal_rank_fusion(*rankings: list[dict], k: int = 60, top_k: int = 10):
    scores = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            chunk_id = chunk["chunk_id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    chunks_by_id = {
        chunk["chunk_id"]: chunk
        for ranking in rankings
        for chunk in ranking
    }
    return [
        chunks_by_id[chunk_id]
        for chunk_id, _ in sorted(scores.items(), key=lambda item: item[1], reverse=True)[:top_k]
    ]
