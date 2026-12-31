import re

from rank_bm25 import BM25Okapi

STOPWORDS = frozenset(
    "a an and any are be been but by can could do does for from get has have how i if in into is it its of on "
    "or project happens happen that the their them there this to use used uses user using was what when where "
    "which who why will with would application app code example".split()
)


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            return word[: -len(suffix)]
    return word


def tokenize(text: str):
    """Whole identifiers plus their snake_case and camelCase parts, lightly stemmed."""
    tokens = []
    for word in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text):
        parts = re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|_|$)|[A-Z]?[a-z]+|[A-Z]+|\d+", word)
        lowered = word.lower()
        if len(parts) > 1:
            tokens.append(lowered)
        for part in parts or [lowered]:
            part = part.lower()
            if part not in STOPWORDS:
                tokens.append(_stem(part))
    return tokens


class BM25Index:
    def __init__(self, chunks):
        self.chunks = chunks
        corpus = [
            tokenize(" ".join([chunk["path"], chunk["symbol"] or "", chunk["text"]]))
            for chunk in chunks
        ]
        self.index = BM25Okapi(corpus) if corpus else None

    def search(self, question: str, top_k: int = 10):
        if not self.index:
            return []
        scores = self.index.get_scores(tokenize(question))
        ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)
        return [self.chunks[i] for i, _ in ranked[:top_k]]
