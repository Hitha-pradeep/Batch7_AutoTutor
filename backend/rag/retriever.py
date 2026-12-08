"""
RAG retrieval layer.

Loads the JSON knowledge base for each domain (practice, debugging,
understanding, quiz), chunks it (each JSON record is already a natural
chunk), embeds it into a VectorStore, and exposes retrieve(namespace, query,
top_k) for the agent pipeline to call.

Stores are built lazily on first use and cached in-process (module-level
singletons) so the (cheap) embedding work happens once per server run, not
once per request.
"""
import asyncio
import json
import os
from typing import Any, Dict, List

from .vector_store import VectorStore

_KB_DIR = os.path.join(os.path.dirname(__file__), "knowledge")

# namespace -> (json filename, function producing the text to embed for a doc)
_DOMAINS = {
    "practice": (
        "coding_problems.json",
        lambda d: f"{d.get('title', '')} {d.get('topic', '')} {d.get('pattern', '')} {d.get('statement', '')} {d.get('approach', '')}",
    ),
    "debugging": (
        "bug_patterns.json",
        lambda d: f"{d.get('language', '')} {d.get('bug_type', '')} {d.get('symptom', '')} {d.get('typical_cause', '')}",
    ),
    "understanding": (
        "cs_concepts.json",
        lambda d: f"{d.get('topic', '')} {d.get('concept', '')} {d.get('explanation', '')}",
    ),
    "quiz": (
        "quiz_bank.json",
        lambda d: f"{d.get('language', '')} {d.get('topic', '')} {d.get('concept_note', '')}",
    ),
}

_stores: Dict[str, VectorStore] = {}
_build_locks: Dict[str, asyncio.Lock] = {name: asyncio.Lock() for name in _DOMAINS}


def _load_docs(filename: str) -> List[Dict[str, Any]]:
    path = os.path.join(_KB_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


async def _get_store(namespace: str) -> VectorStore:
    if namespace not in _DOMAINS:
        raise ValueError(f"Unknown RAG namespace: {namespace}")
    if namespace in _stores:
        return _stores[namespace]
    async with _build_locks[namespace]:
        # Re-check after acquiring the lock in case another request built it
        # while we were waiting.
        if namespace in _stores:
            return _stores[namespace]
        filename, text_fn = _DOMAINS[namespace]
        docs = _load_docs(filename)
        store = VectorStore(namespace)
        await store.build(docs, text_fn)
        _stores[namespace] = store
        return store


async def warm_up() -> None:
    """Optionally called on app startup to build every index eagerly, so the
    first real request isn't slowed down by index construction. Safe to skip
    - indexes build lazily on first use either way."""
    for namespace in _DOMAINS:
        await _get_store(namespace)


async def retrieve(namespace: str, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    """Top-k most relevant knowledge base entries for `query` in `namespace`."""
    store = await _get_store(namespace)
    return await store.search(query, top_k=top_k)
