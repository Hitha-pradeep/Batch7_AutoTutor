"""
Embedding provider for the RAG layer.

Primary path: Ollama's /api/embeddings endpoint (offline, same host as llm.py),
using an embedding-capable model such as `nomic-embed-text`. If that model
hasn't been pulled / Ollama can't be reached, we fall back to a deterministic
local hashing vectorizer (pure numpy, no downloads) so the RAG pipeline still
works out of the box.

A single VectorStore always uses ONE mode for its whole lifetime (decided on
its first embed call) so query vectors and document vectors stay comparable.
"""
import hashlib
import re
from typing import Optional

import httpx
import numpy as np

OLLAMA_EMBED_URL = "http://ollama:11434/api/embeddings"
EMBED_MODEL = "nomic-embed-text"
HASH_DIM = 384  # arbitrary fixed dimensionality for the offline fallback

_TOKEN_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{1,}")

_EMBED_TIMEOUT = httpx.Timeout(15.0, connect=5.0)


async def try_ollama_embed(text: str, model: str = EMBED_MODEL) -> Optional[np.ndarray]:
    """Returns an embedding vector from Ollama, or None if unavailable."""
    try:
        async with httpx.AsyncClient(timeout=_EMBED_TIMEOUT) as client:
            resp = await client.post(OLLAMA_EMBED_URL, json={"model": model, "prompt": text})
            resp.raise_for_status()
            data = resp.json()
            vec = data.get("embedding")
            if vec:
                return np.asarray(vec, dtype="float32")
    except Exception:
        return None
    return None


def hashing_embed(text: str, dim: int = HASH_DIM) -> np.ndarray:
    """Deterministic bag-of-words hashing vector (a lightweight stand-in for
    a real embedding model). Tokens hash into buckets; bucket counts form the
    vector, L2-normalized. Same text always maps to the same vector, and
    texts sharing vocabulary end up with higher cosine similarity - good
    enough for a small, domain-specific knowledge base."""
    vec = np.zeros(dim, dtype="float32")
    tokens = _TOKEN_RE.findall(text.lower())
    for tok in tokens:
        idx = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % dim
        vec[idx] += 1.0
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 0 else vec
