import json

from fastapi import APIRouter, Depends, HTTPException
from auth import get_current_user
from database import get_db, now, update_topic_stats
from schemas import (
    PracticeGenerateRequest, PracticeSubmitRequest, PracticeDraftRequest,
    PracticeAgenticExplainRequest, PracticeHintRequest, PracticeAgenticSolutionRequest,
)
import executor
import judge
import llm
from agents.pipeline import run_practice_pipeline

router = APIRouter(prefix="/api/practice", tags=["practice"])

MAX_TEST_CASES = 3


def _detect_structural_failure(test_results):
    """If every test case failed with the exact same non-empty error message,
    the submission almost certainly doesn't run at all (syntax error, crash
    before it even calls the function, compile failure) rather than having a
    per-input logic bug - a genuine wrong-answer bug runs fine (rc=0, empty
    error) and only differs in its returned value, so an identical non-empty
    error across every case is a strong, deterministic signal.

    The qualitative LLM feedback below is unreliable specifically in this
    situation (observed: it can claim code "has no syntax errors and
    correctly implements" the algorithm despite every case crashing), so
    when this fires we report the concrete error directly instead of
    trusting the model's narrative. Returns the shared error string, or None
    if this doesn't look like a structural failure.
    """
    if not test_results:
        return None
    if not all(not r["passed"] for r in test_results):
        return None
    errors = {r.get("error", "") for r in test_results}
    if len(errors) == 1:
        only_error = next(iter(errors))
        if only_error:
            return only_error
    return None


def _display_test_cases(test_cases, params, return_type):
    """Typed {args, output, explanation} test cases -> the LeetCode-style
    display strings the frontend renders in the "Example" blocks."""
    return [
        {
            "input": judge.format_call(params, tc["args"]),
            "output": judge.format_value(tc["output"], return_type),
            "explanation": tc.get("explanation", ""),
        }
        for tc in test_cases
    ]


@router.post("/generate")
async def generate_problem(req: PracticeGenerateRequest, user=Depends(get_current_user)):
    # Agentic adaptivity: check recent average score; nudge difficulty wording if user is
    # consistently scoring high/low so the problem "feels" appropriately calibrated.
    with get_db() as db:
        recent = db.execute(
            "SELECT score FROM practice_attempts WHERE user_id=? AND score IS NOT NULL ORDER BY id DESC LIMIT 5",
            (user["id"],),
        ).fetchall()
    avg_score = sum(r["score"] for r in recent) / len(recent) if recent else None
    hint = ""
    if avg_score is not None:
        if avg_score >= 4.2:
            hint = "The learner has been scoring very well recently; make this problem a bit more challenging within the stated difficulty."
        elif avg_score <= 2.0:
            hint = "The learner has been struggling recently; keep the problem approachable and clearly scoped within the stated difficulty."

    types_list = ", ".join(judge.SUPPORTED_TYPES)
    system = ("You generate LeetCode-style coding problems for a coding tutor app. "
              "Respond with STRICT JSON only - no markdown fences, no commentary.")
    prompt = f"""Generate one original {req.difficulty}-difficulty coding problem solvable in {req.language}. {hint}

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
- Provide exactly {MAX_TEST_CASES} test_cases, simplest first, all consistent with the description and constraints.
- Numbers are plain JSON numbers (no quotes), arrays are plain JSON arrays, booleans are JSON true/false.
"""
    data = await llm.generate_json(prompt, system=system)

    spec = judge.validate_function_spec(data)
    test_cases = []
    if spec:
        function_name, params, return_type = spec
        test_cases = judge.sanitize_test_cases(data.get("test_cases", []), params, return_type, MAX_TEST_CASES)

    if spec and test_cases:
        title = str(data.get("title", "") or "")
        description = str(data.get("description", "") or "").strip()
        constraints = str(data.get("constraints", "") or "")
        topic = str(data.get("topic", "") or "general")
    else:
        # Deterministic, always-valid fallback - see judge.FALLBACK_SPEC. Whenever
        # the small local model's structured output can't be trusted (bad/missing
        # function signature, or no test case survives type-checking), fall back
        # to a complete, internally consistent problem rather than mixing a
        # validated signature with an LLM description that might not match it.
        function_name = judge.FALLBACK_SPEC["function_name"]
        params = judge.FALLBACK_SPEC["params"]
        return_type = judge.FALLBACK_SPEC["return_type"]
        test_cases = judge.FALLBACK_TEST_CASES
        title = judge.FALLBACK_TITLE
        description = judge.FALLBACK_DESCRIPTION
        constraints = judge.FALLBACK_CONSTRAINTS
        topic = judge.FALLBACK_TOPIC

    starter_code = judge.build_starter_code(req.language, function_name, params, return_type)
    function_spec = {"function_name": function_name, "params": params, "return_type": return_type}
    display_test_cases = _display_test_cases(test_cases, params, return_type)

    with get_db() as db:
        cur = db.execute(
            """INSERT INTO practice_attempts
               (user_id, language, difficulty, problem_title, problem_statement, constraints, test_cases, starter_code, draft_code, topic, function_spec, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                user["id"],
                req.language,
                req.difficulty,
                title,
                description,
                constraints,
                json.dumps(test_cases),
                starter_code,
                starter_code,
                topic,
                json.dumps(function_spec),
                now(),
            ),
        )
        attempt_id = cur.lastrowid
        # This freshly generated problem becomes the "in progress" one, so a
        # refresh/close right after generating (before typing anything) still
        # restores it via /api/practice/draft.
        db.execute("UPDATE users SET last_active_attempt_id=? WHERE id=?", (attempt_id, user["id"]))

    return {
        "attempt_id": attempt_id,
        "title": title,
        "description": description,
        "constraints": constraints,
        "topic": topic,
        "language": req.language,
        "difficulty": req.difficulty,
        "test_cases": display_test_cases,
        "starter_code": starter_code,
    }


@router.post("/draft")
def save_draft(req: PracticeDraftRequest, user=Depends(get_current_user)):
    """Autosaved as the learner types, on navigation away, and on tab/app
    close - so an unsubmitted solution is never lost between sessions."""
    with get_db() as db:
        attempt = db.execute(
            "SELECT id FROM practice_attempts WHERE id=? AND user_id=?",
            (req.attempt_id, user["id"]),
        ).fetchone()
        if not attempt:
            raise HTTPException(404, "Attempt not found")
        db.execute(
            "UPDATE practice_attempts SET draft_code=? WHERE id=?",
            (req.code, req.attempt_id),
        )
        db.execute(
            "UPDATE users SET last_active_attempt_id=? WHERE id=?",
            (req.attempt_id, user["id"]),
        )
    return {"saved": True}


@router.get("/draft")
def get_draft(user=Depends(get_current_user)):
    """Returns the learner's last in-progress (not yet submitted) problem,
    including its autosaved draft code, or {"attempt": None} if there isn't
    one - used to restore the Practice page on login/page load."""
    with get_db() as db:
        user_row = db.execute(
            "SELECT last_active_attempt_id FROM users WHERE id=?", (user["id"],)
        ).fetchone()
        last_id = user_row["last_active_attempt_id"] if user_row else None
        if not last_id:
            return {"attempt": None}
        attempt = db.execute(
            # Only restore if it hasn't been submitted yet - once submitted,
            # that problem belongs to History, not "in progress".
            "SELECT * FROM practice_attempts WHERE id=? AND user_id=? AND submitted_code IS NULL",
            (last_id, user["id"]),
        ).fetchone()

    if not attempt:
        return {"attempt": None}

    test_cases = []
    if attempt["test_cases"]:
        try:
            test_cases = json.loads(attempt["test_cases"])
        except (TypeError, ValueError):
            test_cases = []

    function_spec = {"function_name": "", "params": [], "return_type": ""}
    if attempt["function_spec"]:
        try:
            function_spec = json.loads(attempt["function_spec"])
        except (TypeError, ValueError):
            pass

    display_test_cases = _display_test_cases(test_cases, function_spec.get("params", []), function_spec.get("return_type", ""))

    return {
        "attempt": {
            "attempt_id": attempt["id"],
            "title": attempt["problem_title"],
            "description": attempt["problem_statement"],
            "constraints": attempt["constraints"],
            "topic": attempt["topic"],
            "language": attempt["language"],
            "difficulty": attempt["difficulty"],
            "test_cases": display_test_cases,
            "starter_code": attempt["starter_code"],
            "draft_code": attempt["draft_code"] or attempt["starter_code"] or "",
        }
    }


@router.post("/submit")
async def submit_solution(req: PracticeSubmitRequest, user=Depends(get_current_user)):
    with get_db() as db:
        attempt = db.execute(
            "SELECT * FROM practice_attempts WHERE id=? AND user_id=?",
            (req.attempt_id, user["id"]),
        ).fetchone()
        if not attempt:
            raise HTTPException(404, "Attempt not found")

    test_cases = []
    if attempt["test_cases"]:
        try:
            test_cases = json.loads(attempt["test_cases"])
        except (TypeError, ValueError):
            test_cases = []

    function_spec = None
    if attempt["function_spec"]:
        try:
            function_spec = json.loads(attempt["function_spec"])
        except (TypeError, ValueError):
            function_spec = None

    if function_spec:
        test_results = executor.run_function_tests(attempt["language"], req.submitted_code, function_spec, test_cases)
    else:
        # Attempt predates the function_spec column (generated before this
        # judging model existed) - nothing we can execute against.
        test_results = []
    passed_count = sum(1 for r in test_results if r["passed"])
    total_count = len(test_results)
    all_passed = total_count > 0 and passed_count == total_count

    # Score is driven by actual execution, not guesswork - 5 if every test
    # case passed, scaled down toward 1 the more cases fail.
    score = round(1 + 4 * (passed_count / total_count)) if total_count else 1
    score = max(1, min(5, score))

    case_lines = "\n".join(
        f"- Case {i + 1}: {'PASSED' if r['passed'] else 'FAILED'}" + (f" ({r['error']})" if r.get("error") else "")
        for i, r in enumerate(test_results)
    )

    structural_error = _detect_structural_failure(test_results)
    if structural_error:
        # Every case crashed with the same error - don't ask the small model
        # to narrate correctness for code that never ran; report the actual
        # error instead of risking a hallucinated "looks correct".
        result = {
            "correctness": "Your code doesn't run, so its logic can't be evaluated yet - fix the error below first, then resubmit.",
            "errors": structural_error,
            "improvements": "Get the code running without errors before focusing on style or efficiency.",
        }
    else:
        system = "You are a supportive, precise code tutor. Respond with STRICT JSON only - no markdown fences, no commentary."
        prompt = f"""Problem:
{attempt['problem_statement']}

Submitted {attempt['language']} solution:
```
{req.submitted_code}
```

Automated test results ({passed_count}/{total_count} passed):
{case_lines or "No test cases were available."}

Give feedback for a learner, grounded in the test results above. Return strict JSON:
{{
  "correctness": "assessment of whether the logic solves the problem, referencing the test results",
  "errors": "any bugs, edge cases missed, or issues causing failing cases (say 'None found' if all passed)",
  "improvements": "suggestions for style, efficiency, readability"
}}
"""
        result = await llm.generate_json(prompt, system=system)

    with get_db() as db:
        db.execute(
            """UPDATE practice_attempts SET submitted_code=?, draft_code=NULL, score=?, correctness_notes=?,
               errors_notes=?, improvement_notes=? WHERE id=?""",
            (
                req.submitted_code,
                score,
                result.get("correctness", ""),
                result.get("errors", ""),
                result.get("improvements", ""),
                req.attempt_id,
            ),
        )
    update_topic_stats(user["id"], attempt["topic"], all_passed)

    return {
        "score": score,
        "all_passed": all_passed,
        "passed_count": passed_count,
        "total_count": total_count,
        "test_results": test_results,
        "correctness": result.get("correctness", ""),
        "errors": result.get("errors", ""),
        "improvements": result.get("improvements", ""),
    }


@router.get("/history")
def history(user=Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM practice_attempts WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


# --- Multi-Agent + RAG powered features (additive - existing endpoints above unchanged) ---

def _get_attempt_or_404(attempt_id: int, user_id: int):
    with get_db() as db:
        attempt = db.execute(
            "SELECT * FROM practice_attempts WHERE id=? AND user_id=?",
            (attempt_id, user_id),
        ).fetchone()
    if not attempt:
        raise HTTPException(404, "Attempt not found")
    return attempt


@router.post("/agentic/explain")
async def agentic_explain(req: PracticeAgenticExplainRequest, user=Depends(get_current_user)):
    """Problem Explainer Agent + RAG: restates the problem, names the likely
    algorithmic pattern (grounded against similar problems), and surfaces
    edge cases - without revealing the solution."""
    attempt = _get_attempt_or_404(req.attempt_id, user["id"])
    payload = {
        "title": attempt["problem_title"],
        "statement": attempt["problem_statement"],
        "constraints": attempt["constraints"],
        "topic": attempt["topic"],
        "language": attempt["language"],
    }
    return await run_practice_pipeline("explain", payload)


@router.post("/agentic/hint")
async def agentic_hint(req: PracticeHintRequest, user=Depends(get_current_user)):
    """Hint Agent + RAG: step-by-step hints scaled by req.level (1-3),
    never revealing full working code."""
    attempt = _get_attempt_or_404(req.attempt_id, user["id"])
    payload = {
        "title": attempt["problem_title"],
        "statement": attempt["problem_statement"],
        "constraints": attempt["constraints"],
        "topic": attempt["topic"],
        "language": attempt["language"],
        "current_code": req.current_code,
        "level": req.level,
    }
    return await run_practice_pipeline("hint", payload)


@router.post("/agentic/solution")
async def agentic_solution(req: PracticeAgenticSolutionRequest, user=Depends(get_current_user)):
    """Solution Agent + RAG: an optimized reference solution with complexity
    analysis, informed by similar solved patterns in the knowledge base."""
    attempt = _get_attempt_or_404(req.attempt_id, user["id"])
    payload = {
        "title": attempt["problem_title"],
        "statement": attempt["problem_statement"],
        "constraints": attempt["constraints"],
        "topic": attempt["topic"],
        "language": attempt["language"],
    }
    return await run_practice_pipeline("solution", payload)


@router.get("/attempt/{attempt_id}")
def get_attempt(attempt_id: int, user=Depends(get_current_user)):
    """Full read of one past attempt (from History) - reconstructs the
    problem + submitted code + result exactly as the Practice page needs
    them, so clicking a History row can drop the learner back into that
    submission. No LLM call needed: test results are deterministic, so we
    just re-run the same judge against the stored submitted_code and
    test_cases rather than re-asking the model for feedback."""
    attempt = _get_attempt_or_404(attempt_id, user["id"])

    test_cases = []
    if attempt["test_cases"]:
        try:
            test_cases = json.loads(attempt["test_cases"])
        except (TypeError, ValueError):
            test_cases = []

    function_spec = None
    if attempt["function_spec"]:
        try:
            function_spec = json.loads(attempt["function_spec"])
        except (TypeError, ValueError):
            function_spec = None

    display_test_cases = _display_test_cases(
        test_cases,
        function_spec.get("params", []) if function_spec else [],
        function_spec.get("return_type", "") if function_spec else "",
    )

    problem = {
        "attempt_id": attempt["id"],
        "title": attempt["problem_title"],
        "description": attempt["problem_statement"],
        "constraints": attempt["constraints"],
        "topic": attempt["topic"],
        "language": attempt["language"],
        "difficulty": attempt["difficulty"],
        "test_cases": display_test_cases,
        "starter_code": attempt["starter_code"],
    }

    code = attempt["submitted_code"] or attempt["draft_code"] or attempt["starter_code"] or ""

    result = None
    if attempt["submitted_code"] and function_spec:
        test_results = executor.run_function_tests(attempt["language"], attempt["submitted_code"], function_spec, test_cases)
        passed_count = sum(1 for r in test_results if r["passed"])
        total_count = len(test_results)
        result = {
            "score": attempt["score"],
            "all_passed": total_count > 0 and passed_count == total_count,
            "passed_count": passed_count,
            "total_count": total_count,
            "test_results": test_results,
            "correctness": attempt["correctness_notes"] or "",
            "errors": attempt["errors_notes"] or "",
            "improvements": attempt["improvement_notes"] or "",
        }

    return {"problem": problem, "code": code, "result": result}
