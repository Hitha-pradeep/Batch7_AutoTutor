"""
Shared building blocks for the multi-agent pipelines.

Pipeline shape (per architecture spec):

    User Input -> Planner Agent
               -> Retriever Agent -> RAG Context
               -> Specialized Agents (page-specific)
               -> Evaluator Agent -> Final Response

Every agent receives and returns the same AgentContext ("blackboard"
pattern): each agent reads what it needs from ctx and writes its own output
under ctx.blackboard[<its name>], so agents communicate via structured data
instead of ad-hoc positional arguments.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class AgentContext:
    page: str                                   # "practice" | "debugging" | "understanding" | "quiz"
    task: str                                    # e.g. "hint", "explain", "solution", "analyze", "generate"
    user_input: Dict[str, Any]                   # raw request payload for this task
    retrieved: List[Dict[str, Any]] = field(default_factory=list)   # RAG context
    blackboard: Dict[str, Any] = field(default_factory=dict)        # agent_name -> agent_output


class Agent:
    """Base class for every agent. Subclasses implement `run`."""

    name: str = "agent"

    async def run(self, ctx: AgentContext) -> AgentContext:
        raise NotImplementedError

    def _write(self, ctx: AgentContext, output: Any) -> None:
        ctx.blackboard[self.name] = output
