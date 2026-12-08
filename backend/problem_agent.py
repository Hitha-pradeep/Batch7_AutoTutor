"""
LangGraph agent for Practice & Evaluation problem generation.

Replaces "ask the LLM once, validate, fall back to a canned problem if
anything's wrong" with a genuine self-correcting loop:

    propose --> validate --> verify --> (done)
                   |            |
                   v            v
               (retry propose with feedback, up to max_attempts)
                   |            |
                   +----> fallback ----> (done)

  - propose : one LLM call producing a candidate problem (title, function
              signature, test cases). On a retry, the prompt includes a
              short description of what was wrong with the previous
              attempt, so each retry is an actual correction, not a blind
              re-roll.
  - validate: pure Python, no LLM - judge.validate_function_spec /
              sanitize_test_cases check the signature and test-case shapes.
  - verify  : the agent asks the LLM for a *reference solution* to its own
              proposed signature, then actually compiles/runs it through
              the same executor a learner's submission goes through. Only
              test cases whose stated output matches what a real, running
              solution produces are kept - this catches the common failure
              mode where a small model's JSON test data doesn't actually
              match the problem it just described, not just malformed
              JSON shape.
  - fallback: same deterministic judge.FALLBACK_SPEC problem used
              elsewhere - now a true last resort after the model has had
              max_attempts chances to self-correct, rather than the first
              line of defense.

No LangChain LLM wrappers are used here - nodes are plain async functions
that call the existing llm.py (direct Ollama HTTP) module, so the model
stack stays exactly what it already was; LangGraph is only doing control
flow / state management.
"""
import re
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

import executor
import judge
import llm

MAX_TEST_CASES = 3
MIN_VERIFIED_TEST_CASES = 2
DEFAULT_MAX_ATTEMPTS = 3

_FENCE_RE = re.compile(r"^```[a-zA-Z0-9_+-]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def _strip_code_fences(text):
    text = (text or "").strip()
    m = _FENCE_RE.match(text)
    return m.group(1).strip() if m else text


class ProblemGenState(TypedDict):
    language: str
    difficulty: str
    hint: str
    max_attempts: int
    attempt: int
    feedback: str

    # Raw candidate from `propose` (unvalidated)
    raw: dict

    # Set by `validate`
    structurally_valid: bool
    title: str
    description: str
    constraints: str
    topic: str
    function_name: str
    params: list
    return_type: str
    test_cases: list

    # Set by `verify`
    enough_verified: bool
    verified_test_cases: list
    verification_notes: str

    used_fallback: bool


async def _propose(state: ProblemGenState) -> dict:
    types_list = ", ".join(judge.SUPPORTED_TYPES)
    retry_block = ""
    if state.get("feedback"):
        retry_block = (
            f"\nYour PREVIOUS attempt was rejected for this reason: {state['feedback']}\n"
            "Correct that in this attempt - pick a different, simpler problem if needed.\n"
        )

    system = ("You generate LeetCode-style coding problems for a coding tutor app. "
              "Respond with STRICT JSON only - no markdown fences, no commentary.")
    prompt = f"""Generate one original {state['difficulty']}-difficulty coding problem solvable in {state['language']}. {state.get('hint', '')}
{retry_block}
The problem must be solved as a single function - like a real LeetCode problem.
The solver only writes the body of one function; there is no main method, no
reading of stdin, and no printing to stdout.

Return STRICT JSON with exactly this shape (plain JSON only - no markdown fences,
no commentary):
{{
  "title": "short problem title",
  "description": "clear problem description in 2-4 sentences, phrased around calling a function (e.g. 'Given an array nums and an integer target, return ...') - NOT stdin/stdout, with NO examples inside it",
  "constraints": "constraints as short lines, e.g. input ranges",
  "topic": "short topic tag e.g. arrays, recursion, dynamic-programming, strings",
  "function_name": "camelCase function name describing what it does, e.g. twoSum",
  "params": [{{"name": "paramName", "type": "one of: {types_list}"}}],
  "return_type": "one of: {types_list}",
  "test_cases": [
    {{"args": [<value for each param, in order, matching its type>], "output": <value matching return_type>, "explanation": "why this output"}},
    {{"args": [...], "output": ..., "explanation": "..."}},
    {{"args": [...], "output": ..., "explanation": "..."}}
  ]
}}

Rules:
- "type" values must come only from this exact list: {types_list}. "int[]" means an array of integers, etc.
- Every test case's "args" list must have exactly as many entries as "params", in the same order, each matching that param's declared type.
- Provide exactly {MAX_TEST_CASES} test_cases, simplest first, all consistent with the description and constraints, and make sure each "output" is the value your OWN description implies for that "args".
- Numbers are plain JSON numbers (no quotes), arrays are plain JSON arrays, booleans are JSON true/false.
"""
    data = await llm.generate_json(prompt, system=system)
    return {"raw": data if isinstance(data, dict) else {}, "attempt": state["attempt"] + 1}


def _validate(state: ProblemGenState) -> dict:
    data = state.get("raw") or {}
    spec = judge.validate_function_spec(data)
    if not spec:
        return {
            "structurally_valid": False,
            "feedback": (
                "function_name/params/return_type were missing or malformed - function_name "
                "must be a plain identifier, params must be a non-empty list of {name,type} "
                "objects, and every type (params and return_type) must come from the supported "
                "type list."
            ),
        }

    function_name, params, return_type = spec
    test_cases = judge.sanitize_test_cases(data.get("test_cases", []), params, return_type, MAX_TEST_CASES)
    if not test_cases:
        return {
            "structurally_valid": False,
            "feedback": (
                f"None of the test_cases matched the declared signature ({function_name} with "
                f"params {[p['type'] for p in params]} -> {return_type}) - each test case's "
                "\"args\" must have one entry per param, in order, matching its type, and "
                "\"output\" must match return_type."
            ),
        }

    return {
        "structurally_valid": True,
        "feedback": "",
        "title": str(data.get("title", "") or ""),
        "description": str(data.get("description", "") or "").strip(),
        "constraints": str(data.get("constraints", "") or ""),
        "topic": str(data.get("topic", "") or "general"),
        "function_name": function_name,
        "params": params,
        "return_type": return_type,
        "test_cases": test_cases,
    }


def _route_after_validate(state: ProblemGenState) -> str:
    if state["structurally_valid"]:
        return "verify"
    if state["attempt"] < state["max_attempts"]:
        return "retry"
    return "fallback"


async def _verify(state: ProblemGenState) -> dict:
    language = state["language"]
    function_name = state["function_name"]
    params = state["params"]
    return_type = state["return_type"]
    test_cases = state["test_cases"]
    function_spec = {"function_name": function_name, "params": params, "return_type": return_type}

    starter = judge.build_starter_code(language, function_name, params, return_type)
    prompt = f"""Problem: {state['description']}
Constraints: {state['constraints']}

Write a CORRECT, efficient {language} implementation for this exact stub. Keep the
signature, class name and structure EXACTLY as given below - only replace the
"TODO" body with real logic. Return ONLY the complete code, no explanation, no
markdown fences:

{starter}
"""
    raw = await llm.generate_text(
        prompt,
        system="You are an expert competitive programmer. Return only code, no commentary, no markdown fences.",
        temperature=0.2,
    )
    reference_code = _strip_code_fences(raw)
    if not reference_code:
        return {
            "enough_verified": False,
            "verified_test_cases": [],
            "verification_notes": "Could not generate a reference solution to check the test cases against.",
        }

    test_results = executor.run_function_tests(language, reference_code, function_spec, test_cases)

    errors = {r.get("error", "") for r in test_results}
    if test_results and all(not r["passed"] for r in test_results) and len(errors) == 1 and next(iter(errors)):
        # Reference solution itself doesn't even run - nothing here is trustworthy.
        note = f"The reference solution used to check the test cases failed to run: {next(iter(errors))[:300]}"
        return {"enough_verified": False, "verified_test_cases": [], "verification_notes": note}

    verified = [tc for tc, r in zip(test_cases, test_results) if r["passed"]]
    unverified_count = len(test_cases) - len(verified)
    notes = (
        f"{unverified_count} of {len(test_cases)} test case(s) did not match what a correct "
        "reference solution actually produces for the stated inputs - the stated \"output\" "
        "values were likely wrong for those cases."
        if unverified_count else ""
    )
    return {
        "enough_verified": len(verified) >= MIN_VERIFIED_TEST_CASES,
        "verified_test_cases": verified,
        "verification_notes": notes,
    }


def _route_after_verify(state: ProblemGenState) -> str:
    if state["enough_verified"]:
        return "done"
    if state["attempt"] < state["max_attempts"]:
        return "retry"
    return "fallback"


def _fallback(state: ProblemGenState) -> dict:
    return {
        "used_fallback": True,
        "title": judge.FALLBACK_TITLE,
        "description": judge.FALLBACK_DESCRIPTION,
        "constraints": judge.FALLBACK_CONSTRAINTS,
        "topic": judge.FALLBACK_TOPIC,
        "function_name": judge.FALLBACK_SPEC["function_name"],
        "params": judge.FALLBACK_SPEC["params"],
        "return_type": judge.FALLBACK_SPEC["return_type"],
        "verified_test_cases": judge.FALLBACK_TEST_CASES,
    }


_graph = StateGraph(ProblemGenState)
_graph.add_node("propose", _propose)
_graph.add_node("validate", _validate)
_graph.add_node("verify", _verify)
_graph.add_node("fallback", _fallback)
_graph.add_edge(START, "propose")
_graph.add_edge("propose", "validate")
_graph.add_conditional_edges("validate", _route_after_validate, {"verify": "verify", "retry": "propose", "fallback": "fallback"})
_graph.add_conditional_edges("verify", _route_after_verify, {"done": END, "retry": "propose", "fallback": "fallback"})
_graph.add_edge("fallback", END)
_compiled = _graph.compile()


async def generate_problem(language: str, difficulty: str, hint: str = "", max_attempts: int = DEFAULT_MAX_ATTEMPTS) -> dict:
    """Runs the self-correcting agent loop and returns a plain dict ready
    for the caller to persist/serve:
    {title, description, constraints, topic, function_name, params,
     return_type, test_cases, used_fallback, attempts}
    """
    initial: ProblemGenState = {
        "language": language,
        "difficulty": difficulty,
        "hint": hint,
        "max_attempts": max_attempts,
        "attempt": 0,
        "feedback": "",
        "raw": {},
        "structurally_valid": False,
        "title": "",
        "description": "",
        "constraints": "",
        "topic": "",
        "function_name": "",
        "params": [],
        "return_type": "",
        "test_cases": [],
        "enough_verified": False,
        "verified_test_cases": [],
        "verification_notes": "",
        "used_fallback": False,
    }
    final_state = await _compiled.ainvoke(initial)
    return {
        "title": final_state["title"],
        "description": final_state["description"],
        "constraints": final_state["constraints"],
        "topic": final_state["topic"],
        "function_name": final_state["function_name"],
        "params": final_state["params"],
        "return_type": final_state["return_type"],
        "test_cases": final_state["verified_test_cases"],
        "used_fallback": final_state["used_fallback"],
        "attempts": final_state["attempt"],
    }
