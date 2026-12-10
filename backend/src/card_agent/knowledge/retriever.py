"""Hybrid retrieval: BM25 for exact terms, embeddings for paraphrase, fused by rank."""

import logging
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import numpy as np

from card_agent.knowledge.ingest import Passage, PassageStatus

log = logging.getLogger(__name__)
RRF_K = 60


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> np.ndarray: ...


class LocalEmbedder:
    """Runs on the host: no customer question leaves the bank to be embedded."""

    def __init__(self, cache_dir: Path, model: str = "BAAI/bge-small-en-v1.5") -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model, cache_dir=str(cache_dir))

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        return np.array(list(self._model.embed(list(texts))))


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float
    keyword_rank: int | None
    semantic_rank: int | None


@dataclass(frozen=True)
class SearchResult:
    hits: list[Hit] = field(default_factory=list)
    withheld: list[Hit] = field(default_factory=list)


class HybridRetriever:
    def __init__(self, passages: Sequence[Passage], embedder: Embedder | None) -> None:
        self.passages = list(passages)
        self._bm25 = _BM25([_tokens(p.searchable_text) for p in self.passages])
        self._embedder = embedder
        self._vectors = (
            _unit(embedder.embed([p.searchable_text for p in self.passages])) if embedder else None
        )
        self._embed_query = lru_cache(maxsize=1024)(self._embed_query_uncached)

    @property
    def mode(self) -> str:
        return "hybrid" if self._embedder else "keyword_only"

    def search(self, query: str, top_k: int) -> SearchResult:
        ranked = self.rank(query)
        active = [h for h in ranked if h.passage.status is PassageStatus.ACTIVE][:top_k]
        # Anything that would have made the cut on relevance, but is not usable as policy.
        withheld = [h for h in ranked[:top_k] if h.passage.status is not PassageStatus.ACTIVE]
        return SearchResult(active, withheld)

    def rank(self, query: str) -> list[Hit]:
        """Reciprocal rank fusion. Ranks fuse cleanly; BM25 and cosine scores do not."""
        keyword = _ranks(self._bm25.scores(_tokens(query)), drop_zero=True)
        semantic: dict[int, int] = {}
        if self._vectors is not None:
            semantic = _ranks(self._vectors @ self._embed_query(query))
        hits = [
            Hit(
                self.passages[i],
                sum(1 / (RRF_K + r[i]) for r in (keyword, semantic) if i in r),
                keyword.get(i),
                semantic.get(i),
            )
            for i in keyword.keys() | semantic.keys()
        ]
        return sorted(hits, key=lambda h: (-h.score, h.passage.id))

    def _embed_query_uncached(self, query: str) -> np.ndarray:
        assert self._embedder is not None
        return _unit(self._embedder.embed([query]))[0]


class _BM25:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self._counts = [Counter(d) for d in documents]
        self._lengths = [len(d) for d in documents]
        self._average = sum(self._lengths) / max(len(documents), 1)
        self._k1, self._b = k1, b
        frequency = Counter(term for counts in self._counts for term in counts)
        n = len(documents)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in frequency.items()}

    def scores(self, query: list[str]) -> np.ndarray:
        result = np.zeros(len(self._counts))
        for i, counts in enumerate(self._counts):
            norm = self._k1 * (1 - self._b + self._b * self._lengths[i] / self._average)
            for term in query:
                if tf := counts.get(term):
                    result[i] += self._idf[term] * tf * (self._k1 + 1) / (tf + norm)
        return result


_STOPWORDS = frozenset(
    """a an and are at be by can do for from have how i if in is it me my of on or that the this
    to was what when why will with would you your not no""".split()
)


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+(?:\.\d+)?", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in _STOPWORDS]


def _ranks(scores: np.ndarray, drop_zero: bool = False) -> dict[int, int]:
    order = [int(i) for i in np.argsort(-scores, kind="stable") if scores[i] > 0 or not drop_zero]
    return {index: rank for rank, index in enumerate(order, start=1)}


def _unit(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)
