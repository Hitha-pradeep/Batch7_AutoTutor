from rag.retriever import retrieve

from .base import Agent, AgentContext

# page -> RAG namespace (see rag/retriever.py's _DOMAINS)
_NAMESPACE = {
    "practice": "practice",
    "debugging": "debugging",
    "understanding": "understanding",
    "quiz": "quiz",
}


class RetrieverAgent(Agent):
    name = "retriever"

    def __init__(self, top_k: int = 3):
        self.top_k = top_k

    async def run(self, ctx: AgentContext) -> AgentContext:
        namespace = _NAMESPACE.get(ctx.page)
        query = ctx.blackboard.get("retrieval_query", "")
        results = await retrieve(namespace, query, top_k=self.top_k) if namespace and query else []
        ctx.retrieved = results
        self._write(ctx, results)
        return ctx


def format_context(retrieved) -> str:
    """Render retrieved knowledge base entries as a compact text block to
    splice into an LLM prompt. Shared by every specialized agent so the
    formatting stays consistent."""
    if not retrieved:
        return "(no closely related reference material found)"
    lines = []
    for i, item in enumerate(retrieved, 1):
        # Each domain's docs have different fields; just render whatever's
        # there aside from the id, in a stable "key: value" form.
        parts = [f"{k}: {v}" for k, v in item.items() if k != "id" and v]
        lines.append(f"[{i}] " + " | ".join(parts))
    return "\n".join(lines)
