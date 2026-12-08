"""
Generic Evaluator Agent - the last step of every pipeline
(Planner -> Retriever -> Specialized Agents -> Evaluator -> Final Response).

This is deliberately NOT another LLM call: its job is to combine what the
specialized agents already produced into one coherent response, run a few
cheap consistency checks, and attach RAG provenance (which knowledge base
entries were used) so the final response is explainable. Adding a second LLM
pass here would just add latency without new information - the specialized
agents already did the reasoning.
"""
from .base import Agent, AgentContext


class ResponseEvaluatorAgent(Agent):
    name = "final_evaluator"

    async def run(self, ctx: AgentContext) -> AgentContext:
        plan = ctx.blackboard.get("planner", {}).get("plan", [])
        merged: dict = {}
        warnings = []

        for agent_name in plan:
            output = ctx.blackboard.get(agent_name)
            if output is None:
                warnings.append(f"{agent_name} did not produce output")
                continue
            if isinstance(output, dict):
                merged.update(output)

        if not merged:
            warnings.append("No specialized agent produced usable output")

        final_response = {
            **merged,
            "_meta": {
                "page": ctx.page,
                "task": ctx.task,
                "agents_run": plan,
                "rag_sources": [d.get("id") for d in ctx.retrieved if isinstance(d, dict) and d.get("id")],
                "warnings": warnings,
            },
        }
        ctx.blackboard["final_response"] = final_response
        self._write(ctx, final_response)
        return ctx
