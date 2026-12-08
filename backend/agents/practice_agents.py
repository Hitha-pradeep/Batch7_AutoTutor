import llm

from .base import Agent, AgentContext
from .retriever_agent import format_context


class ProblemExplainerAgent(Agent):
    """Explains the problem statement in plain language and names the
    underlying pattern, grounded in similar problems retrieved via RAG."""

    name = "problem_explainer"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        system = (
            "You are a Problem Explainer agent in a coding tutor. Respond with STRICT JSON only."
        )
        prompt = f"""Problem title: {ui.get('title', '')}
Statement: {ui.get('statement', '')}
Constraints: {ui.get('constraints', '')}
Language: {ui.get('language', '')}

Related patterns retrieved from the knowledge base (may or may not apply - use only what's relevant):
{format_context(ctx.retrieved)}

Return strict JSON:
{{
  "plain_explanation": "restate the problem in simple, unambiguous terms, 2-4 sentences",
  "likely_pattern": "the algorithmic pattern this problem likely needs (e.g. sliding window, two-pointer, DP) - reference the retrieved patterns if one matches",
  "key_insight": "the one insight that unlocks the problem, without giving away full code",
  "edge_cases_to_consider": ["short bullet", "short bullet"]
}}
"""
        data = await llm.generate_json(prompt, system=system)
        self._write(ctx, data)
        return ctx


class HintAgent(Agent):
    """Gives a level-appropriate, non-spoiling hint. Level 1 = gentle nudge,
    2 = approach outline, 3 = near-solution guidance - never full code."""

    name = "hint_agent"

    _LEVEL_INSTRUCTIONS = {
        1: "Give only a gentle conceptual nudge - point at the right area to think about, no algorithm name yet.",
        2: "Name the algorithmic approach/pattern and outline the high-level steps, but do not write code.",
        3: "Give near-solution guidance: pseudocode-level steps and the key data structure/technique, but still no full working code.",
    }

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        level = int(ui.get("level", 1) or 1)
        level = max(1, min(3, level))
        system = "You are a Hint agent in a coding tutor. You NEVER reveal a full working solution. Respond with STRICT JSON only."
        prompt = f"""Problem: {ui.get('title', '')} - {ui.get('statement', '')}
Constraints: {ui.get('constraints', '')}
Learner's current code (may be empty or incomplete):
```
{ui.get('current_code', '')}
```

Related patterns from the knowledge base:
{format_context(ctx.retrieved)}

Hint level: {level}/3. {self._LEVEL_INSTRUCTIONS[level]}

Return strict JSON:
{{
  "hint": "the hint text, matching the requested level - no full solution code",
  "level": {level},
  "next_step_question": "a short question that nudges the learner to figure out the next step themselves"
}}
"""
        data = await llm.generate_json(prompt, system=system)
        data["level"] = level
        self._write(ctx, data)
        return ctx


class SolutionAgent(Agent):
    """Produces an optimized reference solution with complexity analysis,
    informed by similar solved patterns retrieved via RAG."""

    name = "solution_agent"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        system = "You are a Solution agent in a coding tutor. Respond with STRICT JSON only, plus one verbatim code block."
        prompt = f"""Problem: {ui.get('title', '')} - {ui.get('statement', '')}
Constraints: {ui.get('constraints', '')}
Language: {ui.get('language', '')}

Related patterns from the knowledge base (use the most relevant one to guide the approach, if any fits):
{format_context(ctx.retrieved)}

Respond in two parts:

1. A complete, correct, optimized solution in {ui.get('language', 'the requested language')}, VERBATIM
(do not escape or JSON-encode it), wrapped exactly like this:
{llm.CODE_BLOCK_START}
<the full solution code here>
{llm.CODE_BLOCK_END}

2. Then strict JSON (with NO code inside it - the code goes only in the block above):
{{
  "approach_summary": "1-3 sentence description of the optimal approach and which pattern it uses",
  "time_complexity": "Big-O with a short reason",
  "space_complexity": "Big-O with a short reason"
}}
"""
        data, code = await llm.generate_json_with_code(prompt, system=system)
        data["solution_code"] = code
        self._write(ctx, data)
        return ctx
