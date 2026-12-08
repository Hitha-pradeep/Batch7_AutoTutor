"""
Minimal vector store used for RAG retrieval.

Uses FAISS (IndexFlatIP over L2-normalized vectors == cosine similarity) when
the `faiss` package is installed. Otherwise falls back to a brute-force numpy
cosine search - for a knowledge base of a few hundred chunks this is fast
enough that the fallback is never a practical problem, and it means the
feature works with zero extra native dependencies.
"""
from typing import Any, Callable, Dict, List

import numpy as np

from .embeddings import hashing_embed, try_ollama_embed

try:
    import faiss  # type: ignore
    _HAS_FAISS = True
except ImportError:
    _HAS_FAISS = False


class VectorStore:
    """One VectorStore = one knowledge domain / namespace (e.g. 'practice',
    'debugging'). Documents are plain dicts; `text_fn` extracts the string to
    embed from each document."""

    def __init__(self, namespace: str):
        self.namespace = namespace
        self.mode: str | None = None  # 'ollama' | 'hash', locked in on first embed
        self.docs: List[Dict[str, Any]] = []
        self.vectors: np.ndarray | None = None
        self._faiss_index = None
        self._built = False

    async def _embed(self, text: str) -> np.ndarray:
        if self.mode is None:
            vec = await try_ollama_embed(text)
            if vec is not None:
                self.mode = "ollama"
                return vec
            self.mode = "hash"
            return hashing_embed(text)
        if self.mode == "ollama":
            vec = await try_ollama_embed(text)
            if vec is not None:
                return vec
            # Ollama went away mid-session - degrade to zero vector rather
            # than mixing dimensionalities, so search just deprioritizes it.
            return np.zeros_like(self.vectors[0]) if self.vectors is not None else hashing_embed(text)
        return hashing_embed(text)

    async def build(self, docs: List[Dict[str, Any]], text_fn: Callable[[Dict[str, Any]], str]) -> None:
        if not docs:
            self.docs, self.vectors, self._built = [], None, True
            return
        self.docs = docs
        vecs = [await self._embed(text_fn(d)) for d in docs]
        self.vectors = np.vstack(vecs).astype("float32")

        if _HAS_FAISS:
            normed = self.vectors / (np.linalg.norm(self.vectors, axis=1, keepdims=True) + 1e-8)
            self._faiss_index = faiss.IndexFlatIP(self.vectors.shape[1])
            self._faiss_index.add(normed)
        self._built = True

    async def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if not self._built or self.vectors is None or len(self.docs) == 0:
            return []
        qvec = await self._embed(query)

        if self._faiss_index is not None:
            qn = qvec / (np.linalg.norm(qvec) + 1e-8)
            scores, idxs = self._faiss_index.search(qn.reshape(1, -1).astype("float32"), min(top_k, len(self.docs)))
            return [self.docs[i] for i in idxs[0] if i != -1]

        # Brute-force cosine similarity fallback.
        doc_norms = np.linalg.norm(self.vectors, axis=1)
        q_norm = np.linalg.norm(qvec)
        denom = doc_norms * q_norm + 1e-8
        sims = (self.vectors @ qvec) / denom
        top_idx = np.argsort(-sims)[: min(top_k, len(self.docs))]
        return [self.docs[i] for i in top_idx]
