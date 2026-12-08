"""
Planner Agent - the first step of every pipeline.

Its job is small but real: look at the page + task + raw user input and
decide (a) what query to hand the Retriever Agent so RAG pulls back the most
relevant knowledge, and (b) which specialized agents should run and in what
order for this task. Keeping this as its own agent (rather than hardcoding
the query inline in each router) means the retrieval strategy for a task can
evolve without touching the specialized agents or the API layer.
"""
from .base import Agent, AgentContext

# task -> ordered list of specialized agent names the pipeline should run.
# The orchestrator (pipeline.py) maps these names to actual Agent instances.
_PLANS = {
    ("practice", "explain"): ["problem_explainer"],
    ("practice", "hint"): ["hint_agent"],
    ("practice", "solution"): ["solution_agent"],
    ("debugging", "analyze"): ["bug_detector", "fix_suggester", "bug_explainer"],
    ("understanding", "explain"): ["code_analyzer", "complexity_agent", "simplifier"],
    ("quiz", "generate"): ["difficulty_adapter", "question_generator"],
    ("quiz", "evaluate"): ["evaluator_agent"],
}


class PlannerAgent(Agent):
    name = "planner"

    async def run(self, ctx: AgentContext) -> AgentContext:
        plan = _PLANS.get((ctx.page, ctx.task), [])

        query = self._build_query(ctx)

        self._write(ctx, {"plan": plan, "retrieval_query": query})
        ctx.blackboard["retrieval_query"] = query  # convenience top-level key
        return ctx

    @staticmethod
    def _build_query(ctx: AgentContext) -> str:
        ui = ctx.user_input
        if ctx.page == "practice":
            return " ".join(
                str(ui.get(k, "")) for k in ("topic", "title", "statement", "language")
            ).strip() or "coding problem"
        if ctx.page == "debugging":
            # First ~400 chars of the code is plenty of signal for retrieval
            # and keeps the embedding call cheap.
            return f"{ui.get('language', '')} bug: {str(ui.get('buggy_code', ''))[:400]}"
        if ctx.page == "understanding":
            return f"{ui.get('language', '')} code: {str(ui.get('code', ''))[:400]}"
        if ctx.page == "quiz":
            return f"{ui.get('language', '')} {ui.get('topic', '')} {ui.get('question_type', '')}".strip()
        return ""
