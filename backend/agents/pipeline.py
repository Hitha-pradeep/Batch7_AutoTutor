"""
Multi-agent pipeline orchestrator.

    User Input -> Planner Agent
               -> Retriever Agent -> RAG Context
               -> Specialized Agents (page-specific, run in the order the Planner set)
               -> Evaluator Agent -> Final Response

Each `run_*_pipeline` function is what the routers call. They build an
AgentContext, run the fixed pipeline shape above, and return the assembled
final_response dict.
"""
from typing import Any, Dict

from .base import AgentContext
from .debug_agents import BugDetectionAgent, ExplanationAgent, FixSuggestionAgent
from .evaluator import ResponseEvaluatorAgent
from .planner import PlannerAgent
from .practice_agents import HintAgent, ProblemExplainerAgent, SolutionAgent
from .quiz_agents import DifficultyAdapterAgent, EvaluatorAgent as QuizEvaluatorAgent, QuestionGeneratorAgent
from .retriever_agent import RetrieverAgent
from .understanding_agents import CodeAnalyzerAgent, ComplexityAgent, SimplifierAgent

_AGENT_REGISTRY = {
    "problem_explainer": ProblemExplainerAgent,
    "hint_agent": HintAgent,
    "solution_agent": SolutionAgent,
    "bug_detector": BugDetectionAgent,
    "fix_suggester": FixSuggestionAgent,
    "bug_explainer": ExplanationAgent,
    "code_analyzer": CodeAnalyzerAgent,
    "complexity_agent": ComplexityAgent,
    "simplifier": SimplifierAgent,
    "difficulty_adapter": DifficultyAdapterAgent,
    "question_generator": QuestionGeneratorAgent,
    "evaluator_agent": QuizEvaluatorAgent,
}


async def _run_pipeline(page: str, task: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    ctx = AgentContext(page=page, task=task, user_input=payload)

    await PlannerAgent().run(ctx)
    await RetrieverAgent().run(ctx)

    for agent_name in ctx.blackboard["planner"]["plan"]:
        agent_cls = _AGENT_REGISTRY.get(agent_name)
        if agent_cls is None:
            continue
        await agent_cls().run(ctx)

    await ResponseEvaluatorAgent().run(ctx)
    return ctx.blackboard["final_response"]


async def run_practice_pipeline(task: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """task: 'explain' | 'hint' | 'solution'"""
    return await _run_pipeline("practice", task, payload)


async def run_debug_pipeline(payload: Dict[str, Any]) -> Dict[str, Any]:
    return await _run_pipeline("debugging", "analyze", payload)


async def run_understanding_pipeline(payload: Dict[str, Any]) -> Dict[str, Any]:
    return await _run_pipeline("understanding", "explain", payload)


async def run_quiz_generate_pipeline(payload: Dict[str, Any]) -> Dict[str, Any]:
    return await _run_pipeline("quiz", "generate", payload)


async def run_quiz_evaluate_pipeline(payload: Dict[str, Any]) -> Dict[str, Any]:
    return await _run_pipeline("quiz", "evaluate", payload)
