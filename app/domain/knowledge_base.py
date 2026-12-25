"""Hybrid RAG knowledge-base loader and retriever (BM25 + local vector similarity).

No external API or paid model is required to run locally or in CI. The Embedder
Protocol allows swapping in OpenAI, Cohere, Ollama, or pgvector embeddings later.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "what",
        "when",
        "where",
        "who",
        "with",
    }
)


def tokenize(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS]


@dataclass(frozen=True)
class KnowledgeChunk:
    doc_id: str
    title: str
    section: str
    content: str

    @property
    def citation(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.section.lower()).strip("-")
        return f"{self.doc_id}#{slug}" if slug else self.doc_id


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: KnowledgeChunk
    score: float
    bm25_score: float
    vector_score: float


class Embedder(Protocol):
    def embed(self, text: str) -> dict[str, float]: ...


class HashedNgramEmbedder:
    """Deterministic L2-normalized term + bigram sparse vector embedder."""

    def embed(self, text: str) -> dict[str, float]:
        tokens = tokenize(text)
        if not tokens:
            return {}
        features = list(tokens)
        features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))
        counts = Counter(features)
        norm = math.sqrt(sum(v * v for v in counts.values())) or 1.0
        return {k: v / norm for k, v in counts.items()}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(val * b.get(key, 0.0) for key, val in a.items())


def _flush_chunk(
    chunks: list[KnowledgeChunk],
    *,
    doc_id: str,
    title: str,
    section: str,
    buffer: list[str],
) -> None:
    body = "\n".join(buffer).strip()
    if body:
        chunks.append(
            KnowledgeChunk(
                doc_id=doc_id,
                title=title,
                section=section,
                content=body,
            )
        )


def load_markdown_chunks(directory: Path) -> list[KnowledgeChunk]:
    """Split markdown SOP documents by H2 (##) sections into retrievable chunks."""
    if not directory.exists():
        return []

    chunks: list[KnowledgeChunk] = []
    for path in sorted(directory.glob("*.md")):
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            continue
        doc_id = path.stem
        title = doc_id
        section = "Overview"
        buffer: list[str] = []

        for line in raw.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
            elif line.startswith("## "):
                _flush_chunk(chunks, doc_id=doc_id, title=title, section=section, buffer=buffer)
                section = line[3:].strip()
                buffer = []
            else:
                buffer.append(line)
        _flush_chunk(chunks, doc_id=doc_id, title=title, section=section, buffer=buffer)
    return chunks


class HybridKnowledgeRetriever:
    """Combines BM25 lexical scoring with cosine vector similarity."""

    def __init__(
        self,
        chunks: list[KnowledgeChunk],
        *,
        embedder: Embedder | None = None,
        bm25_weight: float = 0.55,
        vector_weight: float = 0.45,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.chunks = chunks
        self.embedder = embedder or HashedNgramEmbedder()
        self.bm25_weight = bm25_weight
        self.vector_weight = vector_weight
        self.k1 = k1
        self.b = b

        self._doc_tokens = [tokenize(f"{c.title} {c.section} {c.content}") for c in self.chunks]
        self._doc_freqs: list[Counter[str]] = [Counter(toks) for toks in self._doc_tokens]
        self._doc_lens = [len(toks) for toks in self._doc_tokens]
        self._avg_len = (sum(self._doc_lens) / len(self._doc_lens)) if self._doc_lens else 1.0
        self._vectors = [
            self.embedder.embed(f"{c.title} {c.section} {c.content}") for c in self.chunks
        ]

        df: Counter[str] = Counter()
        for freq in self._doc_freqs:
            for term in freq:
                df[term] += 1
        n_docs = len(self.chunks) or 1
        self._idf = {
            term: math.log(1.0 + (n_docs - count + 0.5) / (count + 0.5))
            for term, count in df.items()
        }

    def _bm25(self, query_tokens: list[str], doc_idx: int) -> float:
        freq = self._doc_freqs[doc_idx]
        doc_len = self._doc_lens[doc_idx]
        score = 0.0
        for term in query_tokens:
            tf = freq.get(term, 0)
            if tf == 0:
                continue
            idf = self._idf.get(term, 0.0)
            denom = tf + self.k1 * (1.0 - self.b + self.b * (doc_len / self._avg_len))
            score += idf * ((tf * (self.k1 + 1.0)) / denom)
        return score

    def search(
        self,
        query: str,
        *,
        top_k: int = 3,
        min_score: float = 0.12,
    ) -> list[RetrievedChunk]:
        query_tokens = tokenize(query)
        if not query_tokens or not self.chunks:
            return []

        query_vec = self.embedder.embed(query)
        raw_bm25 = [self._bm25(query_tokens, i) for i in range(len(self.chunks))]
        max_bm25 = max(raw_bm25) or 1.0

        results: list[RetrievedChunk] = []
        for idx, chunk in enumerate(self.chunks):
            bm25_norm = raw_bm25[idx] / max_bm25 if raw_bm25[idx] > 0 else 0.0
            vec_score = _cosine(query_vec, self._vectors[idx])
            combined = self.bm25_weight * bm25_norm + self.vector_weight * vec_score
            if combined >= min_score and (raw_bm25[idx] > 0 or vec_score > 0.05):
                results.append(
                    RetrievedChunk(
                        chunk=chunk,
                        score=round(combined, 4),
                        bm25_score=round(bm25_norm, 4),
                        vector_score=round(vec_score, 4),
                    )
                )

        results.sort(key=lambda item: item.score, reverse=True)
        return results[:top_k]


DEFAULT_KB_DIR = Path(__file__).resolve().parents[2] / "docs" / "knowledge_base"


def build_default_retriever(kb_dir: Path | None = None) -> HybridKnowledgeRetriever:
    return HybridKnowledgeRetriever(load_markdown_chunks(kb_dir or DEFAULT_KB_DIR))
