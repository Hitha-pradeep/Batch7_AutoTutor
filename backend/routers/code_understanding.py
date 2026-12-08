from fastapi import APIRouter, Depends, HTTPException
from auth import get_current_user
from database import get_db, now
from schemas import CodeExplainRequest, CodeQuestionsRequest, CodeAgenticExplainRequest
import llm
from agents.pipeline import run_understanding_pipeline

router = APIRouter(prefix="/api/code", tags=["code-understanding"])


@router.post("/explain")
async def explain_code(req: CodeExplainRequest, user=Depends(get_current_user)):
    system = (
        "You are a patient programming tutor who explains code line by line. "
        "Respond with STRICT JSON only, no prose outside JSON."
    )
    prompt = f"""Explain the following {req.language} code line by line for a learner.

CODE:
```
{req.code}
```

Return strict JSON:
{{
  "summary": "2-3 sentence high level summary of what the code does",
  "lines": [
    {{"line_number": 1, "code": "the exact line", "explanation": "what this line does"}}
  ]
}}
Only include non-blank, meaningful lines in "lines" (skip pure whitespace lines).
"""
    data = await llm.generate_json(prompt, system=system)

    with get_db() as db:
        cur = db.execute(
            "INSERT INTO code_explanations (user_id, language, code, explanation, created_at) VALUES (?,?,?,?,?)",
            (user["id"], req.language, req.code, str(data), now()),
        )
        explanation_id = cur.lastrowid

    return {"explanation_id": explanation_id, **data}


@router.post("/questions")
async def generate_questions(req: CodeQuestionsRequest, user=Depends(get_current_user)):
    system = "You are a programming tutor generating comprehension questions. Respond with STRICT JSON only."
    prompt = f"""Based on this {req.language} code, generate {req.count} comprehension questions
that test whether the learner understood the code (mix of conceptual and output-prediction questions).

CODE:
```
{req.code}
```

Return strict JSON:
{{
  "questions": [
    {{"question": "...", "answer": "the expected answer", "explanation": "why"}}
  ]
}}
"""
    data = await llm.generate_json(prompt, system=system)
    return data


# --- Multi-Agent + RAG powered feature (additive - /explain and /questions above are unchanged) ---

@router.post("/agentic-explain")
async def agentic_explain_code(req: CodeAgenticExplainRequest, user=Depends(get_current_user)):
    """Code Analyzer -> Complexity -> Simplifier agents, grounded against CS
    concept notes retrieved via RAG, run as a pipeline for a richer
    explanation than the single-call /explain endpoint above."""
    data = await run_understanding_pipeline({"language": req.language, "code": req.code})

    with get_db() as db:
        cur = db.execute(
            "INSERT INTO code_explanations (user_id, language, code, explanation, created_at) VALUES (?,?,?,?,?)",
            (user["id"], req.language, req.code, str(data), now()),
        )
        explanation_id = cur.lastrowid

    return {"explanation_id": explanation_id, **data}


@router.get("/history")
def history(user=Depends(get_current_user)):
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM code_explanations WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]
