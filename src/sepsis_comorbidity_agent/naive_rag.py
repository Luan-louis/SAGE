"""Naive RAG baseline — keyword retrieval + LLM.

Used as one of 4 baselines in the comparison:
  - pure_llm: no retrieval, no rules; LLM answers directly
  - naive_rag: keyword retrieval → top-k chunks → LLM  ← THIS
  - lightrag: graph retrieval → LLM (no rules)
  - full_system: rules + LightRAG + LLM arbiter

This is intentionally simple: BM25-like keyword overlap on evidence_chunks.jsonl.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Iterable

from .paths import EVIDENCE_PATH, resolve_path
from .schemas import EntityA, EntityB, EvidenceChunk


# ============================================================
# Tokenizer (simple, BM25-friendly)
# ============================================================
_TOKEN_RE = re.compile(r"\b[a-z][a-z0-9_+\-/]+\b")


def _tokenize(text: str) -> list[str]:
    """Lowercase + simple word tokenizer; drop stopwords + 1-char tokens."""
    text = text.lower()
    tokens = _TOKEN_RE.findall(text)
    # Minimal English stopword list
    stopwords = {
        "the","and","of","to","in","for","a","an","with","by","on","at","or","is","are",
        "be","was","were","this","that","these","those","as","from","into","than","then",
        "such","may","can","not","no","but","if","when","while","after","before","during",
    }
    return [t for t in tokens if len(t) > 1 and t not in stopwords]


# ============================================================
# BM25 index over evidence chunks
# ============================================================
class BM25Index:
    """Tiny BM25 implementation over EvidenceChunk.text."""

    def __init__(self, chunks: list[dict], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.tokens: list[list[str]] = [_tokenize(c.get("text", "")) for c in chunks]
        self.doc_lens: list[int] = [len(toks) for toks in self.tokens]
        self.avg_len = (sum(self.doc_lens) / len(self.doc_lens)) if self.doc_lens else 0.0

        # term frequency + document frequency
        from collections import Counter
        self.tfs: list[dict[str, int]] = [Counter(toks) for toks in self.tokens]
        df: dict[str, int] = {}
        for tf in self.tfs:
            for term in tf:
                df[term] = df.get(term, 0) + 1
        self.df = df
        self.N = len(chunks)
        self.idf: dict[str, float] = {}
        for term, freq in df.items():
            # BM25+ IDF (always positive)
            self.idf[term] = math.log(1 + (self.N - freq + 0.5) / (freq + 0.5))

    def search(self, query: str, top_k: int = 8) -> list[tuple[float, dict]]:
        """Return list of (score, chunk) ranked by BM25."""
        query_tokens = _tokenize(query)
        if not query_tokens:
            return []
        scores: list[float] = [0.0] * self.N
        for term in query_tokens:
            idf = self.idf.get(term, 0.0)
            for i, tf in enumerate(self.tfs):
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                denom = freq + self.k1 * (1 - self.b + self.b * self.doc_lens[i] / max(self.avg_len, 1))
                scores[i] += idf * (freq * (self.k1 + 1)) / denom
        ranked = sorted(enumerate(scores), key=lambda x: -x[1])
        return [(score, self.chunks[i]) for i, score in ranked[:top_k] if score > 0]


# ============================================================
# Lazy global index (loaded once per process)
# ============================================================
_INDEX_CACHE: dict[str, BM25Index] = {}


def load_index(evidence_path: str | Path = EVIDENCE_PATH) -> BM25Index:
    """Load + cache BM25 index over evidence chunks."""
    path = resolve_path(evidence_path, EVIDENCE_PATH)
    path_str = str(path)
    if path_str not in _INDEX_CACHE:
        if not path.exists():
            raise FileNotFoundError("Evidence library is not available.")
        chunks = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    chunks.append(json.loads(line))
        _INDEX_CACHE[path_str] = BM25Index(chunks)
    return _INDEX_CACHE[path_str]


# ============================================================
# Naive RAG query
# ============================================================
def naive_rag_retrieve(
    entity_a: EntityA,
    entity_b: EntityB,
    patient_factors: list[str] | None = None,
    top_k: int = 8,
    evidence_path: str | Path = EVIDENCE_PATH,
) -> list[dict]:
    """Retrieve top-k evidence chunks by keyword search.

    Query is built from entity names + flags + patient factors.
    """
    # Baseline query intentionally uses only names + generic task terms.
    # Do not include curated registry flags; those are part of the proposed
    # SAGE system knowledge and would leak expert annotations into naive_rag.
    query_parts = [
        entity_a.primary_name,
        entity_b.primary_name,
        "sepsis risk contraindication treatment adjustment",
    ]
    if patient_factors:
        query_parts.extend(patient_factors)
    query = " ".join(query_parts)

    idx = load_index(evidence_path)
    return idx.search(query, top_k=top_k)
