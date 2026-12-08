import llm

from .base import Agent, AgentContext
from .retriever_agent import format_context


class CodeAnalyzerAgent(Agent):
    """Breaks code into logical steps/blocks AND a full line-by-line
    walkthrough."""

    name = "code_analyzer"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        system = "You are a Code Analyzer agent. Respond with STRICT JSON only."
        prompt = f"""Language: {ui.get('language', '')}
CODE:
```
{ui.get('code', '')}
```

Return strict JSON:
{{
  "summary": "2-3 sentence high level summary of what the code does",
  "logical_steps": [
    {{"step": "short name for this block/step", "description": "what it does", "lines": "e.g. 1-4"}}
  ],
  "lines": [
    {{"line_number": 1, "code": "the exact line", "explanation": "what this specific line does"}}
  ]
}}
Group the code into its logical blocks in "logical_steps" (setup, main loop, edge case handling, return, etc.).
Separately, in "lines", include EVERY non-blank, meaningful line of code with its own explanation - skip only
pure whitespace lines. "lines" should cover the whole snippet line by line, not just a summary.
"""
        data = await llm.generate_json(prompt, system=system)
        self._write(ctx, data)
        return ctx


class ComplexityAgent(Agent):
    """Explains time & space complexity, grounded in CS concepts via RAG."""

    name = "complexity_agent"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        system = "You are a Complexity Analysis agent. Respond with STRICT JSON only."
        prompt = f"""Language: {ui.get('language', '')}
CODE:
```
{ui.get('code', '')}
```

Relevant complexity concepts from the knowledge base:
{format_context(ctx.retrieved)}

Return strict JSON:
{{
  "time_complexity": "Big-O",
  "time_reasoning": "why, referencing the actual loops/recursion in this code",
  "space_complexity": "Big-O",
  "space_reasoning": "why, referencing actual allocations/recursion depth in this code"
}}
"""
        data = await llm.generate_json(prompt, system=system)
        self._write(ctx, data)
        return ctx


class SimplifierAgent(Agent):
    """Converts the code into a plain-language, ELI5-style explanation."""

    name = "simplifier"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        analyzer_summary = ctx.blackboard.get("code_analyzer", {}).get("summary", "")
        system = "You are a Simplifier agent that explains code to beginners using everyday analogies. Respond with STRICT JSON only."
        prompt = f"""Code summary from the analyzer: {analyzer_summary}
CODE:
```
{ui.get('code', '')}
```

Return strict JSON:
{{
  "simple_explanation": "explain what this code does using a real-world analogy, avoiding jargon, 3-5 sentences",
  "beginner_glossary": [
    {{"term": "a technical term used in this code", "meaning": "plain-language meaning"}}
  ]
}}
"""
        data = await llm.generate_json(prompt, system=system)
        self._write(ctx, data)
        return ctx
