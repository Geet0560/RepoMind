"""Local embedding search. Falls back to keyword search if the model is unavailable."""

import hashlib
import logging
import threading

import numpy as np

from app.config import get_settings

logger = logging.getLogger("repomind.retrieval")
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_CACHED = 20_000

_model = None
_lock = threading.Lock()
_cache: dict[str, np.ndarray] = {}


def _load():
    global _model
    name = get_settings().embedding_model
    if not name:
        return None
    with _lock:
        if _model is None:
            try:
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(name)
            except Exception:
                logger.warning("Embedding model %s could not be loaded", name, exc_info=True)
                _model = False
    return _model or None


def dense_ranking(question: str, chunks: list[dict]) -> list[dict]:
    """Chunks ordered by cosine similarity to the question; empty if unavailable."""
    model = _load()
    if model is None or not chunks:
        return []
    keys = [hashlib.sha1(chunk["text"].encode("utf-8")).hexdigest() for chunk in chunks]
    with _lock:
        missing = [i for i, key in enumerate(keys) if key not in _cache]
        if missing:
            if len(_cache) + len(missing) > MAX_CACHED:
                _cache.clear()
                missing = list(range(len(chunks)))
            vectors = model.encode(
                [chunks[i]["text"][:1600] for i in missing],
                batch_size=32, normalize_embeddings=True, show_progress_bar=False,
            )
            _cache.update({keys[i]: vector for i, vector in zip(missing, vectors)})
        matrix = np.stack([_cache[key] for key in keys])
        query = model.encode([QUERY_PREFIX + question], normalize_embeddings=True, show_progress_bar=False)[0]
    return [chunks[i] for i in np.argsort(-(matrix @ query), kind="stable")]
