"""Ranking, context selection and repository facts given to the model."""

import re

from retrieval.bm25 import STOPWORDS, BM25Index, tokenize
from retrieval.hybrid import reciprocal_rank_fusion
from retrieval.vector import dense_ranking

CANDIDATES = 60
# Above this many chunks, embeddings only rerank keyword candidates to keep CPU time bounded.
DENSE_LIMIT = 500
DENSE_POOL = 250


class Searcher:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.bm25 = BM25Index(chunks)

    def rank(self, query: str, top_k: int = CANDIDATES, dense: bool = True) -> list[dict]:
        if not self.chunks:
            return []
        lexical = self.bm25.search(query, top_k=len(self.chunks))
        pool = self.chunks if len(self.chunks) <= DENSE_LIMIT else lexical[:DENSE_POOL]
        semantic = dense_ranking(query, pool) if dense else []
        fused = reciprocal_rank_fusion(lexical[:200], semantic[:200], top_k=400)
        # Implementation answers "how does it work"; tests and docs only when asked for.
        wants_tests = bool(re.search(r"\btest", query, re.I))
        wants_docs = bool(re.search(r"\b(readme|document|config|dependenc|install|setup|deploy)", query, re.I))

        def prior(chunk: dict) -> float:
            if chunk.get("is_test") and not wants_tests:
                return 0.45
            if chunk.get("kind") == "doc" and not wants_docs:
                return 0.6
            return 1.0

        scores = {c["chunk_id"]: prior(c) / (60 + rank) for rank, c in enumerate(fused, start=1)}
        return sorted(fused, key=lambda c: -scores[c["chunk_id"]])[:top_k]


def fits_entirely(chunks: list[dict], budget: int) -> list[dict] | None:
    """For small repositories, every source chunk; absence can then be established."""
    source = [c for c in chunks if not c.get("is_test") and c.get("kind") != "doc"]
    total = sum(len(c["source"]) for c in source)
    return source if source and total <= budget else None


def select(ranked: list[dict], budget: int, per_file: int = 6) -> list[dict]:
    """Takes ranked chunks until the character budget is used, skipping overlaps."""
    chosen: list[dict] = []
    used = 0
    counts: dict[str, int] = {}
    for chunk in ranked:
        size = len(chunk["source"])
        overlapping = any(
            chunk["path"] == other["path"]
            and min(chunk["end_line"], other["end_line"]) - max(chunk["start_line"], other["start_line"]) + 1
            > 0.5 * (chunk["end_line"] - chunk["start_line"] + 1)
            for other in chosen
        )
        if overlapping or used + size > budget or counts.get(chunk["path"], 0) >= per_file:
            continue
        chosen.append(chunk)
        used += size
        counts[chunk["path"]] = counts.get(chunk["path"], 0) + 1
    return chosen


def term_search(question: str, chunks: list[dict], limit: int = 8) -> str:
    """Where the question's words occur anywhere in the code, like a grep."""
    words = [w for w in dict.fromkeys(re.findall(r"[A-Za-z_]{4,}", question.lower())) if w not in STOPWORDS]
    files: dict[str, set[str]] = {}
    for chunk in chunks:
        for token in set(tokenize(chunk["source"])):
            files.setdefault(token, set()).add(chunk["path"])
    lines = []
    for word in words[:limit]:
        stems = tokenize(word)
        if not stems:
            continue
        hits = sorted(files.get(stems[-1], set()), key=lambda p: (p.startswith("test"), p))
        where = f": {', '.join(hits[:4])}{' ...' if len(hits) > 4 else ''}" if hits else ""
        lines.append(f"'{word}' appears in {len(hits)} file(s){where}")
    return "\n".join(lines)


def repository_map(chunks: list[dict], focus: list[str], budget: int) -> str:
    """File and definition names, so the model knows what exists beyond the excerpts."""
    symbols: dict[str, list[str]] = {}
    for chunk in chunks:
        names = symbols.setdefault(chunk["path"], [])
        if chunk["symbol"] and chunk["symbol"] not in names:
            names.append(chunk["symbol"])
    ordered = sorted(symbols, key=lambda p: (p not in focus, p.startswith("test") or "/test" in p, p.count("/"), p))
    lines, used, listed = [], 0, 0
    for path in ordered:
        names = symbols[path]
        line = f"{path}: {', '.join(names[:12])}{' ...' if len(names) > 12 else ''}" if names else path
        if used + len(line) > budget:
            if used + len(path) > budget:
                break
            line = path
        lines.append(line)
        used += len(line) + 1
        listed += 1
    if listed < len(ordered):
        lines.append(f"... and {len(ordered) - listed} more files")
    return "\n".join(lines)
