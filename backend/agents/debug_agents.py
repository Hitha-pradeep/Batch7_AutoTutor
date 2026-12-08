import llm

from .base import Agent, AgentContext
from .retriever_agent import format_context


class BugDetectionAgent(Agent):
    """Identifies errors in the submitted code, grounded against known bug
    patterns retrieved via RAG."""

    name = "bug_detector"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        system = "You are a Bug Detection agent. Respond with STRICT JSON only."
        prompt = f"""Language: {ui.get('language', '')}
CODE:
```
{ui.get('buggy_code', '')}
```

Known bug patterns retrieved from the knowledge base that may be relevant:
{format_context(ctx.retrieved)}

Return strict JSON:
{{
  "errors_found": [
    {{"line_number": 0, "issue": "description of the bug", "bug_type": "short category e.g. off-by-one, null-pointer, buffer-overflow", "why": "why it's a problem"}}
  ]
}}
If a bug is not tied to a specific line, use line_number 0. List every distinct bug you can find.
"""
        data = await llm.generate_json(prompt, system=system)
        self._write(ctx, data)
        return ctx


class FixSuggestionAgent(Agent):
    """Suggests corrected code based on the bugs the detector found."""

    name = "fix_suggester"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        errors_found = ctx.blackboard.get("bug_detector", {}).get("errors_found", [])
        system = "You are a Fix Suggestion agent. Respond with STRICT JSON only, plus one verbatim code block."
        prompt = f"""Language: {ui.get('language', '')}
Original CODE:
```
{ui.get('buggy_code', '')}
```

Bugs identified by the Bug Detection agent:
{errors_found}

Relevant fix strategies from the knowledge base:
{format_context(ctx.retrieved)}

Respond in two parts:

1. The full corrected code, VERBATIM (do not escape or JSON-encode it), wrapped exactly like this:
{llm.CODE_BLOCK_START}
<the full corrected code here>
{llm.CODE_BLOCK_END}

2. Then strict JSON (with NO code inside it - the code goes only in the block above):
{{
  "changes_made": ["short bullet describing one change", "..."]
}}
"""
        data, code = await llm.generate_json_with_code(prompt, system=system)
        data["fixed_code"] = code
        self._write(ctx, data)
        return ctx


class ExplanationAgent(Agent):
    """Explains, in tutor-friendly terms, why each bug occurred."""

    name = "bug_explainer"

    async def run(self, ctx: AgentContext) -> AgentContext:
        ui = ctx.user_input
        errors_found = ctx.blackboard.get("bug_detector", {}).get("errors_found", [])
        changes_made = ctx.blackboard.get("fix_suggester", {}).get("changes_made", [])
        system = "You are an Explanation agent for a coding tutor. Respond with STRICT JSON only."
        prompt = f"""Bugs found: {errors_found}
Changes made to fix them: {changes_made}

Relevant background from the knowledge base:
{format_context(ctx.retrieved)}

Return strict JSON:
{{
  "explanation": "clear overall explanation of why these bugs happened and why the fixes work, written for a learner",
  "topic": "short topic tag e.g. syntax, logic, null-pointer, off-by-one, memory-management"
}}
"""
        data = await llm.generate_json(prompt, system=system)
        self._write(ctx, data)
        return ctx
