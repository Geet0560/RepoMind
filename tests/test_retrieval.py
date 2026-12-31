from retrieval.bm25 import BM25Index
from retrieval.hybrid import reciprocal_rank_fusion


def test_bm25_and_rrf_find_exact_symbol():
    chunks = [
        {"chunk_id": "1", "path": "auth.py", "symbol": "refresh_token", "text": "def refresh_token(): expire"},
        {"chunk_id": "2", "path": "other.py", "symbol": "other", "text": "unrelated"},
    ]
    ranking = BM25Index(chunks).search("refresh_token expire", top_k=1)
    assert ranking[0]["chunk_id"] == "1"
    fused = reciprocal_rank_fusion(ranking, ranking, top_k=1)
    assert fused[0]["symbol"] == "refresh_token"
